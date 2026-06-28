"""Anthology-id parsing (URL-embedded + dotted IDs), header skipping, URL derivation."""

from __future__ import annotations

from pathlib import Path

from exdeval.corpus.download import landing_url, parse_paper_list, pdf_url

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


def test_url_helpers():
    assert pdf_url("2022.aacl-main.44") == "https://aclanthology.org/2022.aacl-main.44.pdf"
    assert landing_url("2022.naacl-main.20") == "https://aclanthology.org/2022.naacl-main.20/"
