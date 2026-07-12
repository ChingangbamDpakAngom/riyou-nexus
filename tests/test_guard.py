"""The guard must remove every gold-category name and every result number from a brief."""

from __future__ import annotations

from pathlib import Path

from exdeval.scrub.gazetteer import Gazetteer
from exdeval.scrub.guard import is_clean, strip_leakage

LEAKY_BRIEF = (
    "We propose a graph-based summariser. We evaluate on CNN/DailyMail and XSum, comparing against "
    "BART and a Pointer-Generator baseline. Our model improves ROUGE-L by 2.3 points and reaches "
    "41.2 ROUGE-1, with an F1 of 0.89 and BLEU of 30%. Retrieval scores P@10 of 0.7."
)


def test_strips_all_gold_terms_and_numbers(gazetteer: Gazetteer):
    clean, removed = strip_leakage(LEAKY_BRIEF, gazetteer)

    # Every gazetteer name is gone (suffix-preserving: ROUGE-L removed, not just ROUGE).
    for name in [
        "CNN/DailyMail",
        "XSum",
        "BART",
        "Pointer-Generator",
        "ROUGE-L",
        "ROUGE-1",
        "F1",
        "BLEU",
    ]:
        assert name not in clean, f"leaked name survived: {name}"
        assert name in removed, f"removed list missing: {name}"

    # Result-shaped numbers are gone: decimals, percentages, and @k forms.
    for number in ["2.3", "41.2", "0.89", "30%", "P@10", "0.7"]:
        assert number not in clean, f"leaked number survived: {number}"

    assert not is_clean(LEAKY_BRIEF, gazetteer)


def test_strips_specifics_from_full_method_keeps_generic(gazetteer: Gazetteer):
    """Over a full-methodology passage, names + result numbers go; generic method language stays.

    This is the Setup 2 guarantee: the detailed method survives the guard, only the answer-specifics
    are redacted.
    """
    method = (
        "The model uses a transformer encoder with multi-head self-attention and a feed-forward "
        "network, trained with a contrastive loss over candidate pairs. We evaluate on CNN/DailyMail "
        "using BERT as a baseline, reporting ROUGE-L of 41.2 and BLEU of 30%."
    )
    clean, removed = strip_leakage(method, gazetteer)

    for specific in ["CNN/DailyMail", "BERT", "ROUGE-L", "BLEU", "41.2", "30%"]:
        assert specific not in clean, f"specific survived: {specific}"
        assert specific in removed, f"removed list missing: {specific}"

    for kept in [
        "transformer encoder",
        "multi-head self-attention",
        "feed-forward",
        "contrastive loss",
    ]:
        assert kept in clean, f"generic method language was lost: {kept}"


def test_clean_text_passes(gazetteer: Gazetteer):
    benign = (
        "We propose a graph-based method that models cross-sentence structure for summarisation."
    )
    clean, removed = strip_leakage(benign, gazetteer)
    assert removed == []
    assert is_clean(benign, gazetteer)
    assert clean == benign


def test_repo_lexicons_load_and_strip():
    """The committed lexicons load and catch a canonical metric name."""
    repo_lexicons = Path(__file__).resolve().parents[1] / "data" / "lexicons"
    gz = Gazetteer.load(repo_lexicons)
    assert gz.metrics  # non-empty
    _, removed = strip_leakage("We report ROUGE-L and BERTScore.", gz)
    assert "ROUGE-L" in removed


def test_separator_variants_are_stripped(gazetteer: Gazetteer):
    """The guard matches names across separator variants (space/hyphen/joined) — the same class the
    hardened leak-gate audits, so redaction and audit agree."""
    text = (
        "We compare a Pointer Generator and a PointerGenerator against XLMRoBERTa "
        "on the CNN Daily Mail corpus."
    )
    gz = Gazetteer(
        datasets={"CNN/DailyMail"},
        metrics=set(),
        baselines={"Pointer-Generator", "XLM-RoBERTa"},
    )
    clean, removed = strip_leakage(text, gz)
    assert "Pointer Generator" not in clean
    assert "PointerGenerator" not in clean
    assert "XLMRoBERTa" not in clean
    assert "CNN Daily Mail" not in clean
    assert len(removed) == 4


def test_tolerant_matching_keeps_word_boundaries(gazetteer: Gazetteer):
    """Tolerance never bleeds into unrelated words: T5000 and 'the caretaker' survive."""
    gz = Gazetteer(datasets={"e-CARE"}, metrics=set(), baselines={"T5"})
    clean, removed = strip_leakage("The T5000 machine and the caretaker discussed eCARE.", gz)
    assert "T5000" in clean and "caretaker" in clean
    assert removed == ["eCARE"]
