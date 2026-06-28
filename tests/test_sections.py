"""Heading-driven section segmentation: numbered + named headings, References stop, title drop."""

from __future__ import annotations

from exdeval.extract.sections import segment_text

PAPER = """A Cool Paper Title Spanning The Page
Jane Doe, John Smith
Abstract
We propose a method for the task.
It works well.
1 Introduction
The problem is hard and important.
2 Related Work
Prior approaches did other things.
3 Approach
Our model uses a graph encoder.
4 Experiments
We evaluate on three datasets.
References
Doe, J. (2020). Some cited paper. ACL.
Smith, J. (2019). Another reference. EMNLP.
"""


def test_segments_all_sections():
    s = segment_text(PAPER)
    assert s.abstract.startswith("We propose a method")
    assert "It works well." in s.abstract
    assert s.introduction.startswith("The problem is hard")
    assert s.related_work.startswith("Prior approaches")
    assert s.methodology.startswith("Our model uses")
    assert s.experimental.startswith("We evaluate on three datasets")


def test_title_and_authors_dropped():
    s = segment_text(PAPER)
    # Text before the first recognised heading is not assigned to any section.
    for body in (s.abstract, s.introduction, s.methodology, s.related_work, s.experimental):
        assert "Cool Paper Title" not in body
        assert "Jane Doe" not in body


def test_experimental_is_found_but_excluded_from_model_facing():
    s = segment_text(PAPER)
    # The experimental region is located (used to bound the other sections in-memory)...
    assert s.experimental.startswith("We evaluate on three datasets")
    # ...but model_facing() — the ONLY thing `exdeval extract` persists — must never expose it.
    facing = s.model_facing()
    assert set(facing) == {"abstract", "introduction", "methodology", "related_work"}
    assert "experimental" not in facing
    assert all("We evaluate on three datasets" not in v for v in facing.values())


def test_references_do_not_leak_into_a_section():
    s = segment_text(PAPER)
    # The References block must stop accumulation — none of its lines land in experimental.
    for body in (s.abstract, s.introduction, s.methodology, s.related_work, s.experimental):
        assert "cited paper" not in body
        assert "Another reference" not in body


def test_noise_dropped_and_unclassified_body_section_becomes_methodology():
    text = (
        "1 Introduction\n"
        "We study a hard and important problem.\n"
        "Proceedings of the 60th Annual Meeting of the ACL\n"  # running footer -> dropped
        "2890\n"  # page number -> dropped
        "BART 44.88 21.68 41.92 54.80\n"  # results-table row -> dropped
        "2 Preliminaries\n"  # numbered heading we cannot classify, between intro and experiments
        "Method internals describing our model.\n"
        "4 Experiments\n"
        "We evaluate on benchmarks.\n"
    )
    s = segment_text(text)
    assert "We study a hard and important problem." in s.introduction
    assert "Proceedings of the" not in s.introduction
    assert "44.88" not in s.introduction and "2890" not in s.introduction
    # The unclassified "2 ..." section terminated the intro AND was captured as methodology.
    assert "Method internals" not in s.introduction
    assert "Method internals describing our model." in s.methodology
    assert "We evaluate on benchmarks." in s.experimental


def test_unclassified_section_before_intro_is_still_dropped():
    text = "Affiliations and emails\n2 Some Box\nboilerplate\n1 Introduction\nReal intro text.\n"
    s = segment_text(text)
    assert "boilerplate" not in s.methodology
    assert "Real intro text." in s.introduction


def test_subsections_stay_in_their_parent_section():
    text = (
        "1 Introduction\nIntro text.\n"
        "2 Related Work\n"
        "2.1 Prior A\nRelated work about prior approach A.\n"
        "2.2 Prior B\nMore related work about prior approach B.\n"
        "3 Method\nOur method overview.\n"
        "3.1 Module\nMethod module details.\n"
    )
    s = segment_text(text)
    # Related-work subsections (2.x) stay in related_work, not routed to methodology.
    assert "prior approach A" in s.related_work
    assert "prior approach B" in s.related_work
    assert "prior approach" not in s.methodology
    # Method subsections (3.x) stay in methodology.
    assert "Method module details." in s.methodology


def test_body_lines_are_not_mistaken_for_headings():
    text = "1 Introduction\nWe propose a model that works.\nThis sentence is short.\n"
    s = segment_text(text)
    # Short, clean body lines must remain in the section, not be swallowed as headings.
    assert "We propose a model that works." in s.introduction
    assert "This sentence is short." in s.introduction
