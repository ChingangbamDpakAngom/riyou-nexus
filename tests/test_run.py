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
    assert record.provenance["prompt_version"] == "setup2.v2"
    # Setup 2 is guard-only: provenance must honestly record no distiller and the full-method input.
    assert record.provenance["distiller_model"] == "none (guard-only)"
    assert record.provenance["input_mode"] == "full methodology, guarded"
    assert record.anthology_id == "2022.aacl-main.44"  # still joined from manifest
    assert all(d.citation == "" for d in record.experimental_design.datasets)
    # Written under the setup2 generations dir, not setup1.
    assert generation_path(tmp_config, SAPGRAPH_STEM, setup=2).is_file()
    assert not generation_path(tmp_config, SAPGRAPH_STEM, setup=1).exists()


def test_setup2_prepare_is_guard_only_and_verbatim():
    """Setup 2 uses the full methodology verbatim (no model call); Setup 1 still needs a distiller."""
    import pytest

    from exdeval.scrub.distil import distil_for_setup

    sections = {"abstract": "an idea", "introduction": "intro", "methodology": "M" * 400}
    # Setup 2: no client needed, returns the methodology verbatim (no summarisation).
    assert distil_for_setup(2, sections) == "M" * 400
    # Setup 1: summarising still requires a model client.
    with pytest.raises(ValueError):
        distil_for_setup(1, sections)


def test_hyphenation_splits_are_rejoined_before_the_guard():
    """PDF line-break hyphenation ("IEMO-\\nCAP") must reassemble so the guard can strip the name."""
    from exdeval.scrub.distil import distil_for_setup

    body = "We evaluate on IEMO-\nCAP and other corpora. " + "x" * 400
    out = distil_for_setup(2, {"methodology": body})
    assert "IEMOCAP" in out and "IEMO-\nCAP" not in out
    # A real hyphenated compound keeps flowing as one word (accepted cosmetic trade-off).
    out2 = distil_for_setup(2, {"methodology": "state-of-\nthe-art results " + "y" * 400})
    assert "\n" not in out2.split(" results")[0]


def test_rerun_is_cache_noop(tmp_config, make_client):
    _write_frozen_brief(tmp_config, SAPGRAPH_STEM)
    client = make_client(MODEL_RESPONSE, model="gemini-2.5-flash")

    run_setup1(SAPGRAPH_STEM, config=tmp_config, client=client)
    assert client.calls == 1

    # Second run with unchanged input/prompt/model must not call the model again.
    run_setup1(SAPGRAPH_STEM, config=tmp_config, client=client)
    assert client.calls == 1


def test_legacy_cache_key_still_hits(tmp_config, make_client):
    """Records hashed under the old (pre-prompt-text) key scheme must not be re-billed."""
    from exdeval.generate.client import content_hash
    from exdeval.generate.run import prompt_version_for
    from exdeval.scrub.build_input import build_setup_input

    _write_frozen_brief(tmp_config, SAPGRAPH_STEM)
    client = make_client(MODEL_RESPONSE, model="gemini-2.5-flash")
    record = run_setup1(SAPGRAPH_STEM, config=tmp_config, client=client)
    assert client.calls == 1

    # Rewrite the stored record's hash to the LEGACY scheme (input, version, model — no prompt text).
    legacy = content_hash(
        build_setup_input(tmp_config, SAPGRAPH_STEM, setup=1),
        prompt_version_for(tmp_config, 1),
        "gemini-2.5-flash",
    )
    out = generation_path(tmp_config, SAPGRAPH_STEM)
    data = json.loads(out.read_text(encoding="utf-8"))
    data["provenance"]["input_hash"] = legacy
    out.write_text(json.dumps(data), encoding="utf-8")

    # Re-run: the legacy-keyed record must be accepted as a cache hit (no new model call).
    record2 = run_setup1(SAPGRAPH_STEM, config=tmp_config, client=client)
    assert client.calls == 1
    assert record2.provenance["input_hash"] == legacy
    assert record2.experimental_design == record.experimental_design
