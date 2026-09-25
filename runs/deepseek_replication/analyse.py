"""Deterministic preregistered analysis for the Gemini--DeepSeek replication."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from statistics import mean, median

import numpy as np
from scipy.stats import friedmanchisquare, wilcoxon

from exdeval.eval.metrics import CATEGORIES, evaluate
from exdeval.scrub.gazetteer import Gazetteer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GEMINI = ROOT / "runs" / "phase2"
DEEPSEEK = HERE
OUTPUT = HERE / "results" / "reports" / "cross_generator_analysis.json"
SEED = 20260814
BOOTSTRAPS = 10_000
PERMUTATIONS = 100_000
SETUPS = (1, 2, 3)
PAIRS = ((1, 2), (1, 3), (2, 3))
THRESHOLDS = (0.75, 0.82, 0.90)


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _reports(root: Path) -> dict[int, dict]:
    return {
        setup: _read(root / "results" / "reports" / f"setup{setup}_metrics.json")
        for setup in SETUPS
    }


def _holm(rows: list[dict], key: str = "p_raw") -> None:
    order = sorted(range(len(rows)), key=lambda i: rows[i][key])
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (len(rows) - rank) * rows[index][key]))
        rows[index]["p_holm"] = round(running, 6)
        rows[index]["significant_at_0.05_holm"] = running < 0.05


def _bootstrap_ci(values: list[float], seed: int) -> list[float]:
    array = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    estimates = np.empty(BOOTSTRAPS)
    for start in range(0, BOOTSTRAPS, 1_000):
        stop = min(start + 1_000, BOOTSTRAPS)
        indices = rng.integers(0, len(array), size=(stop - start, len(array)))
        estimates[start:stop] = array[indices].mean(axis=1)
    low, high = np.quantile(estimates, (0.025, 0.975))
    return [round(float(low), 4), round(float(high), 4)]


def _wilcoxon(values: list[float]) -> tuple[float, float]:
    if not any(value != 0 for value in values):
        return 0.0, 1.0
    result = wilcoxon(values, alternative="two-sided")
    return float(result.statistic), float(result.pvalue)


def _paired_summary(values: list[float], seed: int) -> dict:
    statistic, p_value = _wilcoxon(values)
    loo = (
        [mean(values[:i] + values[i + 1 :]) for i in range(len(values))] if len(values) > 1 else []
    )
    return {
        "n_pairs": len(values),
        "n_nonzero": sum(value != 0 for value in values),
        "mean_delta": round(mean(values), 4),
        "mean_delta_bootstrap_95_ci": _bootstrap_ci(values, seed),
        "median_delta": round(median(values), 4),
        "wins_ties_losses": {
            "positive": sum(value > 0 for value in values),
            "zero": sum(value == 0 for value in values),
            "negative": sum(value < 0 for value in values),
        },
        "leave_one_out_mean_delta_range": (
            [round(min(loo), 4), round(max(loo), 4)] if loo else None
        ),
        "wilcoxon_w": round(statistic, 4),
        "p_raw": round(p_value, 8),
    }


def _values(report: dict, stems: list[str], category: str) -> list[float]:
    return [report["per_paper"][stem][category]["f1"] for stem in stems]


def _within(deepseek: dict[int, dict]) -> dict:
    common = sorted(set.intersection(*(set(deepseek[s]["per_paper"]) for s in SETUPS)))
    omnibus = []
    for category in CATEGORIES:
        samples = [_values(deepseek[s], common, category) for s in SETUPS]
        if all(a == b == c for a, b, c in zip(*samples, strict=True)):
            statistic, p_value = 0.0, 1.0
        else:
            result = friedmanchisquare(*samples)
            statistic, p_value = float(result.statistic), float(result.pvalue)
        omnibus.append(
            {
                "category": category,
                "n_complete_blocks": len(common),
                "friedman_chi2": round(statistic, 4),
                "p_raw": round(p_value, 8),
            }
        )
    _holm(omnibus)

    paired = []
    for index, (left, right) in enumerate(PAIRS):
        stems = sorted(set(deepseek[left]["per_paper"]) & set(deepseek[right]["per_paper"]))
        for category_index, category in enumerate(CATEGORIES):
            differences = [
                deepseek[right]["per_paper"][stem][category]["f1"]
                - deepseek[left]["per_paper"][stem][category]["f1"]
                for stem in stems
            ]
            paired.append(
                {
                    "contrast": f"S{right}-S{left}",
                    "category": category,
                    **_paired_summary(differences, SEED + 10 * index + category_index),
                }
            )
    _holm(paired)
    return {"friedman_omnibus": omnibus, "paired_context_contrasts": paired}


def _cross_model(gemini: dict[int, dict], deepseek: dict[int, dict]) -> list[dict]:
    rows = []
    for setup in SETUPS:
        stems = sorted(set(gemini[setup]["per_paper"]) & set(deepseek[setup]["per_paper"]))
        for category_index, category in enumerate(CATEGORIES):
            differences = [
                deepseek[setup]["per_paper"][stem][category]["f1"]
                - gemini[setup]["per_paper"][stem][category]["f1"]
                for stem in stems
            ]
            rows.append(
                {
                    "setup": setup,
                    "category": category,
                    "direction": "DeepSeek minus Gemini",
                    **_paired_summary(differences, SEED + 100 + 10 * setup + category_index),
                }
            )
    _holm(rows)
    return rows


def _sign_flip_p(values: list[float], seed: int) -> float:
    observed = abs(mean(values))
    if observed == 0 and not any(values):
        return 1.0
    array = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    extreme = 0
    for start in range(0, PERMUTATIONS, 5_000):
        size = min(5_000, PERMUTATIONS - start)
        signs = rng.choice((-1.0, 1.0), size=(size, len(array)))
        estimates = np.abs((signs * array).mean(axis=1))
        extreme += int(np.count_nonzero(estimates >= observed - 1e-15))
    return (extreme + 1) / (PERMUTATIONS + 1)


def _interactions(gemini: dict[int, dict], deepseek: dict[int, dict]) -> list[dict]:
    rows = []
    for pair_index, (left, right) in enumerate(PAIRS):
        stems = sorted(
            set(gemini[left]["per_paper"])
            & set(gemini[right]["per_paper"])
            & set(deepseek[left]["per_paper"])
            & set(deepseek[right]["per_paper"])
        )
        for category_index, category in enumerate(CATEGORIES):
            values = []
            for stem in stems:
                ds_change = (
                    deepseek[right]["per_paper"][stem][category]["f1"]
                    - deepseek[left]["per_paper"][stem][category]["f1"]
                )
                gemini_change = (
                    gemini[right]["per_paper"][stem][category]["f1"]
                    - gemini[left]["per_paper"][stem][category]["f1"]
                )
                values.append(ds_change - gemini_change)
            seed = SEED + 200 + 10 * pair_index + category_index
            loo = [mean(values[:i] + values[i + 1 :]) for i in range(len(values))]
            rows.append(
                {
                    "context_contrast": f"S{right}-S{left}",
                    "category": category,
                    "direction": "DeepSeek context effect minus Gemini context effect",
                    "n_pairs": len(values),
                    "mean_difference_in_differences": round(mean(values), 4),
                    "bootstrap_95_ci": _bootstrap_ci(values, seed),
                    "median_difference_in_differences": round(median(values), 4),
                    "leave_one_out_mean_range": [round(min(loo), 4), round(max(loo), 4)],
                    "p_raw": round(_sign_flip_p(values, seed), 8),
                }
            )
    _holm(rows)
    return rows


def _load_designs(directory: Path) -> dict[str, dict]:
    return {
        path.stem: _read(path).get("experimental_design", {})
        for path in sorted(directory.glob("*.json"))
    }


def _matcher_sensitivity() -> list[dict]:
    gold = _load_designs(ROOT / "data" / "annotations")
    aliases = Gazetteer.load(ROOT / "data" / "lexicons").aliases
    rows = []
    for model, root in (("Gemini", GEMINI), ("DeepSeek", DEEPSEEK)):
        for setup in SETUPS:
            pred = _load_designs(root / "data" / "generations" / f"setup{setup}")
            for threshold in THRESHOLDS:
                report = evaluate(gold, pred, aliases=aliases, threshold=threshold)
                for category in CATEGORIES:
                    rows.append(
                        {
                            "model": model,
                            "setup": setup,
                            "category": category,
                            "threshold": threshold,
                            "micro_f1": report["per_category"][category]["micro"]["f1"],
                            "macro_f1": report["per_category"][category]["macro_f1"],
                        }
                    )
    return rows


def _flagged(root: Path) -> set[str]:
    report = _read(root / "results" / "reports" / "contamination_probe.json")
    return {row["stem"] for row in report["per_paper"] if row["suspect_memorised"]}


def _exclusion_robustness(gemini: dict[int, dict], deepseek: dict[int, dict]) -> dict:
    flags = {"Gemini": _flagged(GEMINI), "DeepSeek": _flagged(DEEPSEEK)}
    union = flags["Gemini"] | flags["DeepSeek"]
    rows = []
    for model, reports in (("Gemini", gemini), ("DeepSeek", deepseek)):
        for policy, excluded in (("own_model_flags", flags[model]), ("union_flags", union)):
            for setup in SETUPS:
                stems = sorted(set(reports[setup]["per_paper"]) - excluded)
                for category in CATEGORIES:
                    values = _values(reports[setup], stems, category)
                    rows.append(
                        {
                            "model": model,
                            "policy": policy,
                            "setup": setup,
                            "category": category,
                            "n": len(stems),
                            "macro_f1": round(mean(values), 4),
                        }
                    )
    return {
        "gemini_flagged": len(flags["Gemini"]),
        "deepseek_flagged": len(flags["DeepSeek"]),
        "union_flagged": len(union),
        "results": rows,
    }


def _venue_splits(gemini: dict[int, dict], deepseek: dict[int, dict]) -> list[dict]:
    venue = {}
    with (ROOT / "data" / "manifest.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            venue[row["stem"]] = row["anthology_id"].split(".")[1].split("-")[0].upper()
    rows = []
    for model, reports in (("Gemini", gemini), ("DeepSeek", deepseek)):
        for setup in SETUPS:
            for group in ("ACL", "AACL"):
                stems = sorted(
                    stem for stem in reports[setup]["per_paper"] if venue.get(stem) == group
                )
                for category in CATEGORIES:
                    rows.append(
                        {
                            "model": model,
                            "setup": setup,
                            "venue": group,
                            "category": category,
                            "n": len(stems),
                            "macro_f1": round(mean(_values(reports[setup], stems, category)), 4),
                        }
                    )
    return rows


def main() -> None:
    gemini = _reports(GEMINI)
    deepseek = _reports(DEEPSEEK)
    result = {
        "analysis_status": "specified before the DeepSeek primary results; deterministic rerun",
        "gemini_run": str(GEMINI.relative_to(ROOT)),
        "deepseek_run": str(DEEPSEEK.relative_to(ROOT)),
        "random_seed": SEED,
        "bootstrap_resamples": BOOTSTRAPS,
        "sign_flip_permutations": PERMUTATIONS,
        "multiple_testing_families": {
            "friedman": "Holm across 3 category omnibus tests",
            "within_deepseek": "Holm across 9 context-pair/category tests",
            "cross_model": "Holm across 9 setup/category tests",
            "interactions": "Holm across 9 context-contrast/category tests",
        },
        "within_deepseek": _within(deepseek),
        "cross_model": _cross_model(gemini, deepseek),
        "model_by_context_interactions": _interactions(gemini, deepseek),
        "robustness": {
            "matcher_threshold_sensitivity": _matcher_sensitivity(),
            "contamination_exclusions": _exclusion_robustness(gemini, deepseek),
            "venue_splits_exploratory": _venue_splits(gemini, deepseek),
        },
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    print("DeepSeek within-model context contrasts (mean per-paper F1 delta)")
    for row in result["within_deepseek"]["paired_context_contrasts"]:
        print(
            f"  {row['contrast']} {row['category']:10s} {row['mean_delta']:+.4f} "
            f"CI {row['mean_delta_bootstrap_95_ci']} p_Holm={row['p_holm']:.4f}"
        )
    print("\nModel-by-context interactions")
    for row in result["model_by_context_interactions"]:
        print(
            f"  {row['context_contrast']} {row['category']:10s} "
            f"DiD={row['mean_difference_in_differences']:+.4f} "
            f"p_Holm={row['p_holm']:.4f}"
        )
    print(f"\nwrote {OUTPUT}")


if __name__ == "__main__":
    main()
