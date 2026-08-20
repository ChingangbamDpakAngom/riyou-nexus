"""Contamination probe: the closed-book input carries only publication metadata (no section text),
and scoring flags a paper whose closed-book answer matches gold (i.e. likely memorised)."""

from __future__ import annotations

import json

from exdeval.contamination import probe
from exdeval.schemas import PaperRecord

CANNED_DESIGN = json.dumps(
    {
        "datasets": [{"name": "XSum", "citation": "", "details": "x"}],
        "baselines": [{"name": "BART", "citation": "", "details": "x"}],
        "metrics": [{"name": "ROUGE-L", "citation": "", "details": "x"}],
        "significance_tests": [],
    }
)


def test_probe_input_is_closed_book():
    paper = PaperRecord(
        paper_id=1,
        title="BRIO: Bringing Order to Abstractive Summarization",
        authors=["A. B", "C. D"],
        year="2022",
        anthology_id="2022.acl-long.207",
        link="https://aclanthology.org/2022.acl-long.207/",
    )
    text = probe.build_probe_input(paper)
    assert "BRIO" in text and "2022" in text
    assert "ACL 2022" in text  # venue derived from the anthology id
    # closed-book: ONLY the five publication-metadata lines — never any section content
    lines = text.splitlines()
    assert len(lines) == 5
    assert [ln.split(":")[0] for ln in lines] == [
        "Title",
        "Authors",
        "Venue",
        "Year",
        "Anthology ID",
    ]

    prompt = probe.build_probe_prompt(paper)
    assert "OUTPUT SCHEMA" in prompt and "{brief}" not in prompt


def test_run_probe_and_score_flags_memorisation(tmp_config, make_client):
    stem = "01_BRIO_Bringing_Order_to_Abstractive_Summarization"
    ann = tmp_config.paths.annotations
    ann.mkdir(parents=True, exist_ok=True)
    # gold that exactly matches the canned closed-book answer -> F1 = 1.0 -> flagged
    (ann / f"{stem}.json").write_text(
        json.dumps(
            {
                "experimental_design": {
                    "datasets": [{"name": "XSum"}],
                    "baselines": [{"name": "BART"}],
                    "metrics": [{"name": "ROUGE-L"}],
                }
            }
        ),
        encoding="utf-8",
    )

    client = make_client(CANNED_DESIGN, model="mock-gemini")
    client.last_response_metadata = {"provider": "mock", "usage": {"total_tokens": 42}}
    record = probe.run_probe(stem, config=tmp_config, client=client)
    assert client.calls == 1
    assert "contamination probe" in record.provenance["mode"]
    assert record.provenance["provider_metadata"]["usage"]["total_tokens"] == 42
    assert (tmp_config.paths.generations / "probe" / f"{stem}.json").is_file()

    report = probe.score_probe(tmp_config, flag_threshold=0.5)
    assert report["n_papers"] == 1
    row = report["per_paper"][0]
    assert row["stem"] == stem
    assert row["closed_book_f1"] == 1.0
    assert row["suspect_memorised"] is True
