"""Tests for the one-command end-to-end runner (exdeval.pipeline).

Stage dispatch is monkeypatched so these stay offline and fast — they check the *orchestration*
(stage order, slicing, the fail-fast key check), not the stages themselves (covered by test_pipeline).
"""

from __future__ import annotations

import argparse
import json

import pytest

from exdeval import pipeline
from exdeval.cli import cmd_compare, cmd_run
from exdeval.paths import metrics_report_path, reports_dir


# --------------------------------------------------------------------------- stage slicing
def test_stage_slice_is_inclusive_and_ordered():
    assert pipeline.stage_slice("distil", "generate") == ["distil", "freeze", "generate"]
    assert pipeline.stage_slice("download", "eval") == list(pipeline.STAGES)
    assert pipeline.stage_slice("eval", "eval") == ["eval"]


def test_stage_slice_rejects_reversed_range():
    with pytest.raises(ValueError):
        pipeline.stage_slice("eval", "download")


def test_stage_slice_rejects_unknown_stage():
    with pytest.raises(ValueError):
        pipeline.stage_slice("nope", "eval")


# --------------------------------------------------------------------------- orchestration
def test_run_pipeline_runs_every_stage_in_order(monkeypatch, tmp_config):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")  # satisfy the model-stage pre-flight
    seen: list[tuple[str, int]] = []
    monkeypatch.setattr(
        pipeline, "_run_stage", lambda stage, config, setup: seen.append((stage, setup))
    )

    ran = pipeline.run_pipeline(tmp_config, setup=1, allow_generate=True)

    assert [s for s, _ in seen] == list(pipeline.STAGES)
    assert ran == list(pipeline.STAGES)
    assert {n for _, n in seen} == {1}


def test_run_pipeline_passes_setup_through(monkeypatch, tmp_config):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    seen: list[tuple[str, int]] = []
    monkeypatch.setattr(
        pipeline, "_run_stage", lambda stage, config, setup: seen.append((stage, setup))
    )

    pipeline.run_pipeline(tmp_config, setup=2, start="generate", stop="eval", allow_generate=True)

    assert seen == [("generate", 2), ("eval", 2)]


def test_gated_stages_refused_without_allow_generate(monkeypatch, tmp_config):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")  # key present, but the gate still applies
    monkeypatch.setattr(
        pipeline, "_run_stage", lambda *a, **k: pytest.fail("gated stage must not run")
    )
    with pytest.raises(SystemExit):
        pipeline.run_pipeline(tmp_config, setup=2, start="freeze", stop="generate")


# --------------------------------------------------------------------------- key pre-flight
def test_model_stage_without_key_aborts_before_running(monkeypatch, tmp_config):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        pipeline, "_run_stage", lambda *a, **k: pytest.fail("should not run a stage")
    )

    with pytest.raises(SystemExit):
        pipeline.run_pipeline(tmp_config, start="generate", stop="generate", allow_generate=True)


def test_deepseek_generation_requires_deepseek_key(monkeypatch, tmp_config):
    tmp_config.models.generator = "deepseek-v4-flash"
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-is-not-enough")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(
        pipeline, "_run_stage", lambda *a, **k: pytest.fail("should not run a billed stage")
    )

    with pytest.raises(SystemExit, match="DEEPSEEK_API_KEY"):
        pipeline.run_pipeline(
            tmp_config,
            start="generate",
            stop="generate",
            allow_generate=True,
        )


def test_deepseek_generation_runs_with_deepseek_key(monkeypatch, tmp_config):
    tmp_config.models.generator = "deepseek-v4-flash"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    seen = []
    monkeypatch.setattr(pipeline, "_run_stage", lambda stage, config, setup: seen.append(stage))

    pipeline.run_pipeline(
        tmp_config,
        start="generate",
        stop="generate",
        allow_generate=True,
    )

    assert seen == ["generate"]


def test_keyless_slice_runs_without_key(monkeypatch, tmp_config):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seen: list[str] = []
    monkeypatch.setattr(pipeline, "_run_stage", lambda stage, config, setup: seen.append(stage))

    # download + extract call no model, so they run with no key set.
    pipeline.run_pipeline(tmp_config, start="download", stop="extract")

    assert seen == ["download", "extract"]


def test_eval_only_slice_runs_without_key(monkeypatch, tmp_config):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seen: list[str] = []
    monkeypatch.setattr(pipeline, "_run_stage", lambda stage, config, setup: seen.append(stage))

    pipeline.run_pipeline(tmp_config, start="eval", stop="eval")

    assert seen == ["eval"]


# --------------------------------------------------------------------------- CLI wiring
def test_cli_exposes_run_subcommand():
    from exdeval.cli import build_parser

    args = build_parser().parse_args(["run", "--setup", "1", "--start", "freeze", "--stop", "eval"])
    assert args.func.__name__ == "cmd_run"
    assert (args.start, args.stop, args.setup) == ("freeze", "eval", [1])


def test_run_takes_several_setups_in_order(monkeypatch, tmp_config):
    seen: list[tuple[str, int]] = []
    monkeypatch.setattr(
        pipeline, "_run_stage", lambda stage, config, setup: seen.append((stage, setup))
    )
    args = argparse.Namespace(setup=[1, 3], start="eval", stop="eval", allow_generate=False)

    cmd_run(tmp_config, args)

    assert seen == [("eval", 1), ("eval", 3)]


def _write_metrics(config, setup, f1):
    row = {"precision": f1, "recall": f1, "f1": f1, "tp": 1, "fp": 1, "fn": 1}
    block = {"micro": row, "macro_f1": f1}
    path = metrics_report_path(config, setup=setup)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "n_papers": 2,
                "per_category": {c: block for c in ("datasets", "baselines", "metrics")},
            }
        ),
        encoding="utf-8",
    )


def test_compare_reports_only_scored_setups_with_deltas(tmp_config):
    _write_metrics(tmp_config, 1, 0.25)
    _write_metrics(tmp_config, 3, 0.4)

    cmd_compare(tmp_config, argparse.Namespace())

    out = json.loads(
        (reports_dir(tmp_config) / "setup1_vs_setup2_vs_setup3.json").read_text("utf-8")
    )
    assert out["setups_compared"] == ["1", "3"]
    assert out["deltas_vs_setup1"] == {
        "3": {"datasets_f1": 0.15, "baselines_f1": 0.15, "metrics_f1": 0.15}
    }


def test_compare_refuses_to_write_an_empty_comparison(tmp_config):
    with pytest.raises(SystemExit, match="no scored setups"):
        cmd_compare(tmp_config, argparse.Namespace())
    assert not (reports_dir(tmp_config) / "setup1_vs_setup2_vs_setup3.json").exists()
