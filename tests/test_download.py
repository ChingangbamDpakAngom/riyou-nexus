"""Anthology-id parsing (URL-embedded + dotted IDs), header skipping, URL derivation, CSV + PDF URLs."""

from __future__ import annotations

from pathlib import Path

from exdeval.corpus.download import (
    _clean_pdf_url,
    landing_url,
    parse_paper_list,
    pdf_url,
)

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
