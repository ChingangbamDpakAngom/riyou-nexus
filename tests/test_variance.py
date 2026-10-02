"""Sampled (T > 0) generation never touches the temperature-0 record, and `variance` scores k samples."""

from __future__ import annotations

import argparse
import itertools
import json

import exdeval.generate.run as run_mod
from exdeval.cli import cmd_variance
from exdeval.generate.run import run_setup
from exdeval.paths import annotation_path, brief_path, generation_path, reports_dir

STEM = "38_SAPGraph_Structure-aware_Extractive_Summarization"


def _design(*datasets: str) -> str:
    return json.dumps(
        {
            "datasets": [{"name": d, "citation": "", "details": ""} for d in datasets],
            "baselines": [{"name": "BART", "citation": "", "details": ""}],
            "metrics": [{"name": "ROUGE-L", "citation": "", "details": ""}],
            "significance_tests": [],
        }
    )


class _CyclingClient:
    """Returns a different canned design on each call, like a sampling generator."""

    def __init__(self, responses):
        self.model = "gemini-2.5-flash"
        self._responses = itertools.cycle(responses)
        self.calls = 0

    def complete(self, prompt, *, system=None):
        self.calls += 1
        return next(self._responses)


def _setup_paper(config):
    brief_path(config, STEM).write_text("A graph summariser.", encoding="utf-8")
    gold = annotation_path(config, STEM)
    gold.parent.mkdir(parents=True, exist_ok=True)
    gold.write_text(json.dumps({"experimental_design": json.loads(_design("XSum"))}), "utf-8")


def test_sampled_run_never_replays_temperature0_cache(tmp_config):
    _setup_paper(tmp_config)
    client = _CyclingClient([_design("XSum"), _design("SQuAD")])
    t0 = run_setup(1, STEM, config=tmp_config, client=client)

    sampled = tmp_config.model_copy(deep=True)
    sampled.generation.temperature = 0.7
    sampled.generation.sample = 1
    sampled.paths.generations = tmp_config.paths.generations.with_name("gen-s1")
    s1 = run_setup(1, STEM, config=sampled, client=client)

    assert client.calls == 2  # the sampled run went to the model, not the T=0 cache
    assert s1.provenance["input_hash"] != t0.provenance["input_hash"]
    assert s1.provenance["temperature"] == 0.7 and s1.provenance["sample"] == 1
    # Re-running the same sample is a free cache hit; the T=0 file is untouched.
    run_setup(1, STEM, config=sampled, client=client)
    assert client.calls == 2
    t0_file = json.loads(generation_path(tmp_config, STEM).read_text(encoding="utf-8"))
    assert t0_file["experimental_design"]["datasets"][0]["name"] == "XSum"


def test_variance_reports_spread_over_samples(tmp_config, monkeypatch):
    _setup_paper(tmp_config)
    client = _CyclingClient([_design("XSum"), _design("SQuAD")])  # dataset F1 alternates 1, 0
    monkeypatch.setattr(run_mod, "build_generator", lambda config: client)

    args = argparse.Namespace(setup=[1], k=4, temperature=0.7, allow_generate=True)
    cmd_variance(tmp_config, args)

    report = json.loads(
        (reports_dir(tmp_config) / "setup1_variance_t0.7_k4.json").read_text(encoding="utf-8")
    )
    assert client.calls == 4
    assert [s["micro_f1"]["datasets"] for s in report["samples"]] == [1.0, 0.0, 1.0, 0.0]
    assert report["micro_f1"]["datasets"] == {"mean": 0.5, "std": 0.5774, "min": 0.0, "max": 1.0}
    assert report["micro_f1"]["baselines"]["std"] == 0.0
    assert not generation_path(tmp_config, STEM).exists()  # scored folder never written
