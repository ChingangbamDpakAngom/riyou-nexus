"""Deterministic leakage guard.

After DeepSeek distils a brief (convenience, not trusted), this guard strips any evaluation specific
that survived — gazetteer names (dataset / metric / baseline) and result-shaped numbers — *including
anything the model recalled from training*. **The rules are the contract; the model is not.**

``strip_leakage`` returns the cleaned text and the list of removed surface forms. ``is_clean`` is the
gate: a brief is clean iff the guard finds nothing left to remove.
"""

from __future__ import annotations

import re

from .gazetteer import Gazetteer

REDACTION = "[REMOVED]"

# Result-shaped numbers: percentages, decimals (scores), and metric@k forms (P@10, R@5).
_NUMBER_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\b\d+(?:\.\d+)?\s*%"),  # 95%, 12.3 %
    re.compile(r"\b\d+\.\d+\b"),  # 0.89, 41.2  (decimal scores)
    re.compile(r"\b[A-Za-z]+\d*@\d+\b"),  # P@10, R@5, nDCG@10
]


def _name_pattern(names: set[str]) -> re.Pattern[str] | None:
    """One alternation over all gazetteer names, longest-first so ``ROUGE-L`` wins over ``ROUGE``.

    Boundaries are custom (not ``\\b``) because names contain hyphens/digits: we require the match to
    not be flanked by a word character, so suffixes stay discriminating.
    """
    if not names:
        return None
    ordered = sorted(names, key=len, reverse=True)
    alternation = "|".join(re.escape(n) for n in ordered)
    return re.compile(rf"(?<!\w)(?:{alternation})(?!\w)", re.IGNORECASE)


def strip_leakage(text: str, gz: Gazetteer) -> tuple[str, list[str]]:
    """Strip gazetteer names + result numbers from ``text``.

    Returns ``(clean_text, removed_terms)`` where ``removed_terms`` lists every redacted surface form
    (in document order, duplicates preserved) for the verify strip-diff and audit log.
    """
    removed: list[str] = []

    def _redact(match: re.Match[str]) -> str:
        removed.append(match.group(0))
        return REDACTION

    cleaned = text
    name_re = _name_pattern(gz.all_names)
    if name_re is not None:
        cleaned = name_re.sub(_redact, cleaned)
    for pattern in _NUMBER_PATTERNS:
        cleaned = pattern.sub(_redact, cleaned)

    # Collapse whitespace and any redaction runs left behind.
    cleaned = re.sub(rf"(?:\s*{re.escape(REDACTION)}\s*)+", f" {REDACTION} ", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return cleaned, removed


def is_clean(text: str, gz: Gazetteer) -> bool:
    """True iff the guard would remove nothing from ``text`` (no leaked name or result number)."""
    _, removed = strip_leakage(text, gz)
    return not removed
