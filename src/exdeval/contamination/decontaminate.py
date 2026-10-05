"""Re-run the three-way comparison with likely-memorised papers removed from the test set.

The closed-book probe asks the model for a paper's design from its title and publication details
alone. A paper it can reconstruct that way does not test design ability — whether through recall of
the paper or because the title gives the design away — so it is excluded and every headline number
and significance test is recomputed on the papers that remain. Each threshold in the sweep is an
independent analysis; ``None`` is the full test set, kept as the reference row.

Offline: reads the probe report and the per-setup metrics reports, re-scores nothing.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from ..config import Config
from ..eval.stats import paired_tests, pooled_micro
from ..paths import metrics_report_path, reports_dir


def flagged(probe_report: dict, threshold: float) -> set[str]:
    """Stems whose closed-book mean F1 reaches ``threshold``."""
    return {p["stem"] for p in probe_report["per_paper"] if p["closed_book_f1"] >= threshold}


def decontaminated_report(
    config: Config, probe_path: Path, thresholds: list[float], setups: tuple[int, ...] = (1, 2, 3)
) -> dict:
    probe = json.loads(Path(probe_path).read_text(encoding="utf-8"))
    per_paper = {}
    for s in setups:
        path = metrics_report_path(config, setup=s)
        if path.is_file():
            per_paper[s] = json.loads(path.read_text(encoding="utf-8"))["per_paper"]
    if not per_paper:
        raise FileNotFoundError(f"no setup metrics in {reports_dir(config)} — run `exdeval eval`")

    analyses = []
    for threshold in [None, *thresholds]:
        exclude = set() if threshold is None else flagged(probe, threshold)
        kept = {s: set(pp) - exclude for s, pp in per_paper.items()}
        analyses.append(
            {
                "threshold": threshold,
                "excluded": sorted(exclude),
                "n_papers": {s: len(k) for s, k in kept.items()},
                "micro": {s: pooled_micro(per_paper[s], k) for s, k in kept.items()},
                "tests": paired_tests(per_paper, exclude=exclude),
            }
        )
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "probe_report": str(probe_path),
        "rule": "exclude a paper when its closed-book (title + venue only) mean F1 >= threshold",
        "preregistered_threshold": probe.get("flag_threshold"),
        "analyses": analyses,
    }


def decontaminated_report_path(config: Config) -> Path:
    return reports_dir(config) / "decontaminated_comparison.json"
