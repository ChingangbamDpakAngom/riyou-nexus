# Progress Tracker — llm-experiment-design-eval

**Project:** Can AI Design Experiments That Are Rigorous Enough to Be Trusted by Humans?
**Author:** Deepak Angom Chingangbam (52535318) · **Supervisor:** Dr Wei Zhao · **Course:** CS5917
**Status legend:** ☐ todo · ◐ in progress · ☑ done · ⊘ blocked/gated

---

## Milestones & deadlines (17:00 UTC+1)

| Date | Milestone | Status |
|------|-----------|--------|
| 19 Jun 2026 | Project plan (formative) | ☑ |
| 26 Jun 2026 | Ethical check | ☑ |
| ~6 Jul 2026 | Annotation reliability week — settle significance-test scope with Dr Zhao before this | ◐ |
| w/c 20 Jul | First automatic results | ☑ **ahead** — 50 Setup 1 designs scored: datasets F1 0.283 · metrics F1 0.286 · baselines F1 0.175 (`results/reports/setup1_metrics.json`) |
| w/c 27 Jul | Human eval + reliability complete | ☐ |
| **21 Aug 2026** | **Full submission** (report, source, abstract, code printout, thesis PDF) | ☐ |

---

## Phase 0 — Scaffold

- ☑ Repo, `pyproject.toml` (installable, pinned deps), `.gitignore`, `.env.example`
- ☑ `config.yaml` + `config.py` loader
- ☑ `schemas.py` (Item, ExperimentalDesign, PaperRecord, GenerationRecord)
- ☑ `cli.py` skeleton + `Makefile`
- ☑ `pytest` harness with mocked model clients

## Phase 1 — Corpus & ground truth

- ☑ `corpus_papers_list.md` (single source of truth)
- ☑ Gold annotations — datasets, baselines, metrics (50 papers)
- ⊘ Gold annotations — `significance_tests` (backfill; gated on schedule)
- ☑ `download.py` (parse dotted anthology IDs → fetch PDFs)
- ☑ `sections.py` (pdfplumber + OCR fallback → 4 sections)

## Phase 2 — Setup 1 (idea-only) — CURRENT BUILD

- ☑ `distil.py` (DeepSeek: abstract+intro → idea brief)
- ☑ `guard.py` + `gazetteer.py` (deterministic strip)
- ☑ `test_guard.py` (no gold term / result number survives)
- ☑ Distil all 50 → draft briefs *(DeepSeek; guard stripped 11 terms)*
- ☑ Human verify + freeze briefs → `data/inputs/setup1/` *(verify leak-gate vs gold = 0 residual leaks; frozen)*
- ☑ `generate/run.py` + `client.py` (Gemini, temp 0, cache, validate)
- ☑ **Generate 50 → `data/generations/setup1/`** (Gemini; 50/50 schema-valid, citations empty, sig-tests
  empty). Raw gold-recall: datasets 31% · metrics 45% · baselines 18%; 48/50 papers ≥1 overlap.
- ☑ `02_setup1_end_to_end.ipynb` supervisor demo *(one paper end to end from committed artifacts: sealed sections → strip-diff → prompt → prediction vs gold → P/R/F1; runs clean offline)*

## Phase 3 — Setups 2 & 3

- ☑ Generalise to `run_setup(setup, ...)`; methodology input + prompt (Setup 2)
- ☑ Methodology extraction hardened (0/50 empty); distil + leak-gated freeze of 50 Setup 2 method briefs
- ☐ Generate 50 → `data/generations/setup2/` *(live run — needs GEMINI_API_KEY)*
- ☑ Related-work extraction hardened (related_work empty 18→5; subsections now inherit their parent
  section, so `2.1`/`2.2` under "Related Work" stay related_work). The remaining 5 papers fold related
  work into the introduction (no separate section).
- ☐ Setup 3: distil spec (related_work) + `setup3.v1` prompt + generate *(reuses `run_setup`)*

## Phase 4 — Automatic evaluation

- ☑ Name-set matching: exact → alias table → guarded fuzzy, suffix-preserving, each gold item matched once (`eval/matching.py`)
- ☑ Per-category Precision / Recall / F1, micro + macro (`eval/metrics.py`, `exdeval eval`)
- ☑ **First results table (Setup 1, 50 papers):** datasets F1 0.283 (P .280/R .286) · metrics F1 0.286
  (P .236/R .362) · baselines F1 0.175 (P .229/R .141) → `results/reports/setup1_metrics.json`
- ☐ Setup 2 / 3 results (after their generations)

## Phase 5 — Human eval, contamination & statistics (later)

- ☐ Source-blind 1–5 rubric (5 dimensions)
- ☐ Intra-annotator test–retest + supervisor subset → Cohen's κ, ICC
- ☐ Memorisation probe + post-cutoff held-out re-run
- ☐ Wilcoxon / sign test, bootstrap CIs, auto-vs-human correlation

---

## Decisions log

| # | Decision | Status |
|---|----------|--------|
| 1 | Schema = 4 categories; `significance_tests` present but empty until backfilled | ☑ locked |
| 2 | List items are objects keyed on `name`; `citation`/`details` metadata, not scored | ☑ locked |
| 3 | Metadata + `anthology_id` attached by pipeline; model emits `experimental_design` only | ☑ locked |
| 4 | Setup 1 input = abstract + intro, distilled to a short brief (per supervisor: "brief idea/summary") | ☑ locked |
| 5 | Leakage handling = distil-then-guard, then human verify + freeze | ☑ locked |
| 6 | Guard strips from the input text (gazetteer + regex); never reads gold | ☑ locked |
| 7 | ~~DeepSeek distils, Gemini generates~~ → **Single-LLM: Gemini both distils and generates** (separate stateless temp-0 calls; brief frozen+guarded+leak-gated between them). Revised per user for a clean one-provider run; see `docs/leakage_methodology.md`. | ☑ revised |
| 8 | Generation deterministic (temp 0), content-hash cached | ☑ locked |
| 9 | Three setups isolated; only input sections + prompt differ | ☑ locked |
| 10 | `corpus_papers_list.md` = single source of truth for paper IDs/URLs | ☑ locked |

## Open / supervisor-gated

| Item | For | Notes |
|------|-----|-------|
| Significance tests as scored 4th category | Dr Zhao | Annotation not yet done; affects whether eval is 3- or 4-category |
| Novelty pool (alternative-valid designs from 1–2 related papers) | Dr Zhao | Doubles annotation load; biggest schedule risk; first to cut |
| Post-cutoff held-out set size | Dr Zhao | Need Gemini cutoff date; ~10–15 papers from 2025 venues suggested |
| Inter-annotator rating by supervisor | Dr Zhao | Added in plan v2; note vs. sole-annotator framing on ethics form |
