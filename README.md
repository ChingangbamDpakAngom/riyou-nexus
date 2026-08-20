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
S3: 0 flags). The Gemini-vs-DeepSeek comparison is in
`results/reports/cross_generator_analysis.json`.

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

## Choose the correct workspace

| Goal | Start with |
|---|---|
| Reproduce the published scores/audits | Code ZIP with `reproduction-data.zip` overlaid into the same folder; no API key |
| Run a completely new corpus | A fresh, separate code-only extraction; never overlay the reproduction archive |
| View the setup notebooks | The combined data workspace; install the notebook extra |
| Run notebook 00 on your own corpus | The separate code-only workspace and a copied config with separate data/results paths |

The reproduction archive contains the paper's 50-paper manifest and answer-key material.
It is not starter data for a new corpus. See [REPRODUCE.md](REPRODUCE.md) for the reproduction route and
[the own-corpus guide](docs/bring_your_own_corpus.md) for a new study.

## Install

```bash
pip install -e ".[dev,notebook,analysis]"   # core, tests, notebooks, stats
pip install -e ".[dashboard]"               # only if you want the results dashboard
# Copy .env.example to .env only if you intend to run model stages, then add the keys you need:
#   GEMINI_API_KEY    the default generator (and the Setup 1 distillation)
#   DEEPSEEK_API_KEY  the second generator, for the cross-generator comparison
```

Python 3.11+. `make setup` checks the interpreter version first, because on Python 3.10 `pip`
backtracks through the dev extras for several minutes before failing with an unhelpful message.
It installs `[dev]` only, so use the `pip` line above when you also want the notebooks and stats.
No `make` (e.g. on Windows)? Nothing is missing: every command in this README runs Python directly.

PDF OCR fallback uses `pytesseract`, which needs the Tesseract binary installed locally.

### Reproducing the paper's numbers

This repository ships the code, the gazetteer and `results/reports/`, but **not** the gold
annotations, frozen inputs or generations — they are withheld from the public release (§4.5).
Those are supplied separately as `reproduction-data.zip`; unpack it over this directory and the
offline checks in [REPRODUCE.md](REPRODUCE.md) will reproduce the reported scores and audits
without an API key. Without it, only `--compare-only` has anything to read.

## Run the whole pipeline in one command

Instead of chaining the six verbs below by hand, run the entire flow end to end:

```bash
python run_all_setups.py                       # all three setups, then the three-way comparison
python run_all_setups.py --setups 1            # a single setup: download → … → eval
python run_all_setups.py --start eval           # just re-score existing generations (fully offline)
python run_all_setups.py --compare-only         # (re)build the cross-setup comparison, no run
python run_all_setups.py --cross-generator-only # Gemini vs DeepSeek across S1/S2/S3, offline
exdeval run --setup 2 --start generate --stop eval --allow-generate # regenerate from frozen inputs
```

`--setups` picks which setups to run (default all three); `--start` / `--stop` select an inclusive slice
of `download, extract, distil, freeze, generate, eval`. The model stages (`distil`, `generate`) need
`GEMINI_API_KEY` in `.env`; `--cross-generator-only` scores generations that are already on disk, so it
stays offline, but producing DeepSeek generations in the first place needs `DEEPSEEK_API_KEY` too. `freeze` is the leak-gate: if any brief still contains a gold answer name,
the run aborts before generation. **The gated stages (`freeze`, `generate`) are refused unless you pass
`--allow-generate`** — freeze mutates frozen inputs and generation spends real API calls, so offline slices (`--start eval`,
`--compare-only`, `--cross-generator-only`, `exdeval verify`) stay safe by default. See
[`REPRODUCE.md`](REPRODUCE.md).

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

The **contamination probe** (an added robustness check) tests memorisation: closed-book generation from
title/venue only, scored with the same matcher, flagging papers whose design the model may have seen
in pre-training. Running it with `--allow-run` writes `results/reports/contamination_probe.json`.
The final study ran this probe in an isolated repeat directory. It flagged 9/50 papers at
mean F1 ≥ .5; the report and the complete Phase-1/Phase-2 comparison live under
`runs/phase2/results/reports/`. A flag is evidence consistent with paper-identity recall or
strong title cues, not proof that a paper occurred in training.

## Notebooks (demo walkthroughs)

Two kinds, deliberately kept apart:

- **Walkthroughs** — [`notebooks/demo/`](notebooks/demo/) — the three per-setup notebooks that explain
  the leak gate and the published results. Their cells run offline, but they need the private
  `reproduction-data.zip` overlaid because they read annotations, sections, generations and reports.
- **Runners** — `notebooks/00_run_all_setups.ipynb` through `03_setup3_run.ipynb` — these perform an
  actual pipeline run against your own corpus config, with the paid stages refused by default.

Companion doc:
[`docs/notebooks_workflow_and_principles.md`](docs/notebooks_workflow_and_principles.md).

## Dashboard

An optional Streamlit app that renders the findings from the tracked reports in `results/reports/` —
no API key, no corpus, no gold data:

```bash
pip install -e ".[dashboard]"
streamlit run dashboard/streamlit_app.py     # opens at http://localhost:8501
```

Tabs cover the context effect, the significance tests, the Gemini-vs-DeepSeek comparison, the
leak-gate audit, and a per-paper explorer. Everything it shows is reproducible from the CLI.
See [`dashboard/README.md`](dashboard/README.md).

## Repository layout

```text
ARCHITECTURE.md        system design: components, leakage defence, gating, decisions
CODE_ARCHIVE.md        one-page orientation: description, installation, dependency versions
REPRODUCE.md           guide: setup, offline reproduction, notebooks, gated full run
config.yaml            single source of truth for a run (models, paths, prompts)
run_all_setups.py      all-setups orchestrator + three-way comparison
corpus_papers_list.md  the 50-paper corpus list (single source of truth)
src/exdeval/           the package: corpus/ extract/ scrub/ generate/ eval/ contamination/
scripts/               load_corpus.py · build_manifest.py · place_pdfs.py · build_lexicons.py
data/                  per-user, git-ignored: papers/ sections/ annotations/ inputs/ generations/
data/lexicons/         tracked guard vocabulary: datasets/metrics/baselines + aliases.csv
results/reports/       tracked headline artifacts: metrics, comparison, strip reports
notebooks/             own-corpus runners; demo/ holds the per-setup walkthroughs + diagrams
dashboard/             optional Streamlit view over results/reports/ (no key, no corpus)
runs/                  phase configs, the cross-generator replication protocol and its analysis
tests/                 128 offline tests, model clients mocked
docs/                  see the index below
examples/              corpus-list + gold-annotation templates for bring-your-own-corpus
```

Full annotated tree (per phase): [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md).

**Docs index:** [`docs/leakage_methodology.md`](docs/leakage_methodology.md) (why the defence is
built this way) · [`docs/annotation_guide.md`](docs/annotation_guide.md) (how to produce gold) ·
[`docs/runbook_generation.md`](docs/runbook_generation.md) (operational notes for gated runs) ·
[`REPRODUCE.md`](REPRODUCE.md) (tested reproduction commands).

## Configuration

`config.yaml` is the single source of truth for a run (models, paths, temperature, prompt version).
API keys come from `.env` only (names listed in `.env.example`); `.env` is git-ignored.

## Tests

```bash
pytest                                  # model clients mocked — no network, no key
ruff check . && black --check .
```

With `make` available, `make test` and `make lint` run exactly the same commands.

## Status

All three setups run end to end and are scored, with a
three-way comparison (`results/reports/setup1_vs_setup2_vs_setup3.json`). A second isolated full
run and the contamination probe are complete under `runs/phase2/`; the original frozen run is
preserved under `runs/phase1/` for direct comparison.

## License

MIT — see [`LICENSE`](LICENSE).
