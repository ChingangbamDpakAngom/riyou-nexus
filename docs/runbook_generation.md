# Runbook — generating Setup 1 designs (Gemini)

The whole unblock. Gemini has **never been called** — the client shape, model string, and JSON-schema
handling are untested against the live API. Do the steps in order; do not batch before one real call
is inspected. (Costs are cents.)

## 0. Add the key (one-time)
Put `GEMINI_API_KEY=...` in `.env` (already git-ignored). Confirm it loads without printing it:
```bash
python -c "from exdeval.config import load_config; c=load_config('config.yaml'); k=c.gemini_api_key(); print('gemini key len', len(k)); print('generator', c.models.generator)"
```
If `generator` is wrong or the model 404s later, the only file to change is `config.yaml` → `models.generator`.

## 1. ONE real generation, then inspect (the risk surfaces here)
This is where a wrong SDK import or model string shows up.
```bash
PYTHONIOENCODING=utf-8 python - <<'PY'
import json
from exdeval.config import load_config
from exdeval.paths import stem_for
from exdeval.generate.run import run_setup
c = load_config('config.yaml')
stem = stem_for(1, config=c)               # BRIO (Setup 1)
rec = run_setup(1, stem, config=c)          # real Gemini call (build_generator)
print(json.dumps(rec.model_dump()['experimental_design'], indent=2)[:1500])
print("provenance:", rec.provenance)
PY
```
Inspect the printed design: valid JSON, sensible datasets/baselines/metrics, **all citations empty**,
`significance_tests == []`, provenance has `setup=1`, `generator_model`, `input_hash`. If the call
errors, fix the model string / SDK usage in `generate/client.py::GeminiClient` before going further.

## 2. Cache no-op check (proves determinism)
Re-run the same snippet — it must print `skip ... (cache hit, unchanged)` and not call the API again.

## 3. Batch all 50 (Setup 1)
```bash
PYTHONIOENCODING=utf-8 exdeval generate --setup 1 2>&1 | grep -vE "httpx" | tail -5
```
Writes `data/generations/setup1/{stem}.json` (50). Re-running is a no-op (content-hash cache).

## 4. Audit the 50 generations
```bash
PYTHONIOENCODING=utf-8 python - <<'PY'
import json
from exdeval.config import load_config
c = load_config('config.yaml')
gens = sorted((c.paths.generations/'setup1').glob('*.json'))
bad=[]
for f in gens:
    d=json.loads(f.read_text(encoding='utf-8')); ed=d['experimental_design']
    n=sum(len(ed[k]) for k in ('datasets','baselines','metrics'))
    cit=any(i['citation'] for k in ('datasets','baselines','metrics') for i in ed[k])
    if n==0 or cit: bad.append((f.stem, n, cit))
print(f"generations: {len(gens)}/50 | empty-or-cited: {bad or 'none'}")
PY
```

## 5. Present the results
`notebooks/01_setup1_idea_only.ipynb` (and the per-setup `02_`/`03_` notebooks) read the committed
artifacts and present one paper end to end — sealed sections → guard strip-diff → prompt → prediction
beside the sealed gold → P/R/F1. Run
`Restart & Run All` after `data/generations/setup1/{stem}.json` and the metrics report exist. That
turns the demo from plumbing into **a finding: a real model design beside the sealed gold.**

## 6. Commit + push
```bash
git add data/generations/setup1 && git commit -m "Generate 50 Setup 1 designs (Gemini)" && git push
```

## Demo guidance (per supervisor)
- Lead with the **leak-gate working on real data** (see `leakage_methodology.md`) + the sealed
  experimental section + 27 offline tests.
- Show **Setup 1: 50 real designs next to gold.** Do **not** generate Setup 2 for the demo —
  one setup with real predictions beats two with none.
- Setup 2 inputs are frozen and clean; its generation waits until Setup 1 is end-to-end clean.
