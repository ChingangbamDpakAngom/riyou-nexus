"""Setup-aware input builder — the seam that keeps generation setup-agnostic.

Every setup's generator input is a frozen, hand-verified brief at ``data/inputs/setup{n}/{stem}.txt``
(Setup 1: idea brief; Setup 2: method brief). The brief is the *only* thing the generator sees, and
it is already guarded + leak-checked + frozen. ``run.py`` resolves the right file per setup through
``build_setup_input`` and otherwise stays identical across setups.
"""

from __future__ import annotations

from .. import paths
from ..config import Config


def build_setup_input(config: Config, stem: str, *, setup: int) -> str:
    """Read the frozen, verified brief for ``stem`` under the given setup."""
    # We read the frozen file only — never re-distil or re-guard at generation time. The brief the
    # generator sees must be exactly the one that was verified and leak-checked, so reproducibility
    # and the answer-blind guarantee both hinge on this being a plain read of a frozen artifact.
    brief = paths.brief_path(config, stem, setup=setup)
    if not brief.is_file():
        raise FileNotFoundError(
            f"Frozen setup {setup} brief not found: {brief}. Run distil + verify --freeze first."
        )
    return brief.read_text(encoding="utf-8").strip()
