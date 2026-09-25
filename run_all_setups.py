#!/usr/bin/env python
"""Run the COMPLETE benchmark: every setup end to end, then the three-way comparison.

Use this once all three setups are built and signed off. It chains the existing
``run_pipeline`` (download -> extract -> distil -> freeze -> generate -> eval) for Setups 1, 2
and 3 in turn, then reads each setup's metrics report and writes a single cross-setup comparison
(``results/reports/setup1_vs_setup2_vs_setup3.json``) with per-category P/R/F1 and deltas vs Setup 1.

    python run_all_setups.py                      # setups 1,2,3: full run, then compare
    python run_all_setups.py --setups 1,2         # only these setups
    python run_all_setups.py --start generate --allow-generate  # regenerate from frozen briefs
    python run_all_setups.py --start eval          # just re-score existing generations, then compare
    python run_all_setups.py --compare-only        # skip running; only (re)build the comparison
    python run_all_setups.py --cross-generator-only # offline Gemini vs DeepSeek comparison
    python run_all_setups.py --continue-on-error   # keep going if one setup isn't ready yet
    python run_all_setups.py --help                # all options

The model stages (distil, generate) need ``GEMINI_API_KEY`` in ``.env``; offline slices
(freeze, eval, and the comparison) do not. This is a thin orchestrator over ``exdeval``; for a bare
single-setup run the installed console command ``exdeval run --setup N`` does the same job.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from exdeval.config import load_config
from exdeval.paths import metrics_report_path, reports_dir
from exdeval.pipeline import GATED_STAGES, STAGES, run_pipeline, stage_slice

logger = logging.getLogger("run_all_setups")

CATEGORIES = ("datasets", "baselines", "metrics")
COMPARISON_NAME = "setup1_vs_setup2_vs_setup3.json"
ROOT = Path(__file__).resolve().parent
CROSS_GENERATOR_ANALYSIS = ROOT / "runs" / "deepseek_replication" / "analyse.py"
CROSS_GENERATOR_REPORT = (
    ROOT / "runs" / "deepseek_replication" / "results" / "reports" / "cross_generator_analysis.json"
)


def _parse_setups(raw: str) -> list[int]:
    """Parse the ``--setups`` string into a validated list; empty input means all three."""
    try:
        setups = [int(s) for s in raw.replace(" ", "").split(",") if s]
    except ValueError as exc:  # noqa: TRY003
        raise SystemExit(f"--setups must be comma-separated integers, got {raw!r}") from exc
    for s in setups:
        if s not in (1, 2, 3):
            raise SystemExit(f"unknown setup {s}; choose from 1, 2, 3")
    return setups or [1, 2, 3]


def _collect_metrics(config, setup: int) -> dict | None:
    """Return a compact {category: {p,r,f1,macro_f1}, n_papers} dict, or None if not scored yet."""
    path = metrics_report_path(config, setup=setup)
    if not path.is_file():
        return None
    report = json.loads(path.read_text(encoding="utf-8"))
    out: dict = {"n_papers": report.get("n_papers")}
    for cat in CATEGORIES:
        block = report.get("per_category", {}).get(cat)
        if not block:
            continue
        micro = block["micro"]
        out[cat] = {
            "precision": round(micro["precision"], 4),
            "recall": round(micro["recall"], 4),
            "f1": round(micro["f1"], 4),
            "macro_f1": round(block["macro_f1"], 4),
        }
    return out


def build_comparison(config, setups: list[int]) -> dict:
    """Assemble the cross-setup comparison from each setup's metrics report."""
    per_setup: dict[str, dict] = {}
    for s in setups:
        m = _collect_metrics(config, s)
        if m is None:
            logger.warning("no metrics report for setup %d — skipping it in the comparison", s)
            continue
        per_setup[str(s)] = m

    deltas: dict[str, dict] = {}
    base = per_setup.get("1")
    if base:
        for s, m in per_setup.items():
            if s == "1":
                continue
            d = {}
            for cat in CATEGORIES:
                if cat in m and cat in base:
                    d[f"{cat}_f1"] = round(m[cat]["f1"] - base[cat]["f1"], 4)
            deltas[s] = d

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "setups_compared": sorted(per_setup, key=int),
        "per_setup": per_setup,
        "deltas_vs_setup1": deltas,
    }


def _print_table(comparison: dict) -> None:
    """Pretty-print the cross-setup micro-F1 table (and deltas vs Setup 1) to stdout."""
    per_setup = comparison["per_setup"]
    if not per_setup:
        print("\n(no scored setups yet — run generation + eval first)")
        return
    print("\n" + "=" * 60)
    print("CROSS-SETUP COMPARISON — micro F1 by category")
    print("=" * 60)
    print(f"  {'setup':22s} {'datasets':>9} {'baselines':>10} {'metrics':>8}")
    labels = {"1": "1 idea-only", "2": "2 detailed-methods", "3": "3 related-work"}
    for s in sorted(per_setup, key=int):
        m = per_setup[s]
        cells = [f"{m[c]['f1']:.3f}" if c in m else "  -  " for c in CATEGORIES]
        print(f"  {labels.get(s, 'setup ' + s):22s} {cells[0]:>9} {cells[1]:>10} {cells[2]:>8}")
    deltas = comparison["deltas_vs_setup1"]
    if deltas:
        print("\n  delta vs Setup 1 (F1; + = more context helped):")
        for s in sorted(deltas, key=int):
            parts = ", ".join(f"{k.replace('_f1', '')} {v:+.3f}" for k, v in deltas[s].items())
            print(f"    setup {s}: {parts}")
    print("=" * 60)


def run_cross_generator_analysis() -> dict:
    """Rebuild and return the frozen Gemini--DeepSeek comparison.

    The delegated analysis reads existing reports and generations only. It does not call either
    provider API. Running it as a subprocess preserves the locked analysis script as the single
    implementation of the preregistered statistical families.
    """
    missing = [name for name in ("numpy", "scipy") if importlib.util.find_spec(name) is None]
    if missing:
        raise RuntimeError(
            "cross-generator statistics require the analysis dependencies "
            f"({', '.join(missing)} missing); run: uv sync --extra analysis"
        )
    if not CROSS_GENERATOR_ANALYSIS.is_file():
        raise FileNotFoundError(
            f"cross-generator analysis script not found: {CROSS_GENERATOR_ANALYSIS}"
        )
    subprocess.run(
        [sys.executable, str(CROSS_GENERATOR_ANALYSIS)],
        cwd=ROOT,
        check=True,
    )
    if not CROSS_GENERATOR_REPORT.is_file():
        raise FileNotFoundError(
            f"cross-generator analysis did not write its report: {CROSS_GENERATOR_REPORT}"
        )
    return json.loads(CROSS_GENERATOR_REPORT.read_text(encoding="utf-8"))


def _print_cross_generator_table(report: dict) -> None:
    """Print the Gemini-vs-DeepSeek paired-difference table and Holm-survival tallies."""
    rows = report.get("cross_model", [])
    print("\n" + "=" * 76)
    print("GEMINI VS DEEPSEEK — paired per-paper F1 differences")
    print("DeepSeek minus Gemini; positive values favour DeepSeek")
    print("=" * 76)
    print(
        f"  {'setup':7s} {'category':10s} {'mean delta':>11s} {'Holm p':>10s} {'significant':>12s}"
    )
    for row in sorted(rows, key=lambda item: (item["setup"], CATEGORIES.index(item["category"]))):
        significant = "yes" if row["significant_at_0.05_holm"] else "no"
        print(
            f"  S{row['setup']:<6d} {row['category']:10s} {row['mean_delta']:>+11.4f} "
            f"{row['p_holm']:>10.6f} {significant:>12s}"
        )

    paired_significant = sum(row["significant_at_0.05_holm"] for row in rows)
    interactions = report.get("model_by_context_interactions", [])
    interaction_significant = sum(row["significant_at_0.05_holm"] for row in interactions)
    print(f"\n  {paired_significant}/{len(rows)} paired differences survive Holm")
    print(
        f"  {interaction_significant}/{len(interactions)} model-by-context interactions "
        "survive Holm"
    )
    print("=" * 76)


def main(argv: list[str] | None = None) -> int:
    """Parse args, run the requested setups (unless a compare/cross-only mode), then write and
    print the comparison. Returns a process exit code: 0 ok, 1 some setup didn't complete, 2 the
    gated-stage refusal."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="run_all_setups",
        description="Run every setup end to end, then build the three-way comparison.",
    )
    parser.add_argument("--config", default="config.yaml", help="path to config.yaml")
    parser.add_argument(
        "--setups", default="1,2,3", help="comma-separated setups to run (default: 1,2,3)"
    )
    parser.add_argument("--start", choices=STAGES, default="download", help="first stage per setup")
    parser.add_argument("--stop", choices=STAGES, default="eval", help="last stage per setup")
    parser.add_argument(
        "--compare-only",
        action="store_true",
        help="skip running the pipeline; only (re)build the comparison from existing reports",
    )
    parser.add_argument(
        "--cross-generator-only",
        action="store_true",
        help="offline: rebuild and print the locked Gemini-vs-DeepSeek comparison for S1/S2/S3; "
        "makes no API calls",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="keep going to the next setup (and the comparison) if one setup fails",
    )
    parser.add_argument(
        "--allow-generate",
        action="store_true",
        help="REQUIRED to run the gated stages (freeze, generate). Without it, a stage range that "
        "includes freeze/generate is refused — freeze mutates frozen inputs, generation spends "
        "real API calls, and Setup 2/3 are gated on an explicit opt-in.",
    )
    args = parser.parse_args(argv)

    # --cross-generator-only is a standalone offline mode: it never touches config/setups or the
    # pipeline, just rebuilds the locked stats report and returns. Handle it before we load config.
    if args.cross_generator_only:
        try:
            report = run_cross_generator_analysis()
        except (
            FileNotFoundError,
            RuntimeError,
            subprocess.CalledProcessError,
            json.JSONDecodeError,
        ) as exc:
            logger.error("cross-generator analysis failed: %s", exc)
            return 1
        _print_cross_generator_table(report)
        print(f"\nwrote {CROSS_GENERATOR_REPORT}")
        return 0

    config = load_config(args.config)
    setups = _parse_setups(args.setups)

    # Safety gate: never freeze/generate unless the operator explicitly opts in.
    if not args.compare_only:
        gated = GATED_STAGES.intersection(stage_slice(args.start, args.stop))
        if gated and not args.allow_generate:
            logger.error(
                "REFUSING to run gated stage(s) %s without --allow-generate.\n"
                "Freeze mutates frozen inputs and generation calls the LLM (real cost); Setups 2/3 "
                "are gated on "
                "opt-in. Re-run with --allow-generate once you intend to, or use an offline slice "
                "(e.g. --stop freeze is still gated; --start eval / --compare-only are safe).",
                ", ".join(sorted(gated)),
            )
            return 2

    failures: list[tuple[int, str]] = []
    if not args.compare_only:
        for s in setups:
            logger.info("\n########## SETUP %d : %s -> %s ##########", s, args.start, args.stop)
            try:
                run_pipeline(
                    config,
                    setup=s,
                    start=args.start,
                    stop=args.stop,
                    allow_generate=args.allow_generate,
                )
            except SystemExit as exc:  # key-guard or explicit abort inside run_pipeline
                msg = str(exc)
                logger.error("setup %d aborted: %s", s, msg)
                failures.append((s, msg))
                if not args.continue_on_error:
                    logger.error("stopping (use --continue-on-error to run the rest)")
                    break
            except Exception as exc:  # noqa: BLE001 - report and optionally continue
                logger.error("setup %d failed: %s", s, exc)
                failures.append((s, str(exc)))
                if not args.continue_on_error:
                    break

    # The comparison always runs last, whether we just ran the setups or came in via --compare-only.
    # It reads whatever metrics reports exist on disk, so it degrades gracefully if a setup is
    # unscored (that setup is simply left out of the table).
    comparison = build_comparison(config, setups)
    out = reports_dir(config) / COMPARISON_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    _print_table(comparison)
    print(f"\nwrote {out}")

    if failures:
        print("\nSetups that did not complete:")
        for s, msg in failures:
            print(f"  - setup {s}: {msg.splitlines()[0]}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
