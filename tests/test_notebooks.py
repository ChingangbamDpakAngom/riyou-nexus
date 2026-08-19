"""Static checks on the shipped notebooks, so a broken one fails CI instead of a user's kernel.

These do not execute the notebooks (that needs an API key and real papers). They check the things
that silently rot: valid JSON, code that compiles, and the invariants that keep a live run off the
scored record.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

NOTEBOOKS = Path(__file__).resolve().parents[1] / "notebooks"
LIVE = sorted(NOTEBOOKS.glob("0[123]_setup?_run.ipynb"))
DEMO = sorted((NOTEBOOKS / "demo").glob("*.ipynb"))
ALL = sorted(NOTEBOOKS.glob("*.ipynb")) + DEMO


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def code_source(nb: dict) -> str:
    return "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")


def all_source(nb: dict) -> str:
    return "\n".join("".join(c["source"]) for c in nb["cells"])


def test_the_expected_notebooks_exist() -> None:
    """Three live runners, three demos — a rename that breaks the docs fails here first."""
    assert [p.name for p in LIVE] == [
        "01_setup1_run.ipynb",
        "02_setup2_run.ipynb",
        "03_setup3_run.ipynb",
    ]
    assert len(DEMO) == 3


@pytest.mark.parametrize("path", ALL, ids=lambda p: p.name)
def test_notebook_is_valid_and_every_code_cell_compiles(path: Path) -> None:
    nb = load(path)
    assert nb["nbformat"] == 4
    assert nb["cells"], "notebook has no cells"
    for i, cell in enumerate(nb["cells"]):
        if cell["cell_type"] != "code":
            continue
        compile("".join(cell["source"]), f"{path.name}:cell{i}", "exec")


@pytest.mark.parametrize("path", LIVE, ids=lambda p: p.name)
def test_live_notebook_defaults_to_its_own_config(path: Path) -> None:
    """A live notebook must never default at the scored config — that is the whole safety story."""
    src = code_source(load(path))
    assert 'CONFIG_PATH = "config.mycorpus.yaml"' in src
    assert 'CONFIG_PATH = "config.yaml"' not in src
    assert "ALLOW_GENERATE = False" in src, "gated stages must start locked"


@pytest.mark.parametrize("path", LIVE, ids=lambda p: p.name)
def test_live_notebook_refuses_the_scored_config_at_the_gate(path: Path) -> None:
    src = code_source(load(path))
    assert 'SCORED_RECORD = config_file.name == "config.yaml"' in src
    assert "if SCORED_RECORD:" in src


@pytest.mark.parametrize("path", LIVE, ids=lambda p: p.name)
def test_live_notebook_handles_a_refusal_without_a_traceback(path: Path) -> None:
    """The leak gate raises SystemExit; a refusal must read as a decision, not a crash."""
    src = code_source(load(path))
    assert "except SystemExit" in src
    assert "STOPPED" in src


@pytest.mark.parametrize("path", LIVE, ids=lambda p: p.name)
def test_live_notebook_excludes_draft_briefs_when_picking_a_paper(path: Path) -> None:
    """Regression: `*.txt` also matches `{stem}.draft.txt`, which resolved STEM to '...draft'."""
    src = code_source(load(path))
    assert '.endswith(".draft.txt")' in src


@pytest.mark.parametrize("path", LIVE, ids=lambda p: p.name)
def test_live_notebook_logs_every_stage_it_runs(path: Path) -> None:
    src = code_source(load(path))
    assert src.count("with logged_run(") == 4  # free stages, distil, gated, eval


@pytest.mark.parametrize("path", LIVE, ids=lambda p: p.name)
def test_live_notebook_does_not_claim_papers_are_held_out(path: Path) -> None:
    """Freeze is all-or-nothing (cli.cmd_verify): there is no per-paper hold-out to describe."""
    assert "held out" not in all_source(load(path))


@pytest.mark.parametrize("path", DEMO, ids=lambda p: p.name)
def test_demo_notebook_keeps_its_outputs_and_its_assets(path: Path) -> None:
    """The demo track is an exhibit: its stored outputs are the point, and it sits one level down."""
    nb = load(path)
    stored = sum(len(c.get("outputs", [])) for c in nb["cells"] if c["cell_type"] == "code")
    assert stored > 0, "demo notebook lost its executed outputs"
    assert "(assets/" not in all_source(nb), "asset link not updated for notebooks/demo/"
