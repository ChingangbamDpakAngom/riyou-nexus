# Claude Code Build Prompt — Setup 1: Leakage-Guarded Experimental-Design Generation

> **Project:** `llm-experiment-design-eval`
> **Course:** CS5917 — MSc Project in Artificial Intelligence, University of Aberdeen
> **Author:** Deepak Angom Chingangbam (52535318) · **Supervisor:** Dr Wei Zhao
> **Scope of this prompt:** Setup 1 ONLY. Setups 2–3 and evaluation are out of scope here, but the architecture MUST leave clean seams for them (see §11).

---

## 1. Mission

Build the corpus + generation pipeline for **Setup 1 (idea-only)** of a benchmark that measures whether an LLM can design experiments a human researcher would trust.

In Setup 1, an LLM reads a **distilled idea** of a paper (problem + proposed approach, with every evaluation specific removed) and proposes an experimental design — `datasets`, `baselines`, `metrics`, and `significance_tests` — in a fixed JSON schema. That prediction is later compared against the human authors' real design (the *gold* annotation, already produced and sealed).

**The single most important property of this system is that the answer must never leak into the input.** Every rule below exists to protect that. If a design choice trades reproducibility or leakage-safety for convenience, choose reproducibility and safety.

---

## 2. Non-negotiable guardrails

1. **The experimental section is gold-only.** It is never read, summarised, or passed to any model under any setup. Gold annotations already exist in `data/annotations/` and are READ-ONLY.
2. **Eval-blind input.** The Setup 1 input contains no dataset name, baseline name, metric name, result number, or reference to the experimental section.
3. **Distil-then-guard, in that order.** An LLM distils the idea (convenience, not trusted); a *deterministic* guard then strips any specific that survived — including anything the model recalled from training. The rules are the contract; the model is not.
4. **Freeze + human-verify.** All distilled idea-briefs are written once, hand-checked, and committed as frozen artifacts. Generation reads only frozen briefs. Never re-distil on a model swap.
5. **Distiller ≠ generator.** DeepSeek distils; Gemini generates. The model that designs the experiment never authored its own idea statement. Both are recorded in provenance.
6. **Citations are not requested and not scored.** A model emitting `"Lin (2004)"` is reciting, not designing. The `citation` field stays empty in predictions and is excluded from matching.
7. **The model emits only the `experimental_design` block.** All paper metadata (`paper_id`, `title`, `authors`, `year`, `anthology_id`, `link`) and run provenance are attached by the pipeline, never by the model.
8. **Setup isolation.** Each setup is an independent, stateless generation from its own frozen input. No shared conversation, no setup ever receiving another's sections.
9. **Determinism + reproducibility.** Generation at temperature 0; every artifact reproducible from a clean checkout via committed inputs and content-hash caching.
10. **No secrets in code.** API keys via `.env` only; `.env` is git-ignored.

---

## 3. Final repository structure

```text
llm-experiment-design-eval/
├── README.md
├── pyproject.toml                  # installable package + pinned deps
├── Makefile                        # make setup | download | extract | distil | generate | test
├── config.yaml                     # single source of truth for a run
├── .env.example                    # API key names only (no values)
├── .gitignore                      # ignores .env, data/papers/*.pdf, caches
├── corpus_papers_list.md           # SINGLE SOURCE OF TRUTH: paper list + anthology IDs
│
├── data/
│   ├── manifest.csv                # join table: paper_id, anthology_id, stem, title, url
│   ├── papers/                     # raw PDFs, named {stem}.pdf
│   ├── sections/                   # extracted sections, {stem}.json
│   ├── inputs/
│   │   └── setup1/                 # FROZEN, hand-verified idea-briefs, {stem}.txt
│   ├── annotations/                # GOLD JSON (Phase 1, READ-ONLY), {stem}.json (naming authority)
│   └── generations/
│       └── setup1/                 # model outputs + provenance, {stem}.json
│
├── src/
│   └── exdeval/
│       ├── __init__.py
│       ├── config.py               # load + validate config.yaml
│       ├── schemas.py              # Pydantic v2: Item, ExperimentalDesign, PaperRecord, GenerationRecord
│       ├── corpus/
│       │   ├── __init__.py
│       │   └── download.py         # parse md → anthology id → fetch PDF → data/papers/
│       ├── extract/
│       │   ├── __init__.py
│       │   └── sections.py         # pdfplumber + OCR fallback → 4 sections (+ experimental, sealed)
│       ├── scrub/
│       │   ├── __init__.py
│       │   ├── distil.py           # DeepSeek: abstract+intro → idea brief (reduce only)
│       │   ├── guard.py            # deterministic strip: gazetteer + regex
│       │   └── gazetteer.py        # dataset/metric/baseline name lists + aliases
│       ├── generate/
│       │   ├── __init__.py
│       │   ├── client.py           # model clients (deepseek, gemini): call, retry, cache
│       │   ├── run.py              # build input → call → validate → attach meta → store
│       │   └── prompts/
│       │       └── setup1.v1.txt   # VERSIONED prompt template
│       ├── eval/                   # STUB for now (set-matching lands later)
│       │   └── __init__.py
│       └── cli.py                  # exdeval download|extract|distil|verify|generate
│
├── notebooks/
│   ├── 00_data_overview.ipynb
│   ├── 01_extraction_demo.ipynb
│   └── 02_leakage_and_setups.ipynb # SUPERVISOR DEMO: raw → brief → strip-diff → prompt → output
│
├── tests/
│   ├── test_schemas.py             # schema round-trips, model emits design-only
│   ├── test_guard.py               # guard removes every gold-category term + result number
│   └── test_download.py            # anthology-id parsing incl. dotted IDs
│
├── results/                        # tables/, figures/ (later)
└── docs/
    ├── Setup1_Specification.docx   # styled spec for Dr Zhao (produced separately)
    └── Progress_Tracker.md
```

---

## 4. Data contracts

Gold and prediction share **one** schema so set-matching has a clean comparison. The model produces only `experimental_design`; the pipeline wraps it.

### 4.1 Item (every list element)

```json
{ "name": "ROUGE-L", "citation": "", "details": "model's one-line justification" }
```

- `name` — the only matched field. Suffixes are discriminating: `ROUGE-1`, `ROUGE-2`, `ROUGE-L` are three distinct items.
- `citation` — gold may carry it; **predictions leave it empty**; never scored.
- `details` — gold has factual notes; predictions carry the model's rationale; never scored (feeds human rubric + error analysis).

### 4.2 ExperimentalDesign

```json
{
  "datasets": [Item, ...],
  "baselines": [Item, ...],
  "metrics": [Item, ...],
  "significance_tests": []
}
```

`significance_tests` is **present in the schema now** but stays empty until annotation is backfilled. Setup 1 evaluation runs on three categories in the interim.

### 4.3 GenerationRecord (what the pipeline writes)

```json
{
  "paper_id": 38,
  "title": "SAPGraph: ...",
  "authors": ["..."],
  "year": "2022",
  "anthology_id": "2022.aacl-main.44",
  "link": "https://aclanthology.org/2022.aacl-main.44/",
  "experimental_design": { "datasets": [], "baselines": [], "metrics": [], "significance_tests": [] },
  "provenance": {
    "setup": 1,
    "generator_model": "gemini-2.5-flash",
    "distiller_model": "deepseek-...",
    "prompt_version": "setup1.v1",
    "input_hash": "sha256:...",
    "generated_at": "ISO-8601"
  }
}
```

`anthology_id` is the canonical key tying PDF ↔ sections ↔ gold ↔ generation, the basis of the PDF URL, and the 2022-vs-post-cutoff partition. Every artifact is named by it.

---

## 5. Setup 1 workflow (end to end)

| # | Step | Input | Output | Module |
|---|------|-------|--------|--------|
| 1 | **Download** | `corpus_papers_list.md` | `data/papers/{stem}.pdf` | `corpus/download.py` |
| 2 | **Extract** | PDF | `data/sections/{stem}.json` (abstract, intro, method, related_work — **experimental is located only to bound these, never persisted**) | `extract/sections.py` |
| 3 | **Distil** | abstract + introduction | draft idea brief (3–5 sentences, no specifics) | `scrub/distil.py` (DeepSeek) |
| 4 | **Guard** | draft brief | cleaned brief + list of removed terms | `scrub/guard.py` |
| 5 | **Verify + freeze** | cleaned brief | `data/inputs/setup1/{stem}.txt` (committed) | human gate + `cli verify` |
| 6 | **Generate** | frozen brief | `experimental_design` JSON | `generate/run.py` (Gemini, temp 0) |
| 7 | **Attach + store** | model block + metadata | `data/generations/setup1/{stem}.json` | `generate/run.py` |

> **Filenames** use the canonical `{stem}` (gold annotation filename minus `.json`); the **integer serial** (digits before the first underscore = corpus `paper_id`) is the join key, recorded in `data/manifest.csv` and resolved via `src/exdeval/paths.py`. `anthology_id` remains a field inside every record (it derives the PDF URL), never a filename.

Steps 1–2 are shared infrastructure for all three setups. Steps 3–6 are Setup-1-specific only in *which sections feed the distiller* and *which prompt template* is used — Setups 2–3 reuse the identical code path with a different input and prompt.

---

## 6. Flowchart

```mermaid
flowchart TD
    A["corpus_papers_list.md<br/>(single source of truth)"] --> B["download<br/>parse anthology id → fetch PDF"]
    B --> C["extract<br/>pdfplumber + OCR fallback"]
    C --> D{4 sections}

    D -->|"experimental section"| GOLD["(gold annotation<br/>PRE-EXISTING · SEALED)"]:::sealed
    D -->|"abstract + introduction"| E["distil (DeepSeek)<br/>reduce only — add nothing"]

    E --> F["leakage guard<br/>strip names · numbers · results"]:::guard
    F --> G["manual verify + freeze<br/>data/inputs/setup1/"]:::checkpoint
    G --> H["generate (Gemini, temp 0)<br/>experimental_design JSON"]
    H --> I["attach metadata + provenance<br/>(model emits design block only)"]
    I --> J["(data/generations/setup1/)"]

    GOLD -. "compare at the end" .-> K["set-matching<br/>name overlap → P / R / F1"]
    J -. "compare at the end" .-> K

    classDef sealed fill:#FCEBEB,stroke:#A32D2D,color:#501313;
    classDef guard fill:#FAEEDA,stroke:#854F0B,color:#412402;
    classDef checkpoint fill:#EAF3DE,stroke:#3B6D11,color:#173404;
```

---

## 7. Module interfaces (build to these signatures)

```python
# schemas.py  (Pydantic v2)
class Item(BaseModel):
    name: str
    citation: str = ""
    details: str = ""

class ExperimentalDesign(BaseModel):
    datasets: list[Item] = []
    baselines: list[Item] = []
    metrics: list[Item] = []
    significance_tests: list[Item] = []

class PaperRecord(BaseModel):
    paper_id: int
    title: str
    authors: list[str]
    year: str
    anthology_id: str
    link: str

class GenerationRecord(PaperRecord):
    experimental_design: ExperimentalDesign
    provenance: dict
```

```python
# corpus/download.py
def parse_paper_list(md_path: Path) -> list[PaperRecord]: ...      # tolerate dotted ids: r"[\w.\-]+"
def pdf_url(anthology_id: str) -> str: ...                          # https://aclanthology.org/{id}.pdf
def download_all(papers: list[PaperRecord], out_dir: Path) -> None: ...  # skip if already present

# extract/sections.py
@dataclass
class Sections:
    abstract: str
    introduction: str
    methodology: str
    related_work: str
    experimental: str                                              # extracted, NEVER a model input
def extract_sections(pdf_path: Path) -> Sections: ...              # pdfplumber; pytesseract OCR fallback

# scrub/distil.py
def distil_idea(abstract: str, introduction: str, *, client) -> str: ...  # 3–5 sentence brief, no specifics

# scrub/guard.py
def strip_leakage(text: str, gz: "Gazetteer") -> tuple[str, list[str]]: ...  # (clean_text, removed_terms)
def is_clean(text: str, gz: "Gazetteer") -> bool: ...

# generate/run.py
def build_setup1_input(brief_path: Path) -> str: ...
def run_setup1(anthology_id: str, *, config) -> GenerationRecord: ...   # cache-aware, validates output
```

---

## 8. Engineering standards

- Python 3.11+, `src/` layout, installable (`pip install -e .`).
- Pydantic v2 for every artifact; validate model output, **retry once** on malformed JSON, then fail loudly.
- `config.yaml` loaded and validated once; no magic constants in code.
- API keys from `.env` via `python-dotenv`; `.env.example` lists key names only.
- Generation **temperature 0**; cache on `sha256(input_text + prompt_version + generator_model)`; skip unchanged.
- Structured logging (one line per paper per stage); log extraction/guard failures, never drop a paper silently.
- `pytest` with **mocked model clients** — no network in tests. `ruff` + `black`. Type hints throughout.
- Pinned dependencies in `pyproject.toml`. Git from commit one; `data/papers/*.pdf` git-ignored, everything else (sections, frozen briefs, generations) committed for reproducibility.

---

## 9. CLI

```bash
exdeval download                 # md → data/papers/
exdeval extract                  # PDFs → data/sections/
exdeval distil   --setup 1       # sections → draft briefs (DeepSeek)
exdeval verify   --setup 1       # show strip-diff per paper; mark frozen on sign-off
exdeval generate --setup 1       # frozen briefs → data/generations/setup1/ (Gemini)
```

---

## 10. Definition of done (Setup 1)

- [ ] `exdeval download` fetches every paper in the md (dotted IDs handled) into `data/papers/`.
- [ ] `exdeval extract` writes valid `Sections` JSON for every paper, OCR fallback exercised on at least one scanned PDF.
- [ ] `exdeval distil --setup 1` produces a draft brief per paper with no gold-category term and no result number surviving the guard.
- [ ] `test_guard.py` proves the guard removes every dataset/baseline/metric name and numeric result from a fixture.
- [ ] All 50 briefs frozen in `data/inputs/setup1/` and human-verified (the `verify` gate).
- [ ] `exdeval generate --setup 1` produces 50 schema-valid `GenerationRecord`s, each with full provenance and empty `citation` fields.
- [ ] Re-running `generate` is a no-op (cache hit) when inputs/model/prompt are unchanged.
- [ ] `02_leakage_and_setups.ipynb` renders, for one paper: raw abstract+intro → brief → strip-diff → Setup 1 prompt → output, next to gold.

---

## 11. Out of scope here (but design the seams)

- **Setups 2 & 3** — reuse steps 1–7 unchanged; only the input sections (methodology / related work) and prompt template differ. Keep `run_setup{n}` a thin wrapper over a shared `run_setup(setup, ...)`.
- **Evaluation** — `eval/` stays a stub; set-matching (name overlap, suffix-preserving, alias table, guarded fuzzy, each gold item matched once) lands next. The schema is already shaped for it.
- **Significance-test annotation** — schema field exists and stays empty until backfilled.
- **Novelty pool, human rubric, contamination held-out set, statistics** — later phases; nothing here should block them.

---

## 12. Decisions baked in · open/gated items

**Locked:** 4-category schema (sig-tests empty for now) · `name`-keyed objects · pipeline-attached metadata + `anthology_id` · model emits design block only · citations unscored · distil-then-guard ordering · freeze + human-verify · DeepSeek distils / Gemini generates · md as single source of truth · setup isolation.

**Supervisor-gated (note to Dr Zhao, do not let them block the Setup 1 build):**
- Significance tests as a scored 4th category once annotated (vs. 3-category core).
- Whether the related-paper "novelty pool" of alternative-valid designs is in core scope.
- Size of the post-cutoff held-out contamination set.
