"""One paper's predicted design vs. gold, aligned for side-by-side display.

This is the presentation seam over :mod:`exdeval.eval.matching`: it runs the *same* name-set matcher
the corpus metrics use, but emits row-per-item verdicts (matched / missed / spurious) and the per-paper
P/R/F1 derived from exactly those verdicts — so a demo table and its scores can never disagree.
"""

from __future__ import annotations

from dataclasses import dataclass

from .matching import match_names
from .metrics import CATEGORIES, PRF, prf_from_counts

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


def _names(design: dict, category: str) -> list[str]:
    return [item.get("name", "") for item in design.get(category, [])]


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
        # Reuse the exact corpus matcher so display verdicts and scores can't drift apart.
        cm = match_names(
            _names(gold_design, category),
            _names(pred_design, category),
            aliases=aliases,
            threshold=threshold,
        )
        # Fixed emit order (matched → missed → spurious) keeps the rendered table stable per run.
        for m in cm.matched:
            rows.append(ComparisonRow(category, m.gold, m.pred, MATCHED))
        for g in cm.unmatched_gold:
            rows.append(ComparisonRow(category, g, "", MISSED))
        for p in cm.unmatched_pred:
            rows.append(ComparisonRow(category, "", p, SPURIOUS))
    return rows


def score_rows(rows: list[ComparisonRow]) -> dict[str, PRF]:
    """Per-category P/R/F1 counted straight off the comparison rows (verdicts → tp/fn/fp)."""
    # Per-category tally stored as [tp, fn, fp] — note the order differs from prf_from_counts'
    # (tp, fp, fn) signature, so the unpacking at the return reshuffles fn/fp accordingly.
    counts: dict[str, list[int]] = {}
    for row in rows:
        tp, fn, fp = counts.setdefault(row.category, [0, 0, 0])
        if row.verdict == MATCHED:
            counts[row.category][0] = tp + 1
        elif row.verdict == MISSED:
            counts[row.category][1] = fn + 1
        else:  # SPURIOUS
            counts[row.category][2] = fp + 1
    # Reorder [tp, fn, fp] → prf_from_counts(tp, fp, fn) on the way out.
    return {cat: prf_from_counts(tp, fp, fn) for cat, (tp, fn, fp) in counts.items()}
