"""Per-category Precision / Recall / F1 from name-set matches, aggregated over a corpus.

A match is a true positive; an unmatched gold name is a false negative (the model missed it); an
unmatched prediction is a false positive (the model proposed something not in gold). Reported two ways:
- **micro** — pool TP/FP/FN across all papers, then compute P/R/F1 (weights papers by design size).
- **macro_f1** — mean of per-paper F1 (weights each paper equally).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .matching import CategoryMatch, match_names

CATEGORIES = ("datasets", "baselines", "metrics")


@dataclass
class PRF:
    precision: float
    recall: float
    f1: float
    tp: int
    fp: int
    fn: int

    def as_dict(self) -> dict:
        return asdict(self)


def prf_from_counts(tp: int, fp: int, fn: int) -> PRF:
    """P/R/F1 from raw counts. Empty denominators score 0.0 rather than raising."""
    # precision = of what we predicted, how much was right; recall = of what was gold, how much we caught.
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    # F1 = harmonic mean of the two; guarded so P=R=0 gives 0.0 instead of a divide-by-zero.
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    # Round to 4 dp so serialized reports are stable/diffable across runs.
    return PRF(round(precision, 4), round(recall, 4), round(f1, 4), tp, fp, fn)


def prf(match: CategoryMatch) -> PRF:
    # matched → TP, leftover preds → FP, leftover gold → FN.
    return prf_from_counts(len(match.matched), len(match.unmatched_pred), len(match.unmatched_gold))


def _names(design: dict, category: str) -> list[str]:
    # Pull just the name field; missing name defaults to "" (dropped later by the matcher).
    return [item.get("name", "") for item in design.get(category, [])]


def evaluate(
    gold: dict[str, dict],
    pred: dict[str, dict],
    *,
    aliases: dict[str, str],
    threshold: float = 0.82,
) -> dict:
    """Score predictions against gold (both keyed by stem; values are ``experimental_design`` dicts).

    Only papers present in *both* are scored.
    """
    # Intersection only (papers missing from either side aren't scored), sorted for a
    # deterministic, reproducible iteration order regardless of dict insertion order.
    stems = sorted(set(gold) & set(pred))
    totals = {cat: [0, 0, 0] for cat in CATEGORIES}  # running [tp, fp, fn] pooled for micro
    per_paper: dict[str, dict] = {}
    macro: dict[str, list[float]] = {cat: [] for cat in CATEGORIES}  # per-paper F1s for macro

    for stem in stems:
        per_paper[stem] = {}
        for cat in CATEGORIES:
            cm = match_names(
                _names(gold[stem], cat),
                _names(pred[stem], cat),
                aliases=aliases,
                threshold=threshold,
            )
            p = prf(cm)
            per_paper[stem][cat] = p.as_dict()
            # Accumulate counts for micro (pool then divide) and collect this paper's F1 for macro.
            totals[cat][0] += p.tp
            totals[cat][1] += p.fp
            totals[cat][2] += p.fn
            macro[cat].append(p.f1)

    per_category = {}
    for cat in CATEGORIES:
        # micro: compute P/R/F1 from pooled counts — larger designs pull more weight.
        tp, fp, fn = totals[cat]
        micro = prf_from_counts(tp, fp, fn)
        # macro: unweighted mean of per-paper F1 — every paper counts the same, tiny ones included.
        macro_f1 = round(sum(macro[cat]) / len(macro[cat]), 4) if macro[cat] else 0.0
        per_category[cat] = {"micro": micro.as_dict(), "macro_f1": macro_f1}

    return {
        "n_papers": len(stems),
        "threshold": threshold,
        "per_category": per_category,
        "per_paper": per_paper,
    }
