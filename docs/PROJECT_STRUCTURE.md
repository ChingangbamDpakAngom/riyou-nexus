# Project Structure — llm-experiment-design-eval (full target tree)

This is the **complete intended structure** for the whole project, not just Setup 1. Use it as a reference map: create each area when its phase arrives. Tags on the right show which phase owns each path.

**Phase tags:** `[P0]` scaffold · `[P1]` corpus & gold · `[P2]` Setup 1 · `[P3]` Setups 2–3 · `[P4]` automatic eval · `[P5]` human eval / contamination / stats · `[P6]` notebooks (last) · `[opt]` optional / supervisor-gated

**Three structural ideas to keep in mind:**
- Anything under `inputs/`, `generations/`, and `prompts/` **multiplies by setup** (`setup1` / `setup2` / `setup3`). That triple is the *only* per-setup difference — same code, different input + prompt.
- Name lists (`data/lexicons/`) are **data, not code** — kept editable outside `src/` so the guard loads them at run time rather than hardcoding them. The three design categories are the deliberate opposite: `CATEGORIES` in `src/exdeval/eval/metrics.py` fixes them in code, because datasets/baselines/metrics *are* the benchmark's definition of a design, not a knob a user should turn. (An earlier plan kept them in a `docs/rubric.md`; it was never written, because a rubric that varies makes scores incomparable across runs.)
- **One filename convention everywhere:** every artifact is `{stem}.{ext}`, where the **stem is the gold annotation filename minus `.json`** (e.g. `38_SAPGraph_Structure-aware_Extractive_Summarization_for_Scientific`). The **join key is the integer serial** (digits before the first underscore = corpus `paper_id`). `anthology_id` is a field *inside* each JSON record (it still derives the PDF URL + venue/holdout partition), never in a filename. `data/manifest.csv` is the join table (`scripts/build_manifest.py`); `src/exdeval/paths.py` is the resolver every path routes through.

## What was built, and what was not

The tree below is the **plan**. Several areas in it were never built, and that was a choice
rather than an omission — each was optional in the submitted project plan or absent from it
entirely. They are kept in the map so the shape of the design stays visible, but **do not go
looking for them in the code**:

| Planned path | Status |
|---|---|
| `src/exdeval/human/` (`rubric.py`, `blinding.py`, `agreement.py`) | **not built.** The human evaluation was run as a blinded rating exercise with its analysis kept outside the package; the plan required the evaluation to be *done*, not to live in `src/`. |
| `src/exdeval/stats/` (`tests.py`, `correlation.py`) | **not built**, same reason. Wilcoxon with Holm correction, bootstrap confidence intervals and the trust/F1 correlations were computed in analysis scripts; their outputs ship as `results/reports/significance_tests.json` and `confidence_intervals.json`. |
| `src/exdeval/novelty/`, `data/novelty/` | **not built.** The plan lists annotating related papers' designs as something to do *"perhaps"* — an optional way to enlarge the ground-truth pool. Depth on the three setups was chosen instead. |
| `holdout_papers_list.md`, `data/holdout/`, `contamination/holdout.py` | **not built.** A post-cutoff comparison set was never a plan item. Pre-training contamination is handled by an explicit statement in the write-up, resting on the withheld answer key and the recall-invariance of the between-condition comparison. `contamination/probe.py` exists and is released; it was deliberately not run. |
| `data/ratings/round1,round2` | **not built** as package directories; the ratings live with the human-evaluation analysis. |
| `results/tables/`, `results/figures/` | **not built.** Reports are written to `results/reports/`; figures are generated into the write-up. |
| `docs/rubric.md` | **not built** — see the note above on `CATEGORIES`. |

Two places where the map *understates* what exists: `tests/` lists four files but there are
thirteen (73 tests), and `src/exdeval/` also contains `paths.py` (the stem/manifest resolver
every path routes through), `pipeline.py` (stage sequencing and gating) and `artifacts.py`.
The repository directory is `riyou-nexus`; the package installed from it is `exdeval`.

```text
llm-experiment-design-eval/
├── README.md
├── pyproject.toml                  # installable package + pinned deps             [P0]
├── Makefile                        # make setup|download|extract|distil|generate|test [P0]
├── config.yaml                     # single source of truth for a run              [P0]
├── .env.example                    # API key NAMES only (no values)                [P0]
├── .gitignore                      # ignores .env, data/papers/*.pdf, caches       [P0]
├── corpus_papers_list.md           # 50 papers — single source of truth            [P1]
├── holdout_papers_list.md          # post-cutoff papers for contamination check    [P5]
│
├── data/
│   ├── manifest.csv                # join table: paper_id, anthology_id, stem, title, url [P2]
│   ├── lexicons/                   # name lists for the leakage guard + matcher    [P2]
│   │   ├── datasets.txt
│   │   ├── metrics.txt
│   │   ├── baselines.txt
│   │   └── aliases.csv             # canonical ↔ variant (guard + matcher share)
│   ├── papers/                     # raw PDFs, {stem}.pdf  (git-ignored)           [P1]
│   ├── sections/                   # extracted sections, {stem}.json               [P1]
│   ├── annotations/                # GOLD, READ-ONLY, {stem}.json (naming authority) [P1]
│   ├── inputs/                     # FROZEN, hand-verified model inputs
│   │   ├── setup1/                 #   idea brief                                  [P2]
│   │   ├── setup2/                 #   methodology input                          [P3]
│   │   └── setup3/                 #   related-work input                         [P3]
│   ├── generations/                # model outputs + provenance
│   │   ├── setup1/                                                                [P2]
│   │   ├── setup2/                                                                [P3]
│   │   └── setup3/                                                                [P3]
│   ├── ratings/                    # human rubric ratings (source-blind)          [P5]
│   │   ├── round1/
│   │   └── round2/                 #   test–retest re-rating after a time gap
│   ├── novelty/                    # alternative-valid designs from related papers [opt]
│   └── holdout/                    # mirrors the main pipeline, post-cutoff set    [P5]
│       ├── papers/  sections/  annotations/
│       ├── inputs/      {setup1,setup2,setup3}/
│       └── generations/ {setup1,setup2,setup3}/
│
├── src/
│   └── exdeval/
│       ├── __init__.py
│       ├── config.py               # load + validate config.yaml                  [P0]
│       ├── schemas.py              # Item, ExperimentalDesign, PaperRecord, ...    [P0]
│       ├── corpus/
│       │   └── download.py         # parse md → anthology id → fetch PDF          [P1]
│       ├── extract/
│       │   └── sections.py         # pdfplumber + OCR fallback → 4 sections       [P1]
│       ├── scrub/
│       │   ├── distil.py           # setup 1 idea brief (DeepSeek)                [P2]
│       │   ├── guard.py            # deterministic strip (all setups)             [P2]
│       │   ├── gazetteer.py        # loads data/lexicons/*                        [P2]
│       │   └── build_input.py      # setup-aware input builder                    [P2/3]
│       ├── generate/
│       │   ├── client.py           # deepseek + gemini clients, retry, cache      [P2]
│       │   ├── run.py              # run_setup(setup, ...) — one shared path      [P2/3]
│       │   └── prompts/
│       │       ├── setup1.v1.txt                                                  [P2]
│       │       ├── setup2.v1.txt                                                  [P3]
│       │       └── setup3.v1.txt                                                  [P3]
│       ├── eval/
│       │   ├── matching.py         # name-set match: exact → alias → fuzzy        [P4]
│       │   └── metrics.py          # per-category Precision / Recall / F1         [P4]
│       ├── contamination/
│       │   ├── probe.py            # unprompted reproduction (memorisation)       [P5]
│       │   └── holdout.py          # post-cutoff comparison                       [P5]
│       ├── human/
│       │   ├── rubric.py           # 5-dimension 1–5 scale                        [P5]
│       │   ├── blinding.py         # source-blind presentation                    [P5]
│       │   └── agreement.py        # Cohen's κ, ICC, test–retest                  [P5]
│       ├── novelty/
│       │   └── related.py          # alternative-valid annotation support         [opt]
│       ├── stats/
│       │   ├── tests.py            # Wilcoxon, sign test, bootstrap CI            [P5]
│       │   └── correlation.py      # automatic vs human                          [P5]
│       └── cli.py                  # download|extract|distil|verify|generate|eval [P1+]
│
├── notebooks/                      # one end-to-end walkthrough per setup (reads committed artifacts)
│   ├── 01_setup1_idea_only.ipynb        #   Setup 1: one paper, sealed → strip-diff → design → score
│   ├── 02_setup2_detailed_methods.ipynb #   Setup 2: same, guard-only methodology
│   ├── 03_setup3_related_work.ipynb     #   Setup 3: same, guard-only related work
│   └── assets/                          #   Graphviz workflow diagrams (setup{1,2,3}_workflow.{dot,svg})
│
├── tests/
│   ├── test_schemas.py             # round-trips; model emits design block only   [P0]
│   ├── test_download.py            # dotted anthology IDs parse correctly         [P1]
│   ├── test_guard.py              # no gold term / result number survives        [P2]
│   └── test_matching.py            # suffix-preserving, alias, guarded fuzzy      [P4]
│
├── results/
│   ├── tables/                                                                    [P4+]
│   ├── figures/
│   └── reports/                    # generated csv / json metrics
│
└── docs/
    ├── PROJECT_STRUCTURE.md                 # this file
    ├── IMPLEMENTATION_CHECKLIST.md          # phase-by-phase build status
    ├── leakage_methodology.md               # the leakage/rigor framing
    ├── notebooks_workflow_and_principles.md # workflow + principles behind the notebooks
    └── runbook_generation.md                # how to (re)generate the artifacts
```

## Notes

- **Holdout as a partition.** `data/holdout/` physically separates post-cutoff papers so they can never accidentally mix into the main 2022 stats. If you'd rather keep one corpus, the alternative is a single tree with a manifest flag marking holdout papers by `anthology_id` — either works; physical separation is harder to get wrong.
- **`build_input.py` is the seam.** It returns the right frozen input per setup; `run.py`'s `run_setup(setup, ...)` stays setup-agnostic. This is what lets the notebooks later show all three setups through one function call.
- **Nothing here forces the optional work.** `novelty/` and the holdout subtree exist in the map so you know where they'd go, but the core result stands without them.
