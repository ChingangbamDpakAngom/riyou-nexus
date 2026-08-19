"""Compare two frozen Riyou-Nexus generation/evaluation runs.

The script is deliberately read-only except for its JSON/CSV reports. It compares the official
automatic metrics, paired per-paper F1 values, and prediction-name overlap. If a Phase 2
contamination report exists, its headline values are included in the JSON summary.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median

from exdeval.eval.matching import match_names
from exdeval.scrub.gazetteer import Gazetteer

CATEGORIES = ("datasets", "baselines", "metrics")
SETUPS = (1, 2, 3)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _metric_path(root: Path, setup: int) -> Path:
    return root / "results" / "reports" / f"setup{setup}_metrics.json"


def _generation_dir(root: Path, setup: int) -> Path:
    return root / "data" / "generations" / f"setup{setup}"


def _names(design: dict, category: str) -> list[str]:
    return [item.get("name", "") for item in design.get(category, []) if item.get("name", "")]


def _load_generations(directory: Path) -> dict[str, dict]:
    generations = {}
    for path in sorted(directory.glob("*.json")):
        payload = _read_json(path)
        generations[path.stem] = payload.get("experimental_design", {})
    return generations


def _holm(raw_p: list[float]) -> list[float]:
    """Holm step-down adjustment in the original input order."""
    order = sorted(range(len(raw_p)), key=raw_p.__getitem__)
    adjusted = [1.0] * len(raw_p)
    running = 0.0
    m = len(raw_p)
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (m - rank) * raw_p[index]))
        adjusted[index] = running
    return adjusted


def _paired_test(differences: list[float]) -> tuple[float | None, int]:
    nonzero = [value for value in differences if value != 0]
    if not nonzero:
        return 1.0, 0
    try:
        from scipy.stats import wilcoxon

        return float(wilcoxon(differences).pvalue), len(nonzero)
    except ImportError:
        return None, len(nonzero)


def _probe_comparison(per_paper: list[dict]) -> dict:
    """Compare title-only probe F1 with the same papers' Phase 2 Setup-1 F1."""
    closed = [row["closed_book_f1"] for row in per_paper]
    idea_only = [row["open_book_setup1_f1"] for row in per_paper]
    differences = [left - right for left, right in zip(closed, idea_only, strict=True)]

    wilcoxon_p = None
    spearman_rho = None
    spearman_p = None
    try:
        from scipy.stats import spearmanr, wilcoxon

        wilcoxon_p = float(wilcoxon(differences).pvalue)
        correlation = spearmanr(closed, idea_only)
        spearman_rho = float(correlation.statistic)
        spearman_p = float(correlation.pvalue)
    except ImportError:
        pass

    return {
        "n_pairs": len(per_paper),
        "closed_book_mean_f1": round(mean(closed), 4),
        "closed_book_median_f1": round(median(closed), 4),
        "setup1_mean_f1": round(mean(idea_only), 4),
        "setup1_median_f1": round(median(idea_only), 4),
        "mean_f1_delta": round(mean(differences), 4),
        "median_f1_delta": round(median(differences), 4),
        "closed_gt_setup1": sum(value > 0 for value in differences),
        "closed_eq_setup1": sum(value == 0 for value in differences),
        "closed_lt_setup1": sum(value < 0 for value in differences),
        "wilcoxon_p": None if wilcoxon_p is None else round(wilcoxon_p, 6),
        "spearman_rho": None if spearman_rho is None else round(spearman_rho, 4),
        "spearman_p": None if spearman_p is None else round(spearman_p, 6),
        "interpretation": (
            "Evidence consistent with paper-identity recall or title-based inference; "
            "not proof that any paper was present in the model's training data."
        ),
    }


def compare(phase1: Path, phase2: Path, lexicons: Path) -> dict:
    aliases = Gazetteer.load(lexicons).aliases
    aggregate_rows = []
    paired_rows = []
    overlap_rows = []

    for setup in SETUPS:
        first = _read_json(_metric_path(phase1, setup))
        second = _read_json(_metric_path(phase2, setup))

        common_papers = sorted(set(first["per_paper"]) & set(second["per_paper"]))
        for category in CATEGORIES:
            metric1 = first["per_category"][category]["micro"]
            metric2 = second["per_category"][category]["micro"]
            aggregate_rows.append(
                {
                    "setup": setup,
                    "category": category,
                    "phase1_precision": metric1["precision"],
                    "phase2_precision": metric2["precision"],
                    "precision_delta": round(metric2["precision"] - metric1["precision"], 4),
                    "phase1_recall": metric1["recall"],
                    "phase2_recall": metric2["recall"],
                    "recall_delta": round(metric2["recall"] - metric1["recall"], 4),
                    "phase1_f1": metric1["f1"],
                    "phase2_f1": metric2["f1"],
                    "f1_delta": round(metric2["f1"] - metric1["f1"], 4),
                }
            )

            differences = [
                second["per_paper"][stem][category]["f1"] - first["per_paper"][stem][category]["f1"]
                for stem in common_papers
            ]
            p_raw, n_nonzero = _paired_test(differences)
            paired_rows.append(
                {
                    "setup": setup,
                    "category": category,
                    "n_pairs": len(differences),
                    "n_nonzero": n_nonzero,
                    "mean_per_paper_f1_delta": round(mean(differences), 4),
                    "median_per_paper_f1_delta": round(median(differences), 4),
                    "p_raw": None if p_raw is None else round(p_raw, 4),
                }
            )

        generations1 = _load_generations(_generation_dir(phase1, setup))
        generations2 = _load_generations(_generation_dir(phase2, setup))
        common_generations = sorted(set(generations1) & set(generations2))
        for category in CATEGORIES:
            matched = 0
            total_phase1 = 0
            total_phase2 = 0
            for stem in common_generations:
                names1 = _names(generations1[stem], category)
                names2 = _names(generations2[stem], category)
                result = match_names(names1, names2, aliases=aliases)
                matched += len(result.matched)
                total_phase1 += len(names1)
                total_phase2 += len(names2)
            union = total_phase1 + total_phase2 - matched
            overlap_rows.append(
                {
                    "setup": setup,
                    "category": category,
                    "n_common_papers": len(common_generations),
                    "matched_names": matched,
                    "phase1_names": total_phase1,
                    "phase2_names": total_phase2,
                    "matched_name_jaccard": round(matched / union, 4) if union else 1.0,
                }
            )

    available_p = [row["p_raw"] for row in paired_rows if row["p_raw"] is not None]
    if len(available_p) == len(paired_rows):
        for row, adjusted in zip(paired_rows, _holm(available_p), strict=True):
            row["p_holm"] = round(adjusted, 4)
            row["significant_at_0.05_holm"] = adjusted < 0.05
    else:
        for row in paired_rows:
            row["p_holm"] = None
            row["significant_at_0.05_holm"] = None

    probe_path = phase2 / "results" / "reports" / "contamination_probe.json"
    probe = None
    if probe_path.is_file():
        report = _read_json(probe_path)
        probe = {
            "n_papers": report["n_papers"],
            "flag_threshold": report["flag_threshold"],
            "n_suspect_memorised": report["n_suspect_memorised"],
            "overall_closed_book": report["overall_closed_book"],
            "paired_vs_phase2_setup1": _probe_comparison(report["per_paper"]),
            "top_flagged": [row for row in report["per_paper"] if row["suspect_memorised"]][:10],
        }

    return {
        "phase1_root": str(phase1.resolve()),
        "phase2_root": str(phase2.resolve()),
        "aggregate_metrics": aggregate_rows,
        "paired_per_paper_tests": paired_rows,
        "prediction_overlap": overlap_rows,
        "contamination_probe": probe,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase1", type=Path, default=Path("runs/phase1"))
    parser.add_argument("--phase2", type=Path, default=Path("runs/phase2"))
    parser.add_argument("--lexicons", type=Path, default=Path("data/lexicons"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/phase2/results/reports/phase1_vs_phase2.json"),
    )
    args = parser.parse_args()

    result = compare(args.phase1, args.phase2, args.lexicons)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    csv_path = args.output.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=result["aggregate_metrics"][0].keys())
        writer.writeheader()
        writer.writerows(result["aggregate_metrics"])

    print("\nPhase 1 vs Phase 2 automatic metrics")
    for row in result["aggregate_metrics"]:
        print(
            f"  S{row['setup']} {row['category']:10s} "
            f"F1 {row['phase1_f1']:.4f} -> {row['phase2_f1']:.4f} "
            f"(delta {row['f1_delta']:+.4f})"
        )
    print(f"\nwrote {args.output}")
    print(f"wrote {csv_path}")


if __name__ == "__main__":
    main()
