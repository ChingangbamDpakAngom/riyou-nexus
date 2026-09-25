"""Deterministic leakage guard.

After the distiller model distils a brief (convenience, not trusted), this guard strips any evaluation specific
that survived — gazetteer names (dataset / metric / baseline) and result-shaped numbers — *including
anything the model recalled from training*. **The rules are the contract; the model is not.**

``strip_leakage`` returns the cleaned text and the list of removed surface forms. ``is_clean`` is the
gate: a brief is clean iff the guard finds nothing left to remove.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .gazetteer import Gazetteer

REDACTION = "[REMOVED]"

# Result-shaped numbers: percentages, decimals (scores), and metric@k forms (P@10, R@5).
_NUMBER_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\b\d+(?:\.\d+)?\s*%"),  # 95%, 12.3 %
    re.compile(r"\b\d+\.\d+\b"),  # 0.89, 41.2  (decimal scores)
    re.compile(r"\b[A-Za-z]+\d*@\d+\b"),  # P@10, R@5, nDCG@10
]


_ALNUM_RUN = re.compile(r"[A-Za-z0-9]+")
# Camel-case / digit segmentation within a run: DailyMail -> Daily+Mail, RoBERTa -> Ro+BER+Ta,
# IEMOCAP -> IEMOCAP (all-caps stays whole), T5 -> T+5.
_CAMEL = re.compile(r"[0-9]+|[A-Z]+(?![a-z])|[A-Z][a-z]+|[a-z]+")


def _tolerant(name: str) -> str | None:
    """A separator-tolerant pattern for one name: its word segments joined by up to two non-word chars.

    ``Pointer-Generator`` then also matches ``Pointer Generator`` and ``PointerGenerator``;
    ``XLM-RoBERTa`` matches ``XLMRoBERTa``; ``CNN/DailyMail`` matches ``CNN Daily Mail``. This closes
    the variant class the hardened leak-gate catches (spacing/punctuation/hyphenation-join forms) at
    the *guard* level too, so redaction and audit agree. Word boundaries outside the name keep
    suffixes discriminating (T5 never fires in T5000).
    """
    segments: list[str] = []
    for run in _ALNUM_RUN.findall(name):
        segments.extend(_CAMEL.findall(run))
    if not segments:
        return None
    return r"[\W_]{0,2}".join(re.escape(s) for s in segments)


def _name_pattern(names: set[str]) -> re.Pattern[str] | None:
    """One alternation over all gazetteer names, longest-first so ``ROUGE-L`` wins over ``ROUGE``.

    Boundaries are custom (not ``\\b``) because names contain hyphens/digits: we require the match to
    not be flanked by a word character, so suffixes stay discriminating.
    """
    if not names:
        return None
    # Longest ALNUM content first, so a more specific name outranks its prefix in the alternation.
    ordered = sorted(names, key=lambda n: len("".join(_ALNUM_RUN.findall(n))), reverse=True)
    patterns = [p for p in (_tolerant(n) for n in ordered) if p]
    return re.compile(rf"(?<!\w)(?:{'|'.join(patterns)})(?!\w)", re.IGNORECASE)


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
    # Names first (case-insensitive, separator-tolerant, longest-first): the guard is deliberately
    # liberal — over-redaction is cheap, a surviving leaked name is not. Then result-shaped numbers.
    # Order matters for the audit: a name is attributed as its category before the number pass runs.
    name_re = _name_pattern(gz.all_names)
    if name_re is not None:
        cleaned = name_re.sub(_redact, cleaned)
    for pattern in _NUMBER_PATTERNS:
        cleaned = pattern.sub(_redact, cleaned)

    # Collapse whitespace and any redaction runs left behind. Adjacent redactions (a name next to
    # its score, say) fold into a single marker so the cleaned brief doesn't leak *how much* was cut.
    cleaned = re.sub(rf"(?:\s*{re.escape(REDACTION)}\s*)+", f" {REDACTION} ", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return cleaned, removed


def is_clean(text: str, gz: Gazetteer) -> bool:
    """True iff the guard would remove nothing from ``text`` (no leaked name or result number)."""
    _, removed = strip_leakage(text, gz)
    return not removed


@dataclass(frozen=True)
class RemovedTerm:
    """One redacted surface form, with the category it belongs to and the section it was found in."""

    term: str
    category: str  # 'dataset' | 'metric' | 'baseline' | 'number'
    section: str


def category_of(term: str, gz: Gazetteer) -> str:
    """Classify a redacted surface form as a ``dataset`` / ``metric`` / ``baseline`` name or a ``number``.

    Names are matched against the gazetteer lists (case-insensitively, resolving the alias table to a
    canonical first); anything the lists do not claim is a result-shaped ``number`` (the only other
    thing ``strip_leakage`` removes).
    """
    # Resolve aliases to the canonical before testing membership, so a variant surface form (e.g.
    # "RoBERTa (large)") is still classified by the list its canonical lives on rather than falling
    # through to "number". We test both the raw form and the canonical.
    key = term.strip().lower()
    forms = {key}
    canonical = gz.aliases.get(key)
    if canonical:
        forms.add(canonical.lower())
    for names, label in (
        (gz.datasets, "dataset"),
        (gz.metrics, "metric"),
        (gz.baselines, "baseline"),
    ):
        if forms & {n.lower() for n in names}:
            return label
    return "number"


def strip_diff(sections: Mapping[str, str], gz: Gazetteer) -> list[RemovedTerm]:
    """Run the guard over each named section and return the categorised, section-attributed removals.

    Deduplicated by ``(term, section)`` in first-seen order so a presentation table reads cleanly; the
    flat per-call list (with duplicates) is still available from :func:`strip_leakage`.
    """
    rows: list[RemovedTerm] = []
    seen: set[tuple[str, str]] = set()
    for section, text in sections.items():
        _, removed = strip_leakage(text or "", gz)
        for term in removed:
            key = (term, section)
            if key in seen:
                continue
            seen.add(key)
            rows.append(RemovedTerm(term=term, category=category_of(term, gz), section=section))
    return rows
