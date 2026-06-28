"""Setup-aware input builder — the seam that keeps generation setup-agnostic.

``build_setup1_input`` returns the frozen idea brief for a paper. Setups 2-3 add sibling builders
(methodology input, related-work input); ``run.py`` calls the right one per setup and otherwise stays
identical. This is what lets the notebooks later show all three setups through one code path.
"""

from __future__ import annotations

from pathlib import Path


def build_setup1_input(brief_path: Path) -> str:
    """Read the frozen, hand-verified Setup 1 idea brief for a paper.

    The brief is the *only* thing the generator sees in Setup 1; the file is already guarded + frozen.
    """
    brief_path = Path(brief_path)
    if not brief_path.is_file():
        raise FileNotFoundError(
            f"Frozen Setup 1 brief not found: {brief_path}. Run distil + verify (freeze) first."
        )
    return brief_path.read_text(encoding="utf-8").strip()
