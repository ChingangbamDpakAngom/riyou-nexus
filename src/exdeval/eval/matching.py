"""Name-set matching: exact → alias → guarded fuzzy, suffix-preserving, one-to-one.

A predicted design item matches a gold item by **name only** (citations/details are never scored).
The match is deliberately conservative about *discriminating suffixes* — ``ROUGE-1``, ``ROUGE-2`` and
``ROUGE-L`` are three distinct items and must never collapse into each other — while still tolerating
**non-discriminating qualifiers** the generator adds, e.g. ``ROUGE-1 F1`` ≈ ``ROUGE-1``,
``BART-large (MLE-trained)`` ≈ ``BART``, ``CNN/Daily Mail (CNNDM)`` ≈ ``CNN/DailyMail``.

Three passes, each gold item matched at most once (and each prediction used at most once):
1. **exact** — equal after normalisation (lowercase, drop punctuation/parentheticals).
2. **alias** — equal after resolving the shared ``data/lexicons/aliases.csv`` table.
3. **fuzzy (guarded)** — qualifier-stripped *base* names are similar (ratio ≥ threshold) **and** the
   discriminating-suffix sets (numbers / single letters like ``-L``) are identical.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

# Words that qualify a name without changing which dataset/baseline/metric it is.
_QUALIFIERS = {
    "large",
    "base",
    "small",
    "xl",
    "xxl",
    "mle",
    "rl",
    "tuned",
    "trained",
    "finetuned",
    "fine",
    "pretrained",
    "model",
    "models",
    "the",
    "a",
    "an",
    "score",
    "scores",
    "based",
    "f1",
    "fmeasure",
    "f",
    "version",
    "variant",
    "dataset",
    "benchmark",
    "metric",
}

_PARENS = re.compile(r"\([^)]*\)")
_SPLIT = re.compile(r"[\s/_+.-]+")


@dataclass(frozen=True)
class _Features:
    raw_norm: str  # alnum-only normalisation (for exact)
    canon: str  # alias-resolved normalisation (for alias-equality)
    base: str  # qualifier- and discriminator-stripped core (for fuzzy)
    discriminators: frozenset[str]  # numbers / single letters that distinguish variants


@dataclass(frozen=True)
class Match:
    gold: str
    pred: str
    method: str  # 'exact' | 'alias' | 'fuzzy'


@dataclass
class CategoryMatch:
    matched: list[Match]
    unmatched_gold: list[str]  # false negatives
    unmatched_pred: list[str]  # false positives


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _PARENS.sub(" ", text).lower())


def _features(name: str, aliases: dict[str, str]) -> _Features:
    stripped = _PARENS.sub(" ", name).lower().strip()
    raw_norm = re.sub(r"[^a-z0-9]+", "", stripped)
    canonical = aliases.get(stripped, aliases.get(name.strip().lower(), name))
    canon = _norm(canonical)
    tokens = [t for t in _SPLIT.split(stripped) if t]
    discs = frozenset(t for t in tokens if t.isdigit() or len(t) == 1)
    base_tokens = [t for t in tokens if not (t.isdigit() or len(t) == 1) and t not in _QUALIFIERS]
    return _Features(raw_norm, canon, "".join(base_tokens), discs)


def _pair(g: _Features, p: _Features, threshold: float) -> tuple[int, float, str] | None:
    """Return (priority, score, method) for a gold/pred pair, or None if they don't match."""
    if g.raw_norm and g.raw_norm == p.raw_norm:
        return (3, 1.0, "exact")
    if g.canon and g.canon == p.canon:
        return (2, 1.0, "alias")
    if g.discriminators == p.discriminators and g.base and p.base:
        ratio = SequenceMatcher(None, g.base, p.base).ratio()
        if ratio >= threshold:
            return (1, ratio, "fuzzy")
    return None


def match_names(
    gold: list[str], pred: list[str], *, aliases: dict[str, str], threshold: float = 0.82
) -> CategoryMatch:
    """Match predicted names against gold names (one-to-one, exact→alias→guarded fuzzy)."""
    gold = list(dict.fromkeys(n.strip() for n in gold if n.strip()))
    pred = list(dict.fromkeys(n.strip() for n in pred if n.strip()))
    gf = {g: _features(g, aliases) for g in gold}
    pf = {p: _features(p, aliases) for p in pred}

    candidates = []
    for g in gold:
        for p in pred:
            result = _pair(gf[g], pf[p], threshold)
            if result:
                priority, score, method = result
                candidates.append((priority, score, g, p, method))
    # Best matches first: exact > alias > fuzzy, then highest similarity.
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)

    used_g: set[str] = set()
    used_p: set[str] = set()
    matched: list[Match] = []
    for _priority, _score, g, p, method in candidates:
        if g in used_g or p in used_p:
            continue
        used_g.add(g)
        used_p.add(p)
        matched.append(Match(g, p, method))

    return CategoryMatch(
        matched=matched,
        unmatched_gold=[g for g in gold if g not in used_g],
        unmatched_pred=[p for p in pred if p not in used_p],
    )
