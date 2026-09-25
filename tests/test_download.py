"""Anthology-id parsing (URL-embedded + dotted IDs), header skipping, URL derivation, CSV + PDF URLs."""

from __future__ import annotations

from pathlib import Path

import pytest

from exdeval.corpus.download import (
    _clean_pdf_url,
    _verified_stem,
    landing_url,
    parse_paper_list,
    pdf_url,
)
from exdeval.schemas import PaperRecord

FIXTURE = Path(__file__).parent / "fixtures" / "sample_papers.md"


def test_parses_rows_and_skips_repeated_headers():
    papers = parse_paper_list(FIXTURE)
    # Three data rows across two sections; the repeated Part-2 header row is skipped.
    assert len(papers) == 3
    ids = [p.anthology_id for p in papers]
    assert ids == ["2022.aacl-main.44", "2022.acl-long.207", "2022.naacl-main.20"]


def test_dotted_ids_extracted_from_urls_and_link_derived():
    papers = parse_paper_list(FIXTURE)
    by_id = {p.anthology_id: p for p in papers}

    brio = by_id["2022.acl-long.207"]
    assert brio.paper_id == 1
    assert brio.year == "2022"
    # No explicit link column -> derived canonical landing page (matches gold annotation links).
    assert brio.link == "https://aclanthology.org/2022.acl-long.207/"
    assert brio.authors == ["Yixin Liu", "Pengfei Liu", "Graham Neubig"]


def test_direct_pdf_column_populates_pdf_url():
    # The fixture's "Direct PDF" column is a markdown link -> extracted verbatim into pdf_url.
    papers = {p.anthology_id: p for p in parse_paper_list(FIXTURE)}
    assert papers["2022.acl-long.207"].pdf_url == "https://aclanthology.org/2022.acl-long.207.pdf"


def test_url_helpers():
    assert pdf_url("2022.aacl-main.44") == "https://aclanthology.org/2022.aacl-main.44.pdf"
    assert landing_url("2022.naacl-main.20") == "https://aclanthology.org/2022.naacl-main.20/"


def test_clean_pdf_url_markdown_link_and_bare():
    assert _clean_pdf_url("[📄 PDF](https://x.org/a.pdf)") == "https://x.org/a.pdf"
    assert _clean_pdf_url("https://x.org/b.pdf") == "https://x.org/b.pdf"
    assert _clean_pdf_url("") == ""
    assert _clean_pdf_url("no url here") == ""


def _write_csv(path: Path, rows: list[list[str]]) -> Path:
    import csv

    with path.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return path


def test_csv_list_parses_like_markdown(tmp_path: Path):
    csv_path = _write_csv(
        tmp_path / "papers.csv",
        [
            ["#", "Title", "Authors", "Anthology Page", "Direct PDF"],
            [
                "38",
                "SAPGraph",
                "Siya Qi et al.",
                "https://aclanthology.org/2022.aacl-main.44/",
                "https://aclanthology.org/2022.aacl-main.44.pdf",
            ],
            [
                "1",
                "BRIO",
                "Yixin Liu, Pengfei Liu",
                "https://aclanthology.org/2022.acl-long.207/",
                "https://aclanthology.org/2022.acl-long.207.pdf",
            ],
        ],
    )
    papers = parse_paper_list(csv_path)
    assert [p.paper_id for p in papers] == [38, 1]
    assert [p.anthology_id for p in papers] == ["2022.aacl-main.44", "2022.acl-long.207"]
    assert papers[0].pdf_url == "https://aclanthology.org/2022.aacl-main.44.pdf"
    # link derived from the anthology id when no explicit landing-page column is present
    assert papers[1].link == "https://aclanthology.org/2022.acl-long.207/"


def test_pdf_url_only_row_is_fetchable_without_anthology_id(tmp_path: Path):
    # A generic (non-ACL) source: only a title + a direct PDF URL. Must still parse.
    csv_path = _write_csv(
        tmp_path / "generic.csv",
        [
            ["Title", "Direct PDF"],
            ["Some Non-ACL Paper", "https://example.org/paper.pdf"],
        ],
    )
    papers = parse_paper_list(csv_path)
    assert len(papers) == 1
    assert papers[0].anthology_id == ""
    assert papers[0].pdf_url == "https://example.org/paper.pdf"
    assert papers[0].link == "https://example.org/paper.pdf"  # falls back to the PDF URL


def test_trailing_non_corpus_tables_are_ignored(tmp_path: Path):
    """A paper list may carry other tables after the corpus; they are not corpus rows.

    The real corpus list keeps a summary count and a log of papers swapped in and out.
    Both are markdown tables, and parsing their rows against the corpus header produced
    spurious "skipping row" warnings. The swap log is the dangerous one: it owns an
    "Anthology ID" column, so a parser that trusted every table could admit its rows as
    papers — with the *replaced* title attached to the replacement's id.
    """
    md = tmp_path / "papers.md"
    md.write_text(
        "# Corpus\n"
        "\n"
        "| # | Title | Authors | Anthology Page | Direct PDF |\n"
        "|---|---|---|---|---|\n"
        "| 1 | Real Paper One | A. Author | https://aclanthology.org/2022.acl-long.1/ |"
        " https://aclanthology.org/2022.acl-long.1.pdf |\n"
        "\n"
        "## Summary\n"
        "\n"
        "| Attribute | Count |\n"
        "|---|---|\n"
        "| Papers | 1 |\n"
        "\n"
        "## Replacements\n"
        "\n"
        "| Serial | Removed | Swapped in | Anthology ID | Task |\n"
        "|---|---|---|---|---|\n"
        "| #1 | Old Discarded Title | Real Paper One | 2022.acl-long.1 | Summarisation |\n",
        encoding="utf-8",
    )

    papers = parse_paper_list(md)

    assert len(papers) == 1, "only the corpus table should yield papers"
    assert papers[0].title == "Real Paper One"
    assert "Old Discarded Title" not in {p.title for p in papers}


def test_corpus_table_split_across_several_blocks_is_fully_parsed(tmp_path: Path):
    """The corpus table is broken up by section headings and repeats its header each time.

    Truncating at the first blank line would silently drop most of the corpus, so every
    block carrying a corpus header must be parsed.
    """
    header = "| # | Title | Authors | Anthology Page |\n" "|---|---|---|---|\n"
    rows = [
        f"| {i} | Paper {i} | Author {i} | https://aclanthology.org/2022.acl-long.{i}/ |\n"
        for i in (1, 2, 3)
    ]
    md = tmp_path / "split.md"
    md.write_text(
        "# Corpus\n\n## ACL\n\n" + header + rows[0] + "\n## AACL\n\n" + header + rows[1] + rows[2],
        encoding="utf-8",
    )

    papers = parse_paper_list(md)

    assert [p.paper_id for p in papers] == [1, 2, 3]


def _record(paper_id: int, title: str, anthology_id: str) -> PaperRecord:
    return PaperRecord(
        paper_id=paper_id,
        title=title,
        year="2022",
        anthology_id=anthology_id,
        link=f"https://aclanthology.org/{anthology_id}/",
    )


def test_stem_refused_when_manifest_describes_a_different_paper(tmp_config):
    """Downloading a list whose serials collide with another list's manifest must fail loudly.

    ``paper_id`` is a positional serial within one list, so a ten-paper list and a
    fifty-paper manifest both own a #1. Resolving the stem by serial alone wrote each PDF
    under an unrelated paper's name and logged ``ok`` for every one of them — real bytes
    filed under the wrong identity, which no later stage can detect. The anthology id is
    the cross-check that turns it into a refusal.
    """
    intruder = _record(1, "AlephBERT: Language Model Pre-training", "2022.acl-long.4")

    with pytest.raises(ValueError, match="manifest mismatch"):
        _verified_stem(intruder, config=tmp_config)


def test_stem_resolves_when_list_and_manifest_agree(tmp_config):
    """The check is a guard, not an obstacle: a manifest built from this list resolves normally."""
    same = _record(1, "BRIO: Bringing Order to Abstractive Summarization", "2022.acl-long.207")

    assert (
        _verified_stem(same, config=tmp_config)
        == "01_BRIO_Bringing_Order_to_Abstractive_Summarization"
    )
