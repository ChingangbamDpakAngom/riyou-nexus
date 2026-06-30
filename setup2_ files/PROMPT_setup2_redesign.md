# Claude Code — Redesign Setup 2: full methodology, guard-only (no distillation)

**Target:** `exdeval` package + `data/inputs/setup2/` + `data/generations/setup2/` + reports.
**Why:** The project plan defines the conditions as summary → **detailed methods** → related work. The current Setup 2 build *summarised* the methodology, which makes it the same information class as Setup 1 (both summaries) and collapses the variable H1 depends on. Setup 2 must be the **full, detailed methodology with only the answer-specifics stripped — never summarised.**

---

## ⚠️ GATE — read before running

This spec assumes Dr Zhao confirms the three defaults below. **Building and freezing inputs and producing the strip report are safe prep** (they inform the conversation). **Do NOT run `generate --setup 2` until the gate clears.**

- **Default A — granularity:** "detailed methods" = the **full methodology section**, guarded only (strip names + result numbers), **not** summarised.
- **Default B — stripping stance:** datasets, metrics, and result numbers stripped aggressively; **baseline names: conservative over-strip** (when a token is ambiguously a baseline vs a method component, strip it — a leaked baseline is a direct answer leak). Generic method vocabulary (architecture, losses, training) is never touched.
- **Default C — composition:** **method-only** (the methodology alone), not idea-brief + methodology. *If Dr Zhao chooses the superset, the only change is that `build_input(setup=2)` prepends the frozen Setup 1 brief before the guarded methodology — note it inline and stop for confirmation.*

---

## The design — deliberate asymmetry

The two pipelines differ on purpose; the difference is the independent variable.

```
Setup 1 (idea-only):     methodology? NO. → abstract+intro → DISTIL → guard → freeze   (reduced to a brief)
Setup 2 (detailed):      full methodology → (no distil)    → guard → freeze            (full text, names redacted)
```

**Setup 2 must not call the distiller.** The LLM-rewrite step that defines Setup 1's reduction is exactly what Setup 2 omits. This also makes Setup 2 *cleaner* against contamination: its input is the authors' own methodology text minus answers — deterministically stripped, never paraphrased by a model. Keep Setup 1 untouched.

---

## Hard rules

1. **No distillation for Setup 2.** Route `build_input(setup=2)` to: load full `methodology` section → apply guard → return. No summarise call.
2. **Provenance must reflect it.** Setup 2 generation records set `distiller_model: null` (or `"none (guard-only)"`) and an input note `"full methodology, guarded"`. This distinguishes Setup 2 records from Setup 1 and must be honest.
3. **Experimental section stays sealed** (already true) — Setup 2 input is the methodology section only, never the experimental section.
4. **Prompt version bump.** The Setup 2 prompt's meaning changed, so create `prompts/setup2.v2.txt` (model is told it receives the *detailed methodology with specifics redacted* and must propose the design). Archive v1. Provenance records `prompt_version: setup2.v2`.
5. **Leak-gate is not a rubber stamp.** Over the longer text the gate will flag more terms — expected. Emit a per-paper strip report and **require human review before generation** (see step 5).
6. **Generation is gated** (banner above). Inputs/freeze/strip-report are safe to produce; `generate --setup 2` is not, until confirmed.
7. Deterministic generation (temp 0), JSON schema-constrained, content-hash cached, one retry on malformed JSON.

---

## Steps

1. **Archive the current summaries — do not delete silently.** Move `data/inputs/setup2/*.txt` → `data/inputs/_archive/setup2_summary/`. Record in the commit message that these were the (incorrect) summary briefs.

2. **Switch the Setup 2 input builder.** In the `SETUP_DISTIL` / `build_input` seam, set Setup 2 to *no distil*: `build_input(setup=2, stem)` = `guard.strip( sections[stem].methodology )`. Keep Setup 1's path exactly as is.

3. **Confirm guard behaviour over full method.** The guard strips named entities (datasets/baselines/metrics) and result numbers; it must leave generic method language intact. Verify on one paper that the redacted methodology still reads as a coherent method (architecture, training, mechanism survive; only names/numbers gone). Apply Default B stripping stance for baselines.

4. **Re-freeze.** Run `verify --freeze --setup 2`. The leak-gate cross-checks each guarded methodology against gold and refuses to freeze on any residual leak. New terms surfaced over the longer text get added to the lexicons (as in the earlier run). Output frozen files → `data/inputs/setup2/{stem}.txt`.

5. **Strip report + human gate.** Emit `results/reports/setup2_strip_report.csv` (per paper: removed terms, counts, any leak-gate flags). **Stop here and have a human read ≥5 papers' reports and one full redacted methodology** to confirm the guard neither under-strips (a name survives) nor mangles the method into nonsense. This is the real safeguard for the larger surface.

6. **[GATED] Generate.** Only after Dr Zhao confirms A/B/C: `generate --setup 2` → `data/generations/setup2/{stem}.json` (Gemini, temp 0, JSON schema, cached; provenance per rule 2). Validate 50/50 schema-valid, citations empty, sig-tests empty.

7. **Evaluate.** `eval --setup 2` → `results/reports/setup2_metrics.json` (per-category P/R/F1, micro + macro).

8. **The comparison — the research-question payoff.** Add `eval/compare.py` (or extend it) to produce `results/reports/setup1_vs_setup2.json`: per-category Precision/Recall/F1 for both setups side by side, plus the deltas. This is the artifact that answers "does more context help?".

---

## Tests to add / update

- `test_run`: assert `run_setup(2)` produces a record with **no distiller** in provenance and an input longer than the Setup 1 brief for the same paper (proves no summarisation).
- `test_guard`: assert a planted baseline/dataset/metric name and result number are stripped from a full-methodology fixture, while generic method sentences survive intact.
- Keep all existing tests green; no network.

## Definition of done

- [ ] Old summary briefs archived (not deleted); Setup 1 untouched.
- [ ] `build_input(setup=2)` = full methodology → guard, **no distil**; provenance shows `distiller: none`.
- [ ] `prompts/setup2.v2.txt` written; v1 archived; provenance records v2.
- [ ] `verify --freeze --setup 2` → 50 frozen full-method inputs, 0 residual leaks.
- [ ] `results/reports/setup2_strip_report.csv` produced and human-reviewed on ≥5 papers.
- [ ] **[after gate]** 50 Setup 2 generations, schema-valid, provenance-correct.
- [ ] `results/reports/setup2_metrics.json` and `results/reports/setup1_vs_setup2.json` produced.
- [ ] Tests updated and green.

## Note for the record
Frame this to the supervisor as a discovered fidelity gap, not a defect: the build summarised the method, the plan calls for detailed methods, so Setup 2 is rebuilt as the full methodology with only answer-specifics stripped. The asymmetry with Setup 1 (which does distil) is intentional and is what makes H1 testable.
