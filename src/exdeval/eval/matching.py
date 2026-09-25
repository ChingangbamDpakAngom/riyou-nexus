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
    # Drop parentheticals, lowercase, then keep only [a-z0-9] so spacing/punctuation
    # differences ("CNN/DailyMail" vs "cnn daily mail") can't matter for equality.
    return re.sub(r"[^a-z0-9]+", "", _PARENS.sub(" ", text).lower())


def _features(name: str, aliases: dict[str, str]) -> _Features:
    # Everything is computed once per name and reused across all gold×pred comparisons.
    stripped = _PARENS.sub(" ", name).lower().strip()
    raw_norm = re.sub(r"[^a-z0-9]+", "", stripped)
    # Alias lookup tries the parenthetical-stripped form first, then the raw lowercased
    # name; falls back to the name itself so canon still works when there's no alias entry.
    canonical = aliases.get(stripped, aliases.get(name.strip().lower(), name))
    canon = _norm(canonical)
    tokens = [t for t in _SPLIT.split(stripped) if t]
    # Discriminators = bare numbers or single letters (ROUGE "1"/"2", the "-L" in ROUGE-L).
    # These are what must stay identical in the fuzzy pass so distinct variants never merge.
    discs = frozenset(t for t in tokens if t.isdigit() or len(t) == 1)
    # Base = the core name with discriminators and non-distinguishing qualifiers removed,
    # so "BART-large (MLE-trained)" and "BART" reduce to the same "bart" for fuzzy comparison.
    base_tokens = [t for t in tokens if not (t.isdigit() or len(t) == 1) and t not in _QUALIFIERS]
    return _Features(raw_norm, canon, "".join(base_tokens), discs)


def _pair(g: _Features, p: _Features, threshold: float) -> tuple[int, float, str] | None:
    """Return (priority, score, method) for a gold/pred pair, or None if they don't match.

    Priority encodes the cascade (3 exact > 2 alias > 1 fuzzy) so the greedy assignment
    below always prefers a stronger match method before falling back to a weaker one.
    """
    # Tier 1: identical after alnum normalisation — the safest match, score pinned to 1.0.
    if g.raw_norm and g.raw_norm == p.raw_norm:
        return (3, 1.0, "exact")
    # Tier 2: equal once both sides resolve through the alias table.
    if g.canon and g.canon == p.canon:
        return (2, 1.0, "alias")
    # Tier 3: guarded fuzzy. Only fires when the discriminator sets are *identical*, which is
    # what stops ROUGE-1/ROUGE-2/ROUGE-L collapsing; similarity is judged on the base names only.
    if g.discriminators == p.discriminators and g.base and p.base:
        ratio = SequenceMatcher(None, g.base, p.base).ratio()
        if ratio >= threshold:
            return (1, ratio, "fuzzy")
    return None


def match_names(
    gold: list[str], pred: list[str], *, aliases: dict[str, str], threshold: float = 0.82
) -> CategoryMatch:
    """Match predicted names against gold names (one-to-one, exact→alias→guarded fuzzy)."""
    # Dedupe while preserving first-seen order (dict.fromkeys) so results are deterministic
    # and a repeated name can't consume two match slots. Blank names are dropped.
    gold = list(dict.fromkeys(n.strip() for n in gold if n.strip()))
    pred = list(dict.fromkeys(n.strip() for n in pred if n.strip()))
    gf = {g: _features(g, aliases) for g in gold}
    pf = {p: _features(p, aliases) for p in pred}

    # Score every gold×pred pair that matches at all, then resolve to one-to-one greedily.
    candidates = []
    for g in gold:
        for p in pred:
            result = _pair(gf[g], pf[p], threshold)
            if result:
                priority, score, method = result
                candidates.append((priority, score, g, p, method))
    # Best matches first: exact > alias > fuzzy, then highest similarity. Iteration order of
    # gold/pred (stable from the dedupe above) is the implicit tie-break for equal-score pairs.
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)

    # Greedy one-to-one assignment: walk best-first and take a pair only if neither side is
    # already spoken for. Good enough here since exact/alias pairs (score 1.0) always win first.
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
