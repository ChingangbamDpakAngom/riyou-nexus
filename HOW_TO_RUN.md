# How to run the pipeline

One script does everything: **`run_all_setups.py`**. Setups are 1 = idea-only, 2 = detailed methods,
3 = related work.

| Command | What it runs |
|---------|--------------|
| `python run_all_setups.py --setups N` | one setup, end to end |
| `python run_all_setups.py` | all three setups, then a three-way comparison |

(For a bare single-setup run you can also use the installed console command `exdeval run --setup N`.)

## Safe by default (no cost, nothing changes)

The stages that **spend API calls and re-freeze inputs** (`freeze`, `generate`) are **off unless you
pass `--allow-generate`**. Without that flag, a full run is politely refused. So a reviewer can safely
inspect results without risk of triggering a paid run.

**Recommended for checking the work (offline, free):**

```bash
# Re-score an existing setup and print Precision / Recall / F1
python run_all_setups.py --setups 1 --start eval
python run_all_setups.py --setups 2 --start eval
python run_all_setups.py --setups 3 --start eval

# See the leakage guard + leak-gate for a setup (the core contribution)
python -m exdeval.cli verify --setup 1
python -m exdeval.cli verify --setup 2
python -m exdeval.cli verify --setup 3

# Rebuild the cross-setup comparison from existing scores (no run)
python run_all_setups.py --compare-only
```

## Full reproduction (costs real API calls — Setups 2 & 3 are supervisor-gated)

Only after sign-off, and only when you intend to spend calls, add `--allow-generate`:

```bash
# One setup, from frozen inputs through generation and scoring
python run_all_setups.py --setups 2 --start freeze --stop eval --allow-generate

# Everything: freeze -> generate -> eval for all setups, then the comparison
python run_all_setups.py --setups 2,3 --start freeze --stop eval --allow-generate
```

Notes:
- `GEMINI_API_KEY` must be set in `.env` for `distil` (Setup 1) and `generate`. Offline slices
  (`--start eval`, `verify`, `--compare-only`) need no key.
- `--start` / `--stop` pick a slice of `download → extract → distil → freeze → generate → eval`.
- The three-way comparison is written to `results/reports/setup1_vs_setup2_vs_setup3.json`.
