"""Offline end-to-end pipeline test: distil → guard → verify/freeze → generate via the CLI commands.

Model clients are monkeypatched, so this exercises the real wiring (paths, manifest join, guard,
freeze gate, generation record) with **no network**.
"""

from __future__ import annotations

import argparse
import dataclasses
import json

import pytest

from exdeval.cli import cmd_distil, cmd_generate, cmd_verify
from exdeval.extract.sections import Sections
from exdeval.paths import brief_path, draft_path, generation_path, removed_path, sections_path

SAPGRAPH_STEM = "38_SAPGraph_Structure-aware_Extractive_Summarization"

# What the (mocked) distiller returns — deliberately leaks a dataset name + a result number.
DRAFT_WITH_LEAKAGE = (
    "We propose a heterogeneous graph for scientific document summarisation. "
    "We evaluate on CNN/DailyMail and report ROUGE-L of 41.2."
)

# What the (mocked) Gemini generator returns.
GEN_RESPONSE = json.dumps(
    {
        "datasets": [{"name": "arXiv", "citation": "should-be-blanked", "details": "sci papers"}],
        "baselines": [{"name": "BART", "citation": "", "details": "seq2seq"}],
        "metrics": [{"name": "ROUGE-L", "citation": "", "details": "overlap"}],
        "significance_tests": [],
    }
)


class _Mock:
    def __init__(self, response, model="mock"):
        self.model = model
        self.response = response

    def complete(self, prompt, *, system=None):
        return self.response


def _write_lexicons(config):
    lex = config.paths.lexicons
    lex.mkdir(parents=True, exist_ok=True)
    (lex / "datasets.txt").write_text("CNN/DailyMail\n", encoding="utf-8")
    (lex / "metrics.txt").write_text("ROUGE-L\n", encoding="utf-8")
    (lex / "baselines.txt").write_text("BART\n", encoding="utf-8")
    (lex / "aliases.csv").write_text("canonical,variant\n", encoding="utf-8")


def _write_sections(config):
    config.paths.sections.mkdir(parents=True, exist_ok=True)
    sections = Sections(
        abstract="A heterogeneous graph approach to scientific summarisation.",
        introduction="Existing methods miss cross-section structure; we model it.",
        experimental="THIS IS GOLD-ONLY — must never reach any model.",
    )
    sections_path(config, SAPGRAPH_STEM).write_text(
        json.dumps(dataclasses.asdict(sections), ensure_ascii=False), encoding="utf-8"
    )


def test_full_setup1_pipeline_offline(tmp_config, monkeypatch):
    _write_lexicons(tmp_config)
    _write_sections(tmp_config)

    # distil (mocked model client) → draft brief + guard strip
    monkeypatch.setattr(
        "exdeval.generate.client.build_distiller", lambda config: _Mock(DRAFT_WITH_LEAKAGE)
    )
    cmd_distil(tmp_config, argparse.Namespace(setup=1))

    draft = draft_path(tmp_config, SAPGRAPH_STEM).read_text(encoding="utf-8")
    removed = json.loads(removed_path(tmp_config, SAPGRAPH_STEM).read_text(encoding="utf-8"))
    # Guard removed the leaked name + number; neither survives in the draft.
    assert "CNN/DailyMail" in removed and "ROUGE-L" in removed and "41.2" in removed
    assert "CNN/DailyMail" not in draft and "41.2" not in draft

    # verify --freeze without --allow-generate → refused (freeze is manually gated)
    with pytest.raises(SystemExit):
        cmd_verify(tmp_config, argparse.Namespace(setup=1, freeze=True, show_briefs=False))
    assert not brief_path(tmp_config, SAPGRAPH_STEM).is_file()

    # verify --freeze --allow-generate → frozen brief committed
    cmd_verify(
        tmp_config,
        argparse.Namespace(setup=1, freeze=True, show_briefs=False, allow_generate=True),
    )
    assert brief_path(tmp_config, SAPGRAPH_STEM).is_file()

    # generate (mock Gemini) → schema-valid record with metadata + blanked citations
    monkeypatch.setattr(
        "exdeval.generate.run.build_generator",
        lambda config: _Mock(GEN_RESPONSE, "gemini-2.5-flash"),
    )
    # without --allow-generate → refused (generation spends real API calls)
    with pytest.raises(SystemExit):
        cmd_generate(tmp_config, argparse.Namespace(setup=1))
    cmd_generate(tmp_config, argparse.Namespace(setup=1, allow_generate=True))

    out = generation_path(tmp_config, SAPGRAPH_STEM)
    assert out.is_file()
    record = json.loads(out.read_text(encoding="utf-8"))
    assert record["anthology_id"] == "2022.aacl-main.44"  # joined from manifest/corpus
    assert record["provenance"]["generator_model"] == "gemini-2.5-flash"
    assert record["provenance"]["input_hash"].startswith("sha256:")
    assert all(d["citation"] == "" for d in record["experimental_design"]["datasets"])
    assert record["experimental_design"]["significance_tests"] == []
