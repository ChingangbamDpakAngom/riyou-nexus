# Riyou-Nexus — `llm-experiment-design-eval`

> **Can AI design experiments that are rigorous enough to be trusted by humans?**

A benchmark that measures whether an LLM can design experiments a human researcher would trust.
All **three setups** run end to end and are scored: **Setup 1** (idea-only), **Setup 2** (detailed
methods), and **Setup 3** (related work). See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the full design.

## The task in one breath

An LLM reads a leakage-guarded slice of a paper — Setup 1: a **distilled idea** (problem + proposed
approach); Setup 2: the **full methodology**, guard-scrubbed; Setup 3: the **related-work section**,
guard-scrubbed — and proposes an experimental design (`datasets`, `baselines`, `metrics`,
`significance_tests`) in a fixed JSON schema. That prediction is scored against the human authors'
real design (the sealed *gold* annotation) by name-set Precision/Recall/F1.

**The single most important property: the answer must never leak into the input.** Gemini distils
the Setup 1 idea (convenience, not trusted); a *deterministic* guard then strips any specific that
survived. The rules are the contract; the model is not.

## Pipeline

```mermaid
graph TD
    subgraph L1 [Layer 1 — Corpus & Gold Ingestion]
        A1[corpus_papers_list.md] --> A3
        A0[(data/annotations/*.json<br/>gold — naming authority)] --> A3[build_manifest.py]
        A3 --> A4[(data/manifest.csv<br/>paper_id · anthology_id · stem)]
        A4 --> A5[corpus/download.py] --> A6[(data/papers/*.pdf)]
        A6 --> A7[extract/sections.py] --> A8[(data/sections/*.json<br/>4 sections — experimental sealed out)]
    end

    subgraph L2 [Layer 2 — Distil & Leak-Gate Guard]
        A8 --> B1[scrub/distil.py<br/>S1: Gemini reduce-only · S2/S3: verbatim section]
        B1 --> B2[scrub/guard.py<br/>deterministic strip vs gold + lexicons]
        B2 --> B3{cli verify --freeze<br/>leak-gate}
        B3 -->|0 leaks| B4[(data/inputs/setupN/*.txt<br/>frozen brief)]
        B3 -->|leak found| B1
    end

    subgraph L3 [Layer 3 — Generation]
        B4 --> C1[generate/run.py<br/>Gemini 2.5 Flash, temp 0]
        C1 --> C2[(data/generations/setupN/*.json)]
    end

    subgraph L4 [Layer 4 — Scoring & Reports]
        C2 --> D1[eval/metrics.py<br/>name-set P/R/F1 vs gold]
        A0 --> D1
        D1 --> D2[(results/reports/setupN_metrics.json)]
        D2 --> D3[three-way comparison<br/>setup1_vs_setup2_vs_setup3.json]
    end
```

**Pipeline highlights**

- **Naming convention.** Every artifact is named `{stem}.{ext}`, where the **stem is the gold
  annotation filename minus `.json`** (e.g. `38_SAPGraph_Structure-aware_Extractive_Summarization_for_Scientific`).
  The **join key is the integer serial** (digits before the first underscore = the corpus `paper_id`).
  `anthology_id` lives only *inside* each JSON record (it still derives the PDF URL); never in a filename.
- **The experimental section is gold-only** — extracted and sealed at Layer 1, never read or passed
  to any model in Layers 2–3.
- **The leak-gate is the contract, not a courtesy.** `verify --freeze` refuses to freeze any brief
  that still contains a gold answer surface form; a flagged brief loops back to distil/guard rather
  than freezing with a leak.
- `data/manifest.csv` is the join table — rebuild it any time with `python scripts/build_manifest.py`.

## Results (automatic evaluation)

Name-set micro-F1 vs the authors' real designs — 50 papers, Gemini 2.5 Flash, temperature 0:

| Setup | Input condition | Datasets | Baselines | Metrics |
|---|---|---|---|---|
| 1 (N=50) | distilled idea | .280 | .162 | .270 |
| 2 (N=49) | detailed methods | .253 | .158 | .323 |
| 3 (N=50) | related work | .245 | .082 | .340 |

**Headline finding:** more context consistently improves **metrics** predictions but *not*
datasets/baselines. Setup 2 scores 49 papers: paper #37 was held out after a leak-gate false
positive (gold `DECODE` matching inside the word "decoder") — leakage-safety over coverage.

These are deliberately strict scores: a prediction only counts if it names what the authors
actually chose, so a defensible *alternative* design scores as a false positive. Separating
"different from the authors" from "wrong" is the human-evaluation phase. Full reports:
`results/reports/setup{N}_metrics.json`, three-way comparison in
`results/reports/setup1_vs_setup2_vs_setup3.json`, and per-paper leak-gate audits in
`results/reports/setup{N}_strip_report.csv` (S1: 0 flags · S2: the one documented #37 flag ·
S3: 0 flags).

## Bring your own corpus

This repo ships **code, config, lexicons, and headline reports — not PDFs or gold answers.** Each user
supplies their own paper list and annotations; everything under `data/` (except `data/lexicons/`) is
git-ignored, so the repo is safe to share as-is.

**The end-to-end procedure is [`docs/bring_your_own_corpus.md`](docs/bring_your_own_corpus.md)** —
the quick version below gets you as far as extracted sections; the runbook covers the rest,
including the three steps that fail *quietly* when skipped (writing gold annotations, rebuilding
the manifest with `--list`, and extending the gazetteer for your domain). Annotation protocol:
[`docs/annotation_guide.md`](docs/annotation_guide.md).

```bash
# 1. Load a paper list (.md table or .csv) → build manifest → download PDFs (one command)
python scripts/load_corpus.py --list corpus_papers_list.md
#    …or your own list, e.g. examples/corpus_list_example.csv (a "Direct PDF" URL works for ANY source)

# 2. Extract sections, then write your gold to data/annotations/{stem}.json
exdeval extract
#    template: examples/gold_annotation_example.json  (schema: src/exdeval/schemas.py)

# 3. Rebuild the manifest so gold filenames become the naming authority, then run the pipeline
python scripts/build_manifest.py
```

With **no gold yet**, `build_manifest` derives artifact names from titles (bootstrap) so you can
download and extract first; once `data/annotations/` is populated, the gold filenames take over as the
canonical stems. Already have PDFs? Skip the download and place them directly:

```bash
python scripts/place_pdfs.py --src <your_pdf_folder>          # dry-run: reports matches
python scripts/place_pdfs.py --src <your_pdf_folder> --apply  # copy into data/papers/{stem}.pdf
```

## Install

```bash
make setup           # pip install -e ".[dev]"
cp .env.example .env # then fill in GEMINI_API_KEY (DEEPSEEK_API_KEY only if you switch the distiller)
```

Python 3.11+. PDF OCR fallback uses `pytesseract`, which needs the Tesseract binary installed locally.

## Run the whole pipeline in one command

Instead of chaining the six verbs below by hand, run the entire flow end to end:

```bash
python run_all_setups.py                       # all three setups, then the three-way comparison
python run_all_setups.py --setups 1            # a single setup: download → … → eval
python run_all_setups.py --start eval           # just re-score existing generations (fully offline)
python run_all_setups.py --compare-only         # (re)build the cross-setup comparison, no run
exdeval run --setup 2 --start freeze --stop eval --allow-generate   # single setup via the console script
```

`--setups` picks which setups to run (default all three); `--start` / `--stop` select an inclusive slice
of `download, extract, distil, freeze, generate, eval`. The model stages (`distil`, `generate`) need
`GEMINI_API_KEY` in `.env`. `freeze` is the leak-gate: if any brief still contains a gold answer name,
the run aborts before generation. **The gated stages (`freeze`, `generate`) are refused unless you pass
`--allow-generate`** — they re-freeze inputs and spend real API calls, so offline slices (`--start eval`,
`--compare-only`, `exdeval verify`) stay safe by default. See [`HOW_TO_RUN.md`](HOW_TO_RUN.md).

## CLI

Or drive each stage yourself:

```bash
exdeval download                 # md → data/papers/
exdeval extract                  # PDFs → data/sections/
exdeval distil   --setup 1       # sections → draft briefs (Gemini, reduce-only)
exdeval verify   --setup 1       # show strip-diff per paper; freeze with --freeze --allow-generate
exdeval generate --setup 1 --allow-generate  # frozen briefs → data/generations/setup1/ (Gemini, temp 0)
exdeval eval     --setup 1       # score generations vs gold → results/reports/setup1_metrics.json
exdeval strip-report --setup 1   # per-paper guard-strip + leak-gate audit CSV (offline, free)
exdeval probe                    # contamination probe — DRY RUN by default; --allow-run to spend calls
exdeval run      --setup 1       # the full pipeline, in order
```

The **contamination probe** (2nd-marker request) tests memorisation: closed-book generation from
title/venue only, scored with the same matcher, flagging papers whose design the model may have seen
in pre-training. Running it with `--allow-run` writes `results/reports/contamination_probe.json`.
That report is **not** included here: the probe ships as a reusable tool, but this study's position on
pre-training contamination is argued from the withheld answer key and the recall-invariance of the
between-condition comparison rather than measured by a probe run.

## Notebooks (demo walkthroughs)

One notebook per setup under [`notebooks/`](notebooks/) — each walks the leak-gate first (the core
contribution), then the results, with a Graphviz workflow diagram per setup (`notebooks/assets/`).
All cells run offline — no API key, no model calls — but they read local run artifacts
(`data/annotations|sections|generations` + `results/reports/`), so on a fresh clone you need your own
corpus data first (see *Bring your own corpus*). Companion doc:
[`docs/notebooks_workflow_and_principles.md`](docs/notebooks_workflow_and_principles.md).

## Repository layout

```text
ARCHITECTURE.md        system design: components, leakage defence, gating, decisions
HOW_TO_RUN.md          runbook: safe offline slices vs gated full reproduction
config.yaml            single source of truth for a run (models, paths, prompts)
run_all_setups.py      all-setups orchestrator + three-way comparison
corpus_papers_list.md  the 50-paper corpus list (single source of truth)
src/exdeval/           the package: corpus/ extract/ scrub/ generate/ eval/ contamination/
scripts/               load_corpus.py · build_manifest.py · place_pdfs.py
data/                  per-user, git-ignored: papers/ sections/ annotations/ inputs/ generations/
data/lexicons/         tracked guard vocabulary: datasets/metrics/baselines + aliases.csv
results/reports/       tracked headline artifacts: metrics, comparison, strip reports
notebooks/             per-setup demo walkthroughs + workflow diagrams
tests/                 69 offline tests, model clients mocked
docs/                  see the index below
examples/              corpus-list + gold-annotation templates for bring-your-own-corpus
```

Full annotated tree (per phase): [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md).

**Docs index:** [`docs/leakage_methodology.md`](docs/leakage_methodology.md) (why the defence is
built this way) · [`docs/annotation_guide.md`](docs/annotation_guide.md) (how to produce gold) ·
[`docs/runbook_generation.md`](docs/runbook_generation.md) (operational notes for gated runs) ·
[`docs/IMPLEMENTATION_CHECKLIST.md`](docs/IMPLEMENTATION_CHECKLIST.md) (phase-by-phase status).

## Configuration

`config.yaml` is the single source of truth for a run (models, paths, temperature, prompt version).
API keys come from `.env` only (names listed in `.env.example`); `.env` is git-ignored.

## Tests

```bash
make test            # pytest, model clients mocked — no network
make lint            # ruff + black --check
```

## Status

See `docs/IMPLEMENTATION_CHECKLIST.md`. All three setups run end to end and are scored, with a
three-way comparison (`results/reports/setup1_vs_setup2_vs_setup3.json`). The contamination probe is
built (`exdeval probe`, dry-run by default) but has not yet been run; human evaluation and
significance statistics are the remaining phases.

## License

MIT — see [`LICENSE`](LICENSE).
