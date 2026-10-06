"""Per-category Precision / Recall / F1 from name-set matches, aggregated over a corpus.

A match is a true positive; an unmatched gold name is a false negative (the model missed it); an
unmatched prediction is a false positive (the model proposed something not in gold). Reported two ways:
- **micro** — pool TP/FP/FN across all papers, then compute P/R/F1 (weights papers by design size).
- **macro_f1** — mean of per-paper F1 (weights each paper equally).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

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
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return PRF(round(precision, 4), round(recall, 4), round(f1, 4), tp, fp, fn)


def prf(match: CategoryMatch) -> PRF:
    return prf_from_counts(len(match.matched), len(match.unmatched_pred), len(match.unmatched_gold))


def _names(design: dict, category: str) -> list[str]:
    return [item.get("name", "") for item in design.get(category, [])]


def load_designs(directory: Path) -> dict[str, dict]:
    """``{stem: experimental_design}`` for every gold or generation JSON in ``directory``."""
    return {
        f.stem: json.loads(f.read_text(encoding="utf-8")).get("experimental_design", {})
        for f in sorted(Path(directory).glob("*.json"))
    }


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
    stems = sorted(set(gold) & set(pred))
    totals = {cat: [0, 0, 0] for cat in CATEGORIES}  # tp, fp, fn
    per_paper: dict[str, dict] = {}
    macro: dict[str, list[float]] = {cat: [] for cat in CATEGORIES}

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
            totals[cat][0] += p.tp
            totals[cat][1] += p.fp
            totals[cat][2] += p.fn
            macro[cat].append(p.f1)

    per_category = {}
    for cat in CATEGORIES:
        tp, fp, fn = totals[cat]
        micro = prf_from_counts(tp, fp, fn)
        macro_f1 = round(sum(macro[cat]) / len(macro[cat]), 4) if macro[cat] else 0.0
        per_category[cat] = {"micro": micro.as_dict(), "macro_f1": macro_f1}

    return {
        "n_papers": len(stems),
        "threshold": threshold,
        "per_category": per_category,
        "per_paper": per_paper,
    }
