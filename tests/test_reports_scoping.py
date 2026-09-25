"""The scored record must be unreachable from a run under any other config.

``results/reports/`` holds the numbers the paper reports. Before report paths were scoped,
*any* config — including a user's own copy with its own data folder — wrote there, and a partial
run silently replaced the three-way comparison with a one-setup version. These tests pin the rule
that prevents it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from exdeval.config import load_config
from exdeval.paths import metrics_report_path, reports_dir, reports_slug
from exdeval.runlog import corpus_counts, record_run, run_log_path

CONFIG_TEMPLATE = """\
project: {project}
paths:
  corpus_list: papers.md
  manifest: {data}/manifest.csv
  papers: {data}/papers
  sections: {data}/sections
  annotations: {data}/annotations
  lexicons: data/lexicons
  inputs: {data}/inputs
  generations: {data}/generations
  cache: .cache-{slug}
models:
  distiller: gemini-2.5-flash
  generator: gemini-2.5-flash
prompts:
  setup1: setup1.v1
"""


def write_config(root: Path, name: str, *, project: str = "Test", data: str = "data") -> Path:
    path = root / name
    slug = name.removeprefix("config.").removesuffix(".yaml") or "default"
    path.write_text(CONFIG_TEMPLATE.format(project=project, data=data, slug=slug), encoding="utf-8")
    return path


def test_project_config_keeps_the_canonical_reports_folder(tmp_path: Path) -> None:
    config = load_config(write_config(tmp_path, "config.yaml"))
    expected = tmp_path / "results" / "reports"

    assert reports_slug(config) is None
    assert reports_dir(config) == expected
    assert metrics_report_path(config, setup=1) == expected / "setup1_metrics.json"


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("config.validation.yaml", "validation"),
        ("config.mycorpus.yaml", "mycorpus"),
        ("my_run.yaml", "my-run"),
        ("config.Corpus Two.yaml", "corpus-two"),
    ],
)
def test_any_other_config_gets_its_own_reports_folder(
    tmp_path: Path, filename: str, expected: str
) -> None:
    config = load_config(write_config(tmp_path, filename, data="data-other"))

    assert reports_slug(config) == expected
    assert reports_dir(config) == tmp_path / "results" / expected / "reports"


def test_a_user_run_cannot_reach_the_scored_reports(tmp_path: Path) -> None:
    """The property that matters: no non-default config resolves into results/reports/."""
    scored = load_config(write_config(tmp_path, "config.yaml"))
    theirs = load_config(write_config(tmp_path, "config.theirs.yaml", data="data-theirs"))

    for setup in (1, 2, 3):
        assert metrics_report_path(theirs, setup=setup) != metrics_report_path(scored, setup=setup)
    assert reports_dir(scored) not in reports_dir(theirs).parents
    assert reports_dir(theirs).is_relative_to(tmp_path / "results")


def test_run_log_is_scoped_the_same_way(tmp_path: Path) -> None:
    scored = load_config(write_config(tmp_path, "config.yaml"))
    theirs = load_config(write_config(tmp_path, "config.theirs.yaml", data="data-theirs"))

    assert run_log_path(scored) == tmp_path / "runs" / "default" / "run_log.md"
    assert run_log_path(theirs) == tmp_path / "runs" / "theirs" / "run_log.md"


def test_draft_briefs_are_not_counted_as_frozen(tmp_path: Path) -> None:
    """`distil` writes {stem}.draft.txt and `freeze` writes {stem}.txt into the same folder."""
    config = load_config(write_config(tmp_path, "config.yaml"))
    inputs = config.inputs_dir(1)
    inputs.mkdir(parents=True)
    (inputs / "01_Paper.draft.txt").write_text("draft", encoding="utf-8")

    counts = corpus_counts(config, setup=1)
    assert counts["draft_briefs"] == 1
    assert counts["frozen_briefs"] == 0

    (inputs / "01_Paper.txt").write_text("frozen", encoding="utf-8")
    assert corpus_counts(config, setup=1)["frozen_briefs"] == 1


def test_a_failed_run_is_logged_as_a_failure(tmp_path: Path) -> None:
    """A log that recorded only successes would be worse than no log."""
    config = load_config(write_config(tmp_path, "config.theirs.yaml", data="data-theirs"))
    entry = {
        "setup": 2,
        "start": "distil",
        "stop": "distil",
        "status": "failed",
        "error": "SystemExit: GEMINI_API_KEY is not set",
        "seconds": 0.4,
        "before": corpus_counts(config, setup=2),
        "after": corpus_counts(config, setup=2),
        "finished_at": "2026-08-11T00:00:00+00:00",
        "who": "tester",
        "machine": "ci",
    }
    path = record_run(config, entry=entry)
    text = path.read_text(encoding="utf-8")

    assert path == run_log_path(config)
    assert "FAILED" in text
    assert "GEMINI_API_KEY is not set" in text

    record_run(config, entry={**entry, "status": "ok", "error": ""})
    assert path.read_text(encoding="utf-8").count("## ") == 2  # appends, never overwrites
