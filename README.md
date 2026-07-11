# Riyou-Nexus — `llm-experiment-design-eval`

> **Can AI design experiments that are rigorous enough to be trusted by humans?**
> CS5917 — MSc Project in Artificial Intelligence, University of Aberdeen
> Author: Deepak Angom Chingangbam (52535318) · Supervisor: Dr Wei Zhao

A benchmark that measures whether an LLM can design experiments a human researcher would trust.
This repository currently implements **Phase 0 (scaffold)** and **Phase 2 (Setup 1: idea-only)**.

## Setup 1 in one breath

An LLM reads a **distilled idea** of a paper (problem + proposed approach, with every evaluation
specific removed) and proposes an experimental design — `datasets`, `baselines`, `metrics`, and
`significance_tests` — in a fixed JSON schema. That prediction is later compared against the human
authors' real design (the sealed *gold* annotation).

**The single most important property: the answer must never leak into the input.** DeepSeek distils
the idea (convenience, not trusted); a *deterministic* guard then strips any specific that survived.
The rules are the contract; the model is not.

## Pipeline

```
corpus_papers_list.md ──┐
data/annotations/{stem}.json (gold filenames) ──┘ → data/manifest.csv  (paper_id, anthology_id, stem, title, url)
   │  download        corpus/download.py     → data/papers/{stem}.pdf      (git-ignored)
   │  extract         extract/sections.py    → data/sections/{stem}.json   (4 sections + sealed experimental)
   │  distil          scrub/distil.py        → draft idea brief            (DeepSeek, reduce-only)
   │  guard           scrub/guard.py         → cleaned brief + removed terms
   │  verify + freeze cli verify             → data/inputs/setup1/{stem}.txt (human gate, committed)
   │  generate        generate/run.py        → data/generations/setup1/{stem}.json (Gemini, temp 0)
   ▼
compared at the end against gold in data/annotations/{stem}.json  (eval lands in a later phase)
```

**Naming convention.** Every artifact is named `{stem}.{ext}`, where the **stem is the gold annotation
filename minus `.json`** (e.g. `38_SAPGraph_Structure-aware_Extractive_Summarization_for_Scientific`).
The **join key is the integer serial** (digits before the first underscore = the corpus `paper_id`).
`anthology_id` lives only *inside* each JSON record (it still derives the PDF URL); never in a filename.
`data/manifest.csv` is the join table — rebuild it with `python scripts/build_manifest.py`.

The **experimental section is gold-only** — extracted and sealed, never read or passed to any model.

## Bring your own corpus

This repo ships **code, config, lexicons, and headline reports — not PDFs or gold answers.** Each user
supplies their own paper list and annotations; everything under `data/` (except `data/lexicons/`) is
git-ignored, so the repo is safe to share as-is. Full walkthrough:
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
cp .env.example .env # then fill in DEEPSEEK_API_KEY and GEMINI_API_KEY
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
exdeval verify   --setup 1       # show strip-diff per paper; freeze the inputs with --freeze
exdeval generate --setup 1       # frozen briefs → data/generations/setup1/ (Gemini, temp 0)
exdeval eval     --setup 1       # score generations vs gold → results/reports/setup1_metrics.json
exdeval run      --setup 1       # all of the above, in order
```

## Configuration

`config.yaml` is the single source of truth for a run (models, paths, temperature, prompt version).
API keys come from `.env` only (names listed in `.env.example`); `.env` is git-ignored.

## Tests

```bash
make test            # pytest, model clients mocked — no network
make lint            # ruff + black --check
```

## Status

See `docs/IMPLEMENTATION_CHECKLIST.md`. All three setups now run end to end and are scored, with a
three-way comparison (`results/reports/setup1_vs_setup2_vs_setup3.json`). Human evaluation,
the contamination probe, and statistics are the remaining later phases.
