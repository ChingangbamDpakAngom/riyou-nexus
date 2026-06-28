"""End-to-end generation with a mocked client: validation, citation-blanking, cache no-op.

Keyed by canonical stem (filename authority); the manifest joins the stem to corpus metadata.
"""

from __future__ import annotations

import json

from exdeval.config import Config
from exdeval.generate.run import run_setup, run_setup1
from exdeval.paths import brief_path, generation_path

# Must match the stem in the conftest tmp_config manifest for paper 38.
SAPGRAPH_STEM = "38_SAPGraph_Structure-aware_Extractive_Summarization"

MODEL_RESPONSE = json.dumps(
    {
        "datasets": [
            {"name": "CNN/DailyMail", "citation": "Hermann (2015)", "details": "benchmark"}
        ],
        "baselines": [{"name": "BART", "citation": "", "details": "strong seq2seq"}],
        "metrics": [{"name": "ROUGE-L", "citation": "", "details": "summarisation overlap"}],
        "significance_tests": [],
    }
)


def _write_frozen_brief(config: Config, stem: str) -> None:
    brief_path(config, stem).write_text(
        "A graph-based summariser that models cross-sentence structure.", encoding="utf-8"
    )


def test_run_setup1_attaches_metadata_and_blanks_citations(tmp_config, make_client):
    _write_frozen_brief(tmp_config, SAPGRAPH_STEM)
    client = make_client(MODEL_RESPONSE, model="gemini-2.5-flash")

    record = run_setup1(SAPGRAPH_STEM, config=tmp_config, client=client)

    # anthology_id is still present inside the record (joined from the manifest/corpus).
    assert record.anthology_id == "2022.aacl-main.44"
    assert record.title == "SAPGraph: Structure-aware Extractive Summarization"
    assert record.provenance["setup"] == 1
    assert record.provenance["generator_model"] == "gemini-2.5-flash"
    assert record.provenance["input_hash"].startswith("sha256:")
    # Predictions never carry a citation, even if the model emitted one.
    assert all(d.citation == "" for d in record.experimental_design.datasets)
    assert record.experimental_design.metrics[0].name == "ROUGE-L"
    assert record.experimental_design.significance_tests == []

    # The record was persisted under the canonical stem name.
    assert generation_path(tmp_config, SAPGRAPH_STEM).is_file()


def test_run_setup2_uses_setup2_input_and_output(tmp_config, make_client):
    # A frozen Setup 2 (methodology) brief lives under data/inputs/setup2/.
    brief = brief_path(tmp_config, SAPGRAPH_STEM, setup=2)
    brief.parent.mkdir(parents=True, exist_ok=True)
    brief.write_text(
        "A heterogeneous graph method over section/sentence/entity nodes.", encoding="utf-8"
    )
    client = make_client(MODEL_RESPONSE, model="gemini-2.5-flash")

    record = run_setup(2, SAPGRAPH_STEM, config=tmp_config, client=client)

    assert record.provenance["setup"] == 2
    assert record.provenance["prompt_version"] == "setup2.v1"
    assert record.anthology_id == "2022.aacl-main.44"  # still joined from manifest
    assert all(d.citation == "" for d in record.experimental_design.datasets)
    # Written under the setup2 generations dir, not setup1.
    assert generation_path(tmp_config, SAPGRAPH_STEM, setup=2).is_file()
    assert not generation_path(tmp_config, SAPGRAPH_STEM, setup=1).exists()


def test_rerun_is_cache_noop(tmp_config, make_client):
    _write_frozen_brief(tmp_config, SAPGRAPH_STEM)
    client = make_client(MODEL_RESPONSE, model="gemini-2.5-flash")

    run_setup1(SAPGRAPH_STEM, config=tmp_config, client=client)
    assert client.calls == 1

    # Second run with unchanged input/prompt/model must not call the model again.
    run_setup1(SAPGRAPH_STEM, config=tmp_config, client=client)
    assert client.calls == 1
