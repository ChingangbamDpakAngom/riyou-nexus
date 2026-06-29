"""Tests for the presentation-layer helpers the demo notebook imports.

Covers the categorised strip-diff (guard), one-paper prediction-vs-gold alignment + per-paper P/R/F1
(eval.compare), the disk-artifact loaders + prompt renderer (artifacts / generate.run), and project
root discovery (config). All offline; no model is ever called.
"""

from __future__ import annotations

import json
from pathlib import Path

from exdeval.artifacts import (
    load_gold_design,
    load_metrics_report,
    load_pred_design,
    load_sections,
)
from exdeval.config import find_project_root
from exdeval.eval.compare import MATCHED, MISSED, SPURIOUS, compare_design, score_rows
from exdeval.generate.run import build_prompt
from exdeval.paths import (
    annotation_path,
    brief_path,
    generation_path,
    metrics_report_path,
    sections_path,
    stem_for,
)
from exdeval.scrub.guard import category_of, strip_diff

STEM = "01_BRIO_Bringing_Order_to_Abstractive_Summarization"


# --------------------------------------------------------------------------- guard strip-diff
def test_category_of_classifies_names_and_numbers(gazetteer):
    assert category_of("SQuAD", gazetteer) == "dataset"
    assert category_of("BLEU", gazetteer) == "metric"
    assert category_of("BERT", gazetteer) == "baseline"
    assert category_of("cnndm", gazetteer) == "dataset"  # via alias → CNN/DailyMail
    assert category_of("12.3", gazetteer) == "number"


def test_strip_diff_attributes_terms_to_their_section(gazetteer):
    sections = {
        "abstract": "We evaluate on SQuAD and report BLEU of 12.3 .",
        "introduction": "Our BERT baseline is strong.",
    }
    rows = strip_diff(sections, gazetteer)
    triples = {(r.term, r.category, r.section) for r in rows}
    assert ("SQuAD", "dataset", "abstract") in triples
    assert ("BLEU", "metric", "abstract") in triples
    assert ("12.3", "number", "abstract") in triples
    assert ("BERT", "baseline", "introduction") in triples


def test_strip_diff_dedupes_per_section(gazetteer):
    rows = strip_diff({"abstract": "BLEU and BLEU again"}, gazetteer)
    assert [(r.term, r.section) for r in rows].count(("BLEU", "abstract")) == 1


# --------------------------------------------------------------------------- eval.compare
GOLD = {
    "datasets": [{"name": "SQuAD"}],
    "baselines": [{"name": "BERT"}],
    "metrics": [{"name": "ROUGE-L"}, {"name": "BLEU"}],
}
PRED = {
    "datasets": [{"name": "SQuAD"}],
    "baselines": [{"name": "BART"}],
    "metrics": [{"name": "ROUGE-L"}],
}


def test_compare_design_emits_matched_missed_spurious():
    rows = compare_design(GOLD, PRED, aliases={})
    verdicts = {(r.category, r.gold, r.pred, r.verdict) for r in rows}
    assert ("datasets", "SQuAD", "SQuAD", MATCHED) in verdicts
    assert ("baselines", "BERT", "", MISSED) in verdicts
    assert ("baselines", "", "BART", SPURIOUS) in verdicts
    assert ("metrics", "ROUGE-L", "ROUGE-L", MATCHED) in verdicts
    assert ("metrics", "BLEU", "", MISSED) in verdicts


def test_score_rows_matches_verdict_counts():
    prf = score_rows(compare_design(GOLD, PRED, aliases={}))
    assert prf["datasets"].f1 == 1.0
    assert prf["baselines"].tp == 0 and prf["baselines"].fp == 1 and prf["baselines"].fn == 1
    # metrics: 1 tp, 0 fp, 1 fn → P 1.0, R 0.5, F1 0.667
    assert prf["metrics"].precision == 1.0
    assert prf["metrics"].recall == 0.5
    assert round(prf["metrics"].f1, 3) == 0.667


# --------------------------------------------------------------------------- config
def test_find_project_root_walks_up(tmp_path):
    (tmp_path / "config.yaml").write_text("project: x\n", encoding="utf-8")
    nested = tmp_path / "notebooks" / "deep"
    nested.mkdir(parents=True)
    assert find_project_root(nested) == tmp_path.resolve()


# --------------------------------------------------------------------------- artifacts + prompt
def _seed(config):
    """Write the minimal on-disk artifacts the loaders read for STEM."""
    for d in (config.paths.sections, config.paths.annotations, config.inputs_dir(1)):
        d.mkdir(parents=True, exist_ok=True)
    sections_path(config, STEM).write_text(
        json.dumps(
            {
                "abstract": "an idea",
                "introduction": "more idea",
                "methodology": "",
                "related_work": "",
            }
        ),
        encoding="utf-8",
    )
    annotation_path(config, STEM).write_text(
        json.dumps({"experimental_design": {"datasets": [{"name": "CNN/DailyMail"}]}}),
        encoding="utf-8",
    )
    brief_path(config, STEM).write_text("a clean idea brief", encoding="utf-8")
    gen = {
        "paper_id": 1,
        "title": "BRIO",
        "authors": [],
        "year": "2022",
        "anthology_id": "2022.acl-long.207",
        "link": "https://x",
        "experimental_design": {
            "datasets": [{"name": "XSum"}],
            "baselines": [],
            "metrics": [],
            "significance_tests": [],
        },
        "provenance": {"setup": 1},
    }
    p = generation_path(config, STEM, setup=1)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(gen), encoding="utf-8")
    rep = metrics_report_path(config, setup=1)
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text(json.dumps({"n_papers": 1, "per_category": {}}), encoding="utf-8")


def test_loaders_and_build_prompt_roundtrip(tmp_config):
    _seed(tmp_config)
    assert stem_for(1, config=tmp_config) == STEM
    assert load_sections(tmp_config, STEM)["abstract"] == "an idea"
    assert load_gold_design(tmp_config, STEM)["datasets"][0]["name"] == "CNN/DailyMail"
    assert load_pred_design(tmp_config, STEM, setup=1)["datasets"][0]["name"] == "XSum"
    assert load_metrics_report(tmp_config, setup=1)["n_papers"] == 1

    prompt = build_prompt(tmp_config, STEM, setup=1)
    assert "a clean idea brief" in prompt  # frozen brief is embedded
    assert "{brief}" not in prompt  # placeholder fully substituted


def test_metrics_report_path_under_results_reports(tmp_config):
    p = metrics_report_path(tmp_config, setup=1)
    assert p == Path(tmp_config.root) / "results" / "reports" / "setup1_metrics.json"
