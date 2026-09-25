# Reproducing the results

This is the single guide for building the project and reproducing every number in the paper. All
the checks below run **offline** — no model is called, no API key is needed, and nothing is billed.
Commands use [`uv`](https://docs.astral.sh/uv/); a plain `pip`/`venv` fallback is noted where it
differs.

## What you need on disk

Two archives ship with the project, and the offline checks need **both**:

1. `riyou-nexus-code.zip` — the code, tests, gazetteer and the shipped `results/reports/`.
2. `reproduction-data.zip` — the gold annotations, extracted sections and frozen inputs the
   scoring/audit commands read. These are withheld from the public release and available on
   request.

Unpack the code archive, then unpack the data archive **over it, into the same parent directory**,
so both merge into one `riyou-nexus/` folder. (Both zips share a `riyou-nexus/` top level, so
extract them into the folder that *contains* `riyou-nexus/`, not inside it.) Without the data
archive, only `pytest` and `--compare-only` work; everything else has nothing to score.

## 1 · Set up the environment (once)

Run these from the folder containing `pyproject.toml`.

```bash
uv venv --python 3.11          # create an isolated .venv (Python 3.11+)
uv pip install -e ".[dev,notebook,analysis]"   # install the package + test, notebook and stats deps
```

What the three extras are for: `dev` = the test suite (pytest); `notebook` = Jupyter + plotting for
the notebook route below; `analysis` = NumPy/SciPy for the offline Gemini-vs-DeepSeek statistics.

Then confirm the install:

```bash
uv run pytest                  # 128 offline tests — proves the archive is self-contained
```

Expect **128 passed**. `uv run <cmd>` runs a command inside the project's `.venv` without a manual
activate step; use it in front of every command below.

> **pip/venv fallback (no uv):** `python -m venv .venv`, then activate it
> (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on macOS/Linux), then
> `pip install -e ".[dev,notebook,analysis]"`. With the venv activated you can drop the `uv run`
> prefix and call `pytest`, `exdeval …`, etc. directly.
>
> `make: command not found` on Windows is expected and harmless — `make` is only a convenience
> wrapper (`make test` → `pytest`, `make lint` → `ruff check .`).

## 2 · Reproduce the numbers (offline, no key)

Each command re-derives a specific result in the paper from the committed inputs. Run them for
setups 1, 2 and 3 (swap the `--setup` number).

```bash
uv run exdeval strip-report --setup 1
```
Recomputes the **leak-gate audit** (Chapter 3, Table 1): how many answer terms the guard stripped
and how many residual leaks remain. Prints `50 papers · 9 terms removed · 0 with residual
leak-gate flags` for setup 1 — this is the project's core contribution, reproduced live.

```bash
uv run exdeval eval --setup 1
```
Scores the model's predicted design against the gold answers and prints **precision / recall / F1**
per category (datasets, baselines, metrics) — the Chapter 5 numbers. Setup 1 gives datasets .280,
baselines .162, metrics .270.

```bash
uv run exdeval verify --setup 2      # setups 2 and 3 only
```
Leak-checks the **draft briefs** still on disk for setups 2 and 3. (Setup 1's drafts were consumed
when its inputs were frozen; use its `strip-report` above instead.)

```bash
uv run python run_all_setups.py --compare-only
```
Rebuilds the three-way **S1 vs S2 vs S3** comparison table from the existing per-setup scores. No
run, no key.

```bash
uv run python run_all_setups.py --cross-generator-only
```
Rebuilds the preregistered **Gemini vs DeepSeek** comparison (RQ4) from the frozen outputs of both
models. Prints the nine paired differences and the nine model-by-context interaction tests —
`4/9 paired differences survive Holm`, `0/9 interactions survive Holm`.

> `--compare-only` refreshes the report's `generated_at` timestamp, so run these in a **disposable
> extraction** if the shipped report bytes must stay pristine; otherwise just re-extract
> `results/reports/` from the code archive afterwards.

## 3 · The notebook route (no CLI)

If you would rather not use the command line, everything above has a notebook equivalent. Launch
Jupyter and open the `notebooks/` folder:

```bash
uv run jupyter lab notebooks/
```

| Notebook | What it does | Key needed |
|---|---|---|
| `demo/01_setup1_idea_only.ipynb` | Walks **Setup 1** end to end for one paper, against the committed run | no |
| `demo/02_setup2_detailed_methods.ipynb` | Same for **Setup 2** (full methodology, guard-only) | no |
| `demo/03_setup3_related_work.ipynb` | Same for **Setup 3** (related work, guard-only) | no |
| `00_run_all_setups.ipynb` | *Performs* a pipeline run stage by stage on **your own** corpus | yes, for paid stages |

The three `demo/` notebooks are the reproduction route: they **display the committed run and
recompute nothing**, so they are fully offline and need no key — just "Run All". (They read the
gold/inputs from `reproduction-data.zip`, so make sure it is unpacked first.) Notebook `00`
actually executes the pipeline; on the scored corpus it blocks the model/mutating stages
(`distil`, `freeze`, `generate`) by design, and on a separate own-corpus config those stages stay
off until you set `ALLOW_DISTIL`/`ALLOW_GENERATE` to true, so "Run All" can never silently spend
API calls.

## 4 · Optional: regenerate from the frozen inputs (paid)

Everything above reuses the generations behind the reported scores, so it costs nothing. To request
**new** model outputs from the same frozen inputs — the only stage that spends API calls — set a
`GEMINI_API_KEY` in `.env` and start at `generate`:

```bash
uv run python run_all_setups.py --setups 1,2,3 --start generate --stop eval --allow-generate
```

`--allow-generate` is mandatory: without it the pipeline refuses to run `generate` (and `freeze`),
because those stages spend real API calls and overwrite the frozen experimental record. Do **not**
start at `freeze` when reproducing the paper — that rebuilds inputs from draft briefs, and setup 1's
drafts were consumed during the original freeze. For a brand-new corpus, follow
[`docs/bring_your_own_corpus.md`](docs/bring_your_own_corpus.md) in a separate code-only extraction
and do not overlay `reproduction-data.zip`.

The isolated Gemini repeat used by the paper is already complete under `runs/phase2/`; you do not
need to re-run it. Its comparison and probe findings are in
`runs/phase2/results/reports/README_FINDINGS.md`.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ModuleNotFoundError: run_all_setups` on `pytest` | Fixed in `pyproject.toml` (`pythonpath = ["."]`). If you still see it, run `uv run python -m pytest`. |
| `REFUSING to generate without --allow-generate` | Working as designed — the leak-gate guard. Add `--allow-generate` only for a deliberate paid run. |
| `no prepared inputs` / `no draft briefs` | `reproduction-data.zip` was not unpacked over this folder. Extract it into the **parent** directory so it merges into `riyou-nexus/`. |
| `No module named exdeval.__main__` | Use `exdeval eval`, not `python -m exdeval eval`. (`python -m exdeval.cli eval` also works.) |
| `jupyter: command not found` | Install with the `notebook` extra: `uv pip install -e ".[dev,notebook,analysis]"`. |
| `make: command not found` | Expected on Windows; `make` is optional. Use the plain commands above. |
| `unsupported model '…'` | Use a supported `gemini-*` or `deepseek-*` model identifier. |

## What each artefact proves

A per-paper score of all zeros is usually **real, not broken**. Scoring is per category, so a name
proposed under the wrong heading counts as a false positive there and a false negative where it
belonged. Setup 2 of the running example does exactly this — the model files evaluation metrics
under `baselines`. That is a finding about the model, not a defect in the scorer.
