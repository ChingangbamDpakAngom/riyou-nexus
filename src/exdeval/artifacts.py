"""Read-only loaders for the artifacts a run produces on disk.

Presentation/analysis code (notably the demo notebook) must *show* committed artifacts, never
recompute them — there is no pipeline logic here, only typed reads that route through
:mod:`exdeval.paths`. Every read is UTF-8 and fails loudly with the offending path if a file is
missing, so a stale demo points at the exact artifact to regenerate.
"""

from __future__ import annotations

import json
from pathlib import Path

from .config import Config
from .paths import (
    annotation_path,
    generation_path,
    metrics_report_path,
    sections_path,
)
from .schemas import GenerationRecord


def _read_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_sections(config: Config, stem: str) -> dict[str, str]:
    """The model-facing sections extracted from a paper (abstract / introduction / methodology /
    related_work). The experimental section is never among them — it is sealed at extraction time.
    """
    return _read_json(sections_path(config, stem))


def load_annotation(config: Config, stem: str) -> dict:
    """The full gold annotation record for a paper (metadata + ``experimental_design``)."""
    return _read_json(annotation_path(config, stem))


def load_gold_design(config: Config, stem: str) -> dict:
    """Just the gold ``experimental_design`` block (datasets / baselines / metrics / sig-tests)."""
    return load_annotation(config, stem).get("experimental_design", {})


def load_generation(config: Config, stem: str, *, setup: int = 1) -> GenerationRecord:
    """The stored, validated generation record for a paper under a setup (with provenance)."""
    path = generation_path(config, stem, setup=setup)
    if not path.is_file():
        raise FileNotFoundError(f"generation not found: {path}")
    return GenerationRecord.model_validate_json(path.read_text(encoding="utf-8"))


def load_pred_design(config: Config, stem: str, *, setup: int = 1) -> dict:
    """Just the predicted ``experimental_design`` block for a paper under a setup."""
    return load_generation(config, stem, setup=setup).experimental_design.model_dump()


def load_metrics_report(config: Config, *, setup: int = 1) -> dict:
    """The automatic-evaluation report (per-category + per-paper P/R/F1) written by ``exdeval eval``."""
    return _read_json(metrics_report_path(config, setup=setup))
