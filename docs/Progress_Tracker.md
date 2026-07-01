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
| w/c 20 Jul | First automatic results | ☑ **ahead** — 50 Setup 1 designs scored: datasets F1 0.283 · metrics F1 0.286 · baselines F1 0.175 (`results/reports/setup1_metrics.json`). ⚠ **Now stale after 2026-07-01 swap** — covers the old 50 incl. 5 papers no longer in corpus; the 5 swapped-in have no Setup 1 generation/gold yet. Re-run after their gold + generation. |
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

- ☑ `corpus_papers_list.md` (single source of truth) · **2026-07-01: 5 papers swapped** (see "Corpus swap" below)
- ◐ Gold annotations — datasets, baselines, metrics (45/50 real; **5 swapped papers have placeholder gold
  marked `PENDING_ANNOTATION`, empty `experimental_design` — must be human-annotated**)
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
- ◐ **Generate → `data/generations/setup1/`** (Gemini; was 50/50 schema-valid, citations empty, sig-tests
  empty; raw gold-recall datasets 31% · metrics 45% · baselines 18%). **Now 45/50 after 2026-07-01 swap** —
  the 5 swapped serials' Setup 1 generations were removed; regenerate after their gold (needs GEMINI_API_KEY).
- ☑ `02_setup1_end_to_end.ipynb` supervisor demo *(one paper end to end from committed artifacts: sealed sections → strip-diff → prompt → prediction vs gold → P/R/F1; runs clean offline)*

## Phase 3 — Setups 2 & 3

- ☑ Generalise to `run_setup(setup, ...)`; methodology input + prompt (Setup 2)
- ☑ Methodology extraction hardened (0/50 empty); distil + leak-gated freeze of 50 Setup 2 method briefs
  *(45 remain frozen; 5 swapped papers rebuilt as drafts, **not frozen** — leak-gate vacuous w/o gold)*
- ☐ Generate 50 → `data/generations/setup2/` *(live run — needs GEMINI_API_KEY; also under Dr Zhao gate)*
- ☑ Related-work extraction hardened (subsections inherit their parent section, so `2.1`/`2.2` under
  "Related Work" stay related_work). The 5 papers that folded related work into the introduction were
  **swapped out 2026-07-01** for papers with a real related-work section → related_work now non-empty 50/50.
- ☑ Setup 3: distil spec (`related_work`, guard-only) + `setup3.v1` prompt + `config.prompts.setup3`
  *(reuses `run_setup`; 53 tests green)*
- ☑ Setup 3 inputs built for all 50 → `data/inputs/setup3/` (guard-only, 288 terms stripped)
- ⊘ **Setup 3 freeze BLOCKED — leak-gate finds 18/50 briefs leak this paper's own gold names**
  (related-work names datasets/baselines/metrics the gazetteer doesn't know: VAST, FewGLUE, IEMOCAP,
  MELD, DailyDialog, BPE, DPE, EmbedRank, MDERank, SIFRank, PacSum, GPL, SummPip, …). Closing them is
  the **D2 stripping-stance decision** (gazetteer is global; some are public datasets, some paper-specific).
  Report: `results/reports/setup3_strip_report.csv`.
- ☐ Generate 50 → `data/generations/setup3/` *(after leaks closed + freeze + GEMINI_API_KEY)*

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
| **D2 — Setup 3 stripping stance** | Dr Zhao | 18/50 related-work briefs leak this paper's own gold names; how to close (expand global gazetteer vs. other) blocks Setup 3 freeze — see below |

---

## Corpus swap — 2026-07-01 (related-work gate, D4=swap)

5 papers whose related-work was folded into the introduction (no standalone section) were replaced with
same-era papers carrying a real Related Work section. **Serials preserved** (pipeline join key). Each
replacement verified: anthology id + PDF link + non-empty `related_work` via `extract/sections.py`.

| Serial | Removed | Swapped in | Anthology ID | `related_work` |
|--------|---------|-----------|--------------|----------------|
| 15 | Language-agnostic BERT Sentence Embedding | AdapLeR: Speeding up Inference by Adaptive Length Reduction | 2022.acl-long.1 | 3376 ✅ |
| 24 | A Robustly Optimized BMRC (NAACL) | Multi-Party Empathetic Dialogue Generation | 2022.acl-long.24 | 4489 ✅ |
| 33 | Dual-Encoder Transformers (Multimodal ABSA) | Hypergraph Transformer (KB-VQA) | 2022.acl-long.29 | 2549 ✅ |
| 48 | An Improved Baseline for Sentence-level RE | Sparse Progressive Distillation | 2022.acl-long.16 | 3224 ✅ |
| 49 | Seeking Diverse Reasoning Logic (Math Word Problems) | Systematic Evaluation of Predictive Fairness | 2022.aacl-main.6 | 3705 ✅ |

**Done:** corpus list rows + summary + Setup-3 section updated; old gold retired + placeholder gold
(`PENDING_ANNOTATION`) written at new stems; `data/manifest.csv` rebuilt (50 rows, serials matched);
old derived data for the 5 removed; new PDFs downloaded + sections re-extracted; Setup 2 drafts rebuilt
for the 5 (unfrozen); Setup 3 pipeline built + inputs for all 50; 53 tests green.
**Venue mix shift:** ACL-long 22→25, AACL-short 4→2, NAACL 1→0.

## ▶ Resume here (in priority order)

1. **Add `GEMINI_API_KEY` (and `DEEPSEEK_API_KEY` if used) to `.env`** — both empty; blocks ALL
   generation (Setup 1 distil for the 5, and generate for Setups 1/2/3).
2. **Close the 18 Setup 3 leaks (D2 decision)** — add public dataset names to `data/lexicons/datasets.txt`,
   re-run `exdeval distil --setup 3` → `exdeval verify --setup 3`, iterate to 0 residual leaks, then
   freeze. Recommended first pass: public datasets only (IEMOCAP, MELD, DailyDialog, …), then review the
   residual paper-specific baselines with Dr Zhao. Source list: `results/reports/setup3_strip_report.csv`.
3. **Annotate real gold** for the 5 swapped serials (15/24/33/48/49) — until then their leak-gate is
   vacuous and eval is meaningless. Files: `data/annotations/{new_stem}.json` (currently placeholders).
4. **Setup 1 for the 5** — `exdeval distil --setup 1` (needs Gemini) → verify --freeze → generate → eval.
5. **Generate** Setup 2 (45 ready) and Setup 3 (after 2) — both under the Dr Zhao sign-off gate.

**Commands to re-check state:** `python scripts/build_manifest.py` · `python -m exdeval.cli verify --setup 3`
· `python -m pytest -q`. Nothing is committed yet — all changes are working-tree only.
