#!/usr/bin/env python
"""Run the entire pipeline with one command — no need to chain the six `exdeval` verbs by hand.

    python run_pipeline.py                    # Setup 1: download → extract → distil → freeze → generate → eval
    python run_pipeline.py --setup 2          # the same stages for Setup 2
    python run_pipeline.py --start generate   # reuse the frozen briefs: generate + eval only
    python run_pipeline.py --start eval       # just re-score existing generations (offline)
    python run_pipeline.py --help             # all options

Thin wrapper over ``exdeval.pipeline`` so the package install gives both this file and the
``exdeval run`` / ``exdeval-run`` console scripts. The model stages (distil, generate) need
``GEMINI_API_KEY`` in ``.env``; offline slices (freeze, eval) do not.
"""

from exdeval.pipeline import main

if __name__ == "__main__":
    raise SystemExit(main())
