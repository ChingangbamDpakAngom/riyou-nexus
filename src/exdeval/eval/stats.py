"""Paired significance tests over per-paper F1, as reported in the dissertation's Table 3.

Two-sided Wilcoxon signed-rank on per-paper F1 differences, paired over the papers common to both
setups, zero differences dropped (SciPy's default), Holm step-down over every test in the family.
Micro P/R/F1 for any subset of papers is re-pooled from the per-paper tp/fp/fn counts, so a subset
never needs re-scoring.
"""

from __future__ import annotations

from scipy.stats import wilcoxon

from .metrics import CATEGORIES, prf_from_counts

PAIRS = ((1, 2), (1, 3), (2, 3))


def holm(pvalues: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, returned in the input order."""
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted = [0.0] * len(pvalues)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def pooled_micro(per_paper: dict[str, dict], stems: set[str]) -> dict[str, dict]:
    """Micro P/R/F1 per category, pooled over ``stems`` from a metrics report's per-paper counts."""
    out = {}
    for cat in CATEGORIES:
        tp = sum(per_paper[s][cat]["tp"] for s in stems)
        fp = sum(per_paper[s][cat]["fp"] for s in stems)
        fn = sum(per_paper[s][cat]["fn"] for s in stems)
        out[cat] = prf_from_counts(tp, fp, fn).as_dict()
    return out


def paired_tests(per_paper: dict[int, dict[str, dict]], *, exclude: set[str] = frozenset()) -> list:
    """Wilcoxon + Holm for every setup pair x category, skipping papers in ``exclude``."""
    tests = []
    for a, b in PAIRS:
        if a not in per_paper or b not in per_paper:
            continue
        common = sorted((set(per_paper[a]) & set(per_paper[b])) - exclude)
        for cat in CATEGORIES:
            deltas = [per_paper[b][s][cat]["f1"] - per_paper[a][s][cat]["f1"] for s in common]
            nonzero = [d for d in deltas if d != 0]
            tests.append(
                {
                    "pair": f"S{a} vs S{b}",
                    "category": cat,
                    "n_pairs": len(common),
                    "n_nonzero": len(nonzero),
                    "mean_f1_delta": round(sum(deltas) / len(deltas), 4) if deltas else 0.0,
                    "p_raw": float(wilcoxon(nonzero)[1]) if nonzero else 1.0,
                }
            )
    for test, p in zip(tests, holm([t["p_raw"] for t in tests]), strict=True):
        test["p_raw"] = round(test["p_raw"], 4)
        test["p_holm"] = round(p, 4)
        test["significant_at_0.05_holm"] = p < 0.05
    return tests
