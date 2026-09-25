# Runbook — paid generation and regeneration

This page is only for an operator who deliberately wants new Gemini outputs. It is **not** needed
to reproduce the published scores, audits, or notebooks: those checks use the supplied generations
offline as documented in [`../REPRODUCE.md`](../REPRODUCE.md).

## Protect the published record

- Work in a disposable copy. Never regenerate inside the only extracted copy of the release.
- To regenerate from the paper's exact frozen inputs, combine the code and reproduction
  archives in that disposable copy.
- For a completely new corpus, start from a separate **code-only** extraction and do not overlay
  `reproduction-data.zip`. Follow [`bring_your_own_corpus.md`](bring_your_own_corpus.md).
- Freezing mutates the model inputs. Generation spends API calls and overwrites generation files.
  Both require the explicit `--allow-generate` opt-in.

## Check credentials without revealing them

Copy `.env.example` to `.env`, add `GEMINI_API_KEY`, and run:

```bash
python -c "from exdeval.config import load_config; c=load_config('config.yaml'); print('key configured:', bool(c.gemini_api_key())); print('generator:', c.models.generator)"
```

Do not print the key itself or commit `.env`.

## Regenerate from the published frozen inputs

The reproduction archive already contains the audited frozen inputs (50/49/50 papers). Start at
`generate`; do not start at `freeze`, because that would try to rebuild the experimental inputs:

```bash
# Pilot one condition first
python run_all_setups.py --setups 1 --start generate --stop eval --allow-generate

# Then all three conditions, if explicitly required
python run_all_setups.py --setups 1,2,3 --start generate --stop eval --allow-generate
```

These commands make real API calls, replace generation JSON in the disposable workspace, re-score,
and refresh the comparison report. Content-hash cache hits may avoid calls only when the input and
configured model match an existing cached request; never assume a run will be free.

## Run a new corpus

Prepare human gold, isolated data paths, guard lexicons, and an own-corpus config first. Once every
pre-flight step in the own-corpus guide passes, test the safety refusal:

```bash
python run_all_setups.py --config config.mycorpus.yaml --setups 1
```

Then opt in to one setup before scaling up:

```bash
python run_all_setups.py --config config.mycorpus.yaml --setups 1 --allow-generate
```

Setup 1 distillation and generation are paid model stages; Setups 2 and 3 use guard-only
distillation but still make paid generation calls. Inspect the frozen briefs, strip report, output
schema, citations, and per-paper scores before running the remaining setups.

## Offline checks after a paid run

```bash
python -m exdeval.cli strip-report --setup 1
python -m exdeval.cli verify --setup 2
python -m exdeval.cli verify --setup 3
python run_all_setups.py --compare-only
pytest
```

Pass `--config config.mycorpus.yaml` immediately after `exdeval` and to `run_all_setups.py` when
checking a new-corpus run. These checks do not call a model, although the report-producing commands
rewrite their report files in the current workspace.
