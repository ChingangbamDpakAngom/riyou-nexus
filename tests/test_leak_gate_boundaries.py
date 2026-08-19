"""The leak gate's normalised match must respect word boundaries.

Rule 2 of the gate compares punctuation-stripped text so a gold ``CNNDailyMail`` still catches a
brief's ``CNN/Daily Mail``. Stripping separators also fuses adjacent words, and a plain substring
test then matches across the join — "a new quote recommendation model" normalises to
``...anewquoterecommendation...``, which contains ``quoter``, so gold ``QuoteR`` was reported as
leaked from a brief that never named it.

That false positive is not curable by editing lexicons (the phrase is ordinary English) and it
blocks ``freeze``, so any corpus containing such a pair could never be frozen. These tests pin both
halves: the variant catch must survive, the cross-word match must not.
"""

from __future__ import annotations

import pytest

from exdeval.cli import _leaked_gold_names


@pytest.mark.parametrize(
    ("brief", "gold"),
    [
        # The bug, from a real run: the brief describes "quote recommendation", never "QuoteR".
        ("This model performs a new quote recommendation task for writing.", "QuoteR"),
        # Ends mid-word on the right.
        ("The mixed strategy aware model helps.", "MixedStrategyAw"),
        # Starts mid-word on the left.
        ("Results on the subtopwords split.", "TopWORDS"),
    ],
)
def test_a_cross_word_join_is_not_a_leak(brief: str, gold: str) -> None:
    assert _leaked_gold_names(brief, {gold}) == []


@pytest.mark.parametrize(
    ("brief", "gold"),
    [
        # The reason the normalised rule exists: spacing and punctuation must not smuggle a name.
        ("We train on CNN/Daily Mail.", "CNNDailyMail"),
        ("Evaluated with cnn dailymail splits.", "CNNDailyMail"),
        ("Scores on CNN-Daily-Mail are reported.", "CNNDailyMail"),
        # A spacing variant IS a leak: "top words" spans whole words start to end, so it is the
        # same token sequence as the gold name, not an accidental cross-word join.
        ("We segment using the top words in each document.", "TopWORDS"),
        # Plain surface matches, unaffected by the change.
        ("We evaluate on QuoteR.", "QuoteR"),
        ("Reported as ROUGE-L.", "ROUGE-L"),
        # Short names still count — rule 1 has no length floor.
        ("The T5 baseline.", "T5"),
    ],
)
def test_a_real_leak_is_still_caught(brief: str, gold: str) -> None:
    assert _leaked_gold_names(brief, {gold}) == [gold]


def test_a_name_at_the_very_start_or_end_still_matches() -> None:
    """Boundary checks must not read past the ends of the text."""
    assert _leaked_gold_names("CNN/Daily Mail", {"CNNDailyMail"}) == ["CNNDailyMail"]


def test_the_gate_still_expands_aliases() -> None:
    """Rule 3 is untouched: a known variant is caught even when gold spells it differently."""
    leaked = _leaked_gold_names(
        "trained on CNNDM", {"CNN/DailyMail"}, aliases={"cnndm": "CNN/DailyMail"}
    )
    assert leaked == ["CNN/DailyMail"]
