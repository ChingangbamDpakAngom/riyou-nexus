# Code Archive — Description, Installation, and Dependencies

This document accompanies the source archive for the riyou-nexus project
*Can AI Design Experiments We Can Trust? A Leakage-Safe Benchmark for LLM Experimental
Design*. It gives the one-page orientation a new user needs to build and run the code,
and records the dependency versions used for the final clean-room validation.

## 1. What the archive contains

`exdeval` (package `riyou-nexus`) is a leakage-guarded benchmark that asks whether a
large language model can design the experiments — datasets, baselines, and metrics — a
human researcher would actually trust. One model reads a leakage-safe slice of each
paper under three context conditions (idea only, full methodology, related work) and
proposes an experimental design in a fixed JSON schema; that design is scored against
the paper authors' real, hand-annotated design by name-set Precision/Recall/F1. The
defining property is that the answer — the paper's experimental section — is sealed at
extraction and never reaches the model.

The archive ships **code, configuration, guard lexicons, prompts, and the headline
result reports**. It deliberately does **not** ship paper PDFs or gold annotations:
those are per-user data, and the gold annotations in particular are the answer key.
Everything under `data/` except `data/lexicons/` is git-ignored, so the archive is safe
to distribute as-is; a user supplies their own corpus (see Section 4).

## 2. Requirements

- **Python 3.11 or newer** (developed and tested on Python 3.13).
- A **Gemini API key** (`GEMINI_API_KEY`), needed only for model stages; all
  scoring, auditing, and comparison run offline with no key.
- The **Tesseract binary**, needed only as an OCR fallback for scanned PDFs.

## 3. Installation

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux:       source .venv/bin/activate
pip install -e ".[dev,notebook]"
pytest                         # 128 offline tests, model clients mocked
ruff check .
black --check .
```

Copy `.env.example` to `.env` only if you intend to run paid model stages, then add
`GEMINI_API_KEY`. The offline reproduction and notebook walkthroughs need no key.

The editable install exposes two console commands, `exdeval` (the stage CLI) and
`exdeval-run` (the orchestrator). No compilation step is required.

## 4. Reproducing the reported numbers

The headline reports ship with the archive. To re-score every paper with **no API calls**,
first unzip the private `reproduction-data.zip` over the unpacked code archive. That
adds the gold annotations, extracted sections, frozen inputs, and cached generations used
by the paper. Then run:

```bash
python run_all_setups.py --setups 1 --start eval   # re-score Setup 1
python run_all_setups.py --setups 2 --start eval   # re-score Setup 2 (N=49)
python run_all_setups.py --setups 3 --start eval   # re-score Setup 3
python run_all_setups.py --compare-only            # rebuild the three-way comparison
python -m exdeval.cli strip-report --setup 1       # per-paper leak-gate audit (any setup)
```

These commands do not call a model or alter supplied inputs/generations, but they regenerate
reports; `--compare-only` also refreshes its `generated_at` timestamp. Use a disposable extraction
when the published report bytes must remain pristine.

The source archive alone remains safe for public distribution because it excludes that
answer-key material. For a new corpus, use a separate code-only extraction and do not overlay
`reproduction-data.zip`. Copy `config.yaml`, place every data path under an isolated directory,
then follow `docs/bring_your_own_corpus.md`. Freezing mutates the audited inputs and generation
spends API calls; both are refused unless `--allow-generate` is passed. Gold remains human-authored
under the protocol in `docs/annotation_guide.md`.

## 5. Dependency versions

Runtime and development dependencies, with the pinned range from `pyproject.toml` and
the version installed in the clean-room validation environment on 5 August 2026:

| Package | Pinned range | Resolved | Group |
|---|---|---|---|
| pydantic | `>=2.6,<3` | 2.13.4 | runtime |
| pyyaml | `>=6.0,<7` | 6.0.3 | runtime |
| python-dotenv | `>=1.0,<2` | 1.2.2 | runtime |
| pdfplumber | `>=0.11,<0.12` | 0.11.9 | runtime |
| pytesseract | `>=0.3.13,<0.4` | 0.3.13 | runtime |
| pillow | `>=10.0,<12` | 11.3.0 | runtime |
| httpx | `>=0.27,<0.29` | 0.28.1 | runtime |
| google-genai | `>=1.0,<2` | 1.75.0 | runtime |
| tenacity | `>=8.2,<10` | 9.1.4 | runtime |
| pytest | `>=8.0,<9` | 8.4.2 | dev |
| ruff | `>=0.5,<1` | 0.16.1 | dev |
| black | `>=24.0,<26` | 25.12.0 | dev |
| jupyterlab | `>=4.0,<5` | 4.6.3 | notebook |
| ipykernel | `>=6.29,<8` | 7.3.0 | notebook |
| nbformat | `>=5.10,<6` | 5.11.0 | notebook |
| nbconvert | `>=7.16,<8` | 7.17.1 | notebook |
| nbclient | `>=0.10,<0.12` | 0.11.0 | notebook |
| pandas | `>=2.2,<4` | 3.0.5 | notebook |
| matplotlib | `>=3.8,<4` | 3.11.1 | notebook |
| seaborn | `>=0.13,<0.14` | 0.13.2 | notebook |

The one non-Python dependency is the Tesseract OCR binary (used only for scanned PDFs).
All file paths in the archive are relative and resolved through a single module
(`src/exdeval/paths.py`), so the archive runs from any location without configuration.

## 6. Layout at a glance

```text
ARCHITECTURE.md        system design and rationale
REPRODUCE.md           guide: setup, offline reproduction, notebooks, gated full run
README.md              overview + pipeline diagram
config.yaml            single source of truth for a run
run_all_setups.py      all-setups orchestrator + three-way comparison
src/exdeval/           the package (corpus, extract, scrub, generate, eval, contamination)
scripts/               load_corpus.py, build_manifest.py, place_pdfs.py
data/lexicons/         tracked guard vocabulary
results/reports/       tracked headline artifacts (metrics, comparison, strip reports)
tests/                 128 offline tests
notebooks/             all-setups runner plus three per-setup walkthroughs
docs/                  methodology, annotation guide, project structure
```

The License is MIT (`LICENSE`).
