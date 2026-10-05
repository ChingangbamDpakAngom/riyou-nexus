"""Second-marker safeguards: probe-based exclusion, validation-only prompt selection, annotator agreement."""

from __future__ import annotations

import argparse
import json

import pytest

from exdeval.cli import cmd_agreement, cmd_select_prompt
from exdeval.contamination.decontaminate import decontaminated_report
from exdeval.eval.stats import holm
from exdeval.paths import annotation_path, metrics_report_path, reports_dir


def test_holm_matches_hand_computed_values():
    # sorted p: .01*3=.03, .03*2=.06, .04*1=.04 -> monotone .06; returned in input order
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def _cats(tp, fp, fn, f1):
    row = {"tp": tp, "fp": fp, "fn": fn, "f1": f1}
    return {"datasets": row, "baselines": row, "metrics": row}


def test_flagged_papers_leave_counts_and_tests(tmp_config, tmp_path):
    per_paper = {
        1: {"a": _cats(1, 1, 1, 0.5), "b": _cats(0, 2, 2, 0.0), "mem": _cats(4, 0, 0, 1.0)},
        3: {"a": _cats(1, 1, 1, 0.5), "b": _cats(1, 1, 1, 0.5), "mem": _cats(0, 4, 4, 0.0)},
    }
    for setup, pp in per_paper.items():
        path = metrics_report_path(tmp_config, setup=setup)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"per_paper": pp}), encoding="utf-8")
    probe = tmp_path / "probe.json"
    probe.write_text(
        json.dumps(
            {
                "flag_threshold": 0.5,
                "per_paper": [
                    {"stem": "mem", "closed_book_f1": 0.9},
                    {"stem": "a", "closed_book_f1": 0.1},
                    {"stem": "b", "closed_book_f1": 0.45},
                ],
            }
        ),
        encoding="utf-8",
    )

    full, strict, loose = decontaminated_report(tmp_config, probe, [0.5, 0.4])["analyses"]

    assert full["excluded"] == [] and full["n_papers"] == {1: 3, 3: 3}
    assert strict["excluded"] == ["mem"] and strict["n_papers"] == {1: 2, 3: 2}
    assert loose["excluded"] == ["b", "mem"]
    # S1 without "mem": tp 1, fp 3, fn 3 -> P = R = .25
    assert strict["micro"][1]["datasets"]["f1"] == 0.25
    assert {t["n_pairs"] for t in strict["tests"]} == {2}


def test_select_prompt_refuses_the_scored_test_config(tmp_config):
    args = argparse.Namespace(setup=1, candidates=["setup1.v1"], allow_generate=True)
    with pytest.raises(SystemExit, match="scored test set"):
        cmd_select_prompt(tmp_config, args)


def test_identical_annotators_agree_perfectly(tmp_config, tmp_path):
    design = {
        "datasets": [{"name": "XSum"}],
        "baselines": [{"name": "BART"}],
        "metrics": [{"name": "ROUGE-L"}],
    }
    stem = "38_SAPGraph_Structure-aware_Extractive_Summarization"
    for folder in (annotation_path(tmp_config, stem).parent, tmp_path / "second"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{stem}.json").write_text(json.dumps({"experimental_design": design}), "utf-8")

    cmd_agreement(tmp_config, argparse.Namespace(other=str(tmp_path / "second")))

    report = json.loads((reports_dir(tmp_config) / "annotator_agreement.json").read_text("utf-8"))
    assert all(d["micro"]["f1"] == 1.0 for d in report["per_category"].values())
