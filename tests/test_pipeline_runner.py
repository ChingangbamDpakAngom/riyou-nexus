"""Tests for the one-command end-to-end runner (exdeval.pipeline).

Stage dispatch is monkeypatched so these stay offline and fast — they check the *orchestration*
(stage order, slicing, the fail-fast key check), not the stages themselves (covered by test_pipeline).
"""

from __future__ import annotations

import json

import pytest
import run_all_setups as all_setups

from exdeval import pipeline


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


def test_keyless_slice_runs_without_key(monkeypatch, tmp_config, tmp_path, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seen: list[str] = []
    monkeypatch.setattr(pipeline, "_run_stage", lambda stage, config, setup: seen.append(stage))

    # download + extract call no model, so they run with no key set.
    pipeline.run_pipeline(tmp_config, start="download", stop="extract")

    assert seen == ["download", "extract"]

    # The integrated cross-generator comparison is also offline and delegates to the locked
    # analysis script with the current interpreter.
    script = tmp_path / "analyse.py"
    script.write_text("# frozen offline analysis\n", encoding="utf-8")
    report_path = tmp_path / "cross_generator_analysis.json"
    cross_model = [
        {
            "setup": setup,
            "category": category,
            "mean_delta": 0.01 * setup,
            "p_holm": 0.04 if setup == 3 and category == "baselines" else 0.5,
            "significant_at_0.05_holm": setup == 3 and category == "baselines",
        }
        for setup in (1, 2, 3)
        for category in all_setups.CATEGORIES
    ]
    report = {
        "cross_model": cross_model,
        "model_by_context_interactions": [{"significant_at_0.05_holm": False} for _ in range(9)],
    }
    subprocess_call = {}

    def fake_subprocess_run(command, *, cwd, check):
        subprocess_call.update(command=command, cwd=cwd, check=check)
        report_path.write_text(json.dumps(report), encoding="utf-8")

    monkeypatch.setattr(all_setups, "CROSS_GENERATOR_ANALYSIS", script)
    monkeypatch.setattr(all_setups, "CROSS_GENERATOR_REPORT", report_path)
    monkeypatch.setattr(all_setups.importlib.util, "find_spec", lambda _name: object())
    monkeypatch.setattr(all_setups.subprocess, "run", fake_subprocess_run)

    assert all_setups.run_cross_generator_analysis() == report
    assert subprocess_call == {
        "command": [all_setups.sys.executable, str(script)],
        "cwd": all_setups.ROOT,
        "check": True,
    }

    all_setups._print_cross_generator_table(report)
    output = capsys.readouterr().out
    assert "S1" in output and "S2" in output and "S3" in output
    assert "1/9 paired differences survive Holm" in output
    assert "0/9 model-by-context interactions survive Holm" in output

    monkeypatch.setattr(all_setups.importlib.util, "find_spec", lambda _name: None)
    with pytest.raises(RuntimeError, match="uv sync --extra analysis"):
        all_setups.run_cross_generator_analysis()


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
    assert (args.start, args.stop, args.setup) == ("freeze", "eval", 1)
