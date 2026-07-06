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


# --------------------------------------------------------------- hardened audit (H1)
def test_short_gold_names_are_checked():
    # T5 / F1 are real discriminating answers; the boundary keeps them precise (no T5000 hit).
    gold = {"T5", "F1"}
    assert _leaked_gold_names("We fine-tune T5 and report F1.", gold) == ["F1", "T5"]
    assert _leaked_gold_names("The T5000 machine got 3 F1x chips.", gold) == []


def test_spacing_and_punctuation_variants_are_caught():
    # Gold 'CNN/DailyMail' must catch 'CNN/Daily Mail' and 'CNN Daily Mail' (normalised substring).
    gold = {"CNN/DailyMail"}
    assert _leaked_gold_names("Evaluated on CNN/Daily Mail as usual.", gold) == ["CNN/DailyMail"]
    assert _leaked_gold_names("Evaluated on the CNN Daily Mail corpus.", gold) == ["CNN/DailyMail"]
    assert _leaked_gold_names("A convolutional neural network daily.", gold) == []


def test_alias_variants_of_gold_names_are_caught():
    # Gold spells it one way; the brief uses a known alias — the audit must still flag it.
    gold = {"CNN/DailyMail"}
    aliases = {"cnndm": "CNN/DailyMail"}
    assert _leaked_gold_names("Results on CNNDM improve.", gold, aliases=aliases) == [
        "CNN/DailyMail"
    ]
    # And the reverse: gold is the variant, brief uses the canonical.
    assert _leaked_gold_names("Results on CNN/DailyMail.", {"CNNDM"}, aliases=aliases) == ["CNNDM"]


# --------------------------------------------------------------- degenerate briefs (H2)
def test_degenerate_briefs_are_flagged():
    from exdeval.cli import MIN_BRIEF_CHARS, _is_degenerate_brief

    assert _is_degenerate_brief("")
    assert _is_degenerate_brief("   \n  ")
    assert _is_degenerate_brief("x" * (MIN_BRIEF_CHARS - 1))
    assert not _is_degenerate_brief("x" * MIN_BRIEF_CHARS)
