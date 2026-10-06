"""One paper's predicted design vs. gold, aligned for side-by-side display.

This is the presentation seam over :mod:`exdeval.eval.matching`: it runs the *same* name-set matcher
the corpus metrics use, but emits row-per-item verdicts (matched / missed / spurious) and the per-paper
P/R/F1 derived from exactly those verdicts — so a demo table and its scores can never disagree.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from ..config import Config
from ..paths import metrics_report_path
from .matching import match_names
from .metrics import CATEGORIES, PRF, _names, prf_from_counts

COMPARISON_NAME = "setup1_vs_setup2_vs_setup3.json"

# A matched item is a true positive; a gold item with no match is a miss (false negative); a predicted
# item with no match is spurious (false positive).
MATCHED = "matched"
MISSED = "missed"
SPURIOUS = "spurious"


@dataclass(frozen=True)
class ComparisonRow:
    """One category row: a gold name, the prediction it aligned to (if any), and the verdict."""

    category: str
    gold: str  # "" when the row is a spurious prediction
    pred: str  # "" when the row is a missed gold item
    verdict: str  # MATCHED | MISSED | SPURIOUS


def compare_design(
    gold_design: dict,
    pred_design: dict,
    *,
    aliases: dict[str, str],
    categories: tuple[str, ...] = CATEGORIES,
    threshold: float = 0.82,
) -> list[ComparisonRow]:
    """Align one paper's prediction against gold per category, matches first then misses then spurious."""
    rows: list[ComparisonRow] = []
    for category in categories:
        cm = match_names(
            _names(gold_design, category),
            _names(pred_design, category),
            aliases=aliases,
            threshold=threshold,
        )
        for m in cm.matched:
            rows.append(ComparisonRow(category, m.gold, m.pred, MATCHED))
        for g in cm.unmatched_gold:
            rows.append(ComparisonRow(category, g, "", MISSED))
        for p in cm.unmatched_pred:
            rows.append(ComparisonRow(category, "", p, SPURIOUS))
    return rows


def score_rows(rows: list[ComparisonRow]) -> dict[str, PRF]:
    """Per-category P/R/F1 counted straight off the comparison rows (verdicts → tp/fn/fp)."""
    counts: dict[str, list[int]] = {}
    for row in rows:
        tp, fn, fp = counts.setdefault(row.category, [0, 0, 0])
        if row.verdict == MATCHED:
            counts[row.category][0] = tp + 1
        elif row.verdict == MISSED:
            counts[row.category][1] = fn + 1
        else:
            counts[row.category][2] = fp + 1
    return {cat: prf_from_counts(tp, fp, fn) for cat, (tp, fn, fp) in counts.items()}


def build_comparison(config: Config, setups: tuple[int, ...] = (1, 2, 3)) -> dict:
    """Cross-setup comparison: micro P/R/F1 + macro-F1 per scored setup, and F1 deltas vs Setup 1.

    Reads only the metrics reports that exist, so a setup that has not been scored is left out
    rather than reported as zero.
    """
    per_setup: dict[str, dict] = {}
    for s in setups:
        path = metrics_report_path(config, setup=s)
        if not path.is_file():
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        per_setup[str(s)] = {"n_papers": report.get("n_papers")}
        for cat in CATEGORIES:
            block = report["per_category"].get(cat)
            if block:
                micro = block["micro"]
                per_setup[str(s)][cat] = {
                    "precision": round(micro["precision"], 4),
                    "recall": round(micro["recall"], 4),
                    "f1": round(micro["f1"], 4),
                    "macro_f1": round(block["macro_f1"], 4),
                }
    base = per_setup.get("1")
    deltas = {
        s: {
            f"{c}_f1": round(m[c]["f1"] - base[c]["f1"], 4)
            for c in CATEGORIES
            if c in m and c in base
        }
        for s, m in per_setup.items()
        if base and s != "1"
    }
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "setups_compared": sorted(per_setup, key=int),
        "per_setup": per_setup,
        "deltas_vs_setup1": deltas,
    }
