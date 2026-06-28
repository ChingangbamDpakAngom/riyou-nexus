"""The verify gate's gold-leak detector (word-boundary, case-insensitive, suffix-aware)."""

from __future__ import annotations

from exdeval.cli import _leaked_gold_names

GOLD = {"CNN/DailyMail", "BART", "ROUGE-L", "SPLADE"}


def test_detects_leaked_gold_names():
    brief = "We adapt SPLADE for retrieval and compare against bart on CNN/DailyMail."
    leaks = _leaked_gold_names(brief, GOLD)
    assert leaks == ["BART", "CNN/DailyMail", "SPLADE"]  # case-insensitive, sorted


def test_clean_brief_has_no_leaks():
    brief = (
        "We propose a graph-based method that models cross-sentence structure for summarisation."
    )
    assert _leaked_gold_names(brief, GOLD) == []


def test_word_boundary_avoids_false_positives():
    # 'BART' must not match inside 'BARThes'; 'ROUGE-L' suffix must be respected vs 'ROUGE'.
    brief = "The BARThes corpus and the ROUGE family are discussed."
    assert _leaked_gold_names(brief, GOLD) == []
