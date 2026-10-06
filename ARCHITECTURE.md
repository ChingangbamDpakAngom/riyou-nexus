# Architecture — `llm-experiment-design-eval` (Riyou-Nexus)

> This document describes **v1 as built and submitted**. The v2 research and architecture design,
> which addresses the measured defects of v1, is in [`docs/v2/DESIGN.md`](docs/v2/DESIGN.md).

> **Research question:** Can an LLM design experiments (datasets, baselines, metrics) that are
> rigorous enough to be trusted by humans?
>
> This document describes *how the system is built and why*. For the file-by-file tree see
> [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md); for how to run it see
> [`REPRODUCE.md`](REPRODUCE.md); for the leakage methodology in isolation see
> [`docs/leakage_methodology.md`](docs/leakage_methodology.md).

## 1. The experiment in one picture

The system asks one LLM the same question three times per paper, varying **only how much context it
gets**, and scores each answer against the paper's real, human-annotated experimental design:

![The exdeval pipeline: a paper PDF is extracted into four model-facing sections plus a
sealed gold-only experimental section; the three setups feed a deterministic guard and a
leak-gate that freezes only clean inputs; generation runs Gemini at temperature 0; and
predictions are scored against the sealed gold.](docs/architecture-pipeline.png)

*Blue = model-facing · red = the sealed experimental section (gold only), which never
enters a model-facing path — the dotted red arrows show it is used only to audit the
freeze and to score the prediction. Diagram source: `docs/architecture-pipeline.dot`
(regenerate the PNG with `dot -Tpng -Gdpi=150 docs/architecture-pipeline.dot -o
docs/architecture-pipeline.png`).*

The **independent variable** is the input condition (idea summary vs detailed method vs related
work); everything else — prompt scaffold, model, temperature, schema, scorer — is held constant.

## 2. Components

| Component | Module | Responsibility |
|---|---|---|
| Corpus loader | `src/exdeval/corpus/download.py`, `scripts/load_corpus.py` | Parse the paper list (md/csv), download PDFs |
| Manifest / naming | `scripts/build_manifest.py`, `src/exdeval/paths.py` | One join table + one path resolver; every artifact is `{stem}.{ext}` |
| Section extractor | `src/exdeval/extract/sections.py` | Column-aware PDF → 4 model-facing sections + the sealed experimental section |
| Distiller | `src/exdeval/scrub/distil.py` | Per-setup input construction (Setup 1: LLM reduce-only summary; Setups 2–3: verbatim section) |
| Guard | `src/exdeval/scrub/guard.py`, `scrub/gazetteer.py` | Deterministic redaction of dataset/baseline/metric names + result-shaped numbers |
| Leak-gate + freeze | `cmd_verify` in `src/exdeval/cli.py` | Audits each brief against *that paper's gold*; refuses to freeze on any hit |
| Generator | `src/exdeval/generate/run.py`, `generate/client.py`, `generate/prompts/` | Frozen brief + versioned prompt → validated design JSON, cached + provenance-stamped |
| Evaluator | `src/exdeval/eval/matching.py`, `eval/metrics.py` | Name-set matching (exact → alias → guarded fuzzy), micro/macro P/R/F1 |
| Contamination probe | `src/exdeval/contamination/probe.py` | Closed-book memorisation test (added robustness check), outside the guarded pipeline by design |
| Orchestration | `src/exdeval/pipeline.py`, `run_all_setups.py` | Stage runner with the `--allow-generate` gate; cross-setup comparison |
| Schemas | `src/exdeval/schemas.py` | Pydantic v2 contracts: `Item`, `ExperimentalDesign`, `PaperRecord`, `GenerationRecord` |
| Config | `config.yaml`, `src/exdeval/config.py` | Single validated source of truth: models, paths, temperature, prompt versions |

## 3. The leakage defence (the core contribution)

The one property everything protects: **the answer (the paper's real experimental design) must never
reach the model's input.** Defence in depth, five layers:

1. **Seal at extraction.** The experimental section is located only to *bound* the other sections.
   It is never written to disk by `exdeval extract` (`Sections.model_facing()` is the only thing
   persisted), so no copy of the answer ever exists in the inputs tree. Gold lives solely in
   `data/annotations/` and is never a model input.
2. **Reduce-only distillation (Setup 1).** The distiller is instructed to reduce, never add or
   recall — but it is *not trusted*. Whatever it is, whatever it leaks, the next layer catches.
3. **Deterministic guard.** `strip_leakage` redacts every gazetteer name (datasets, baselines,
   metrics — separator-tolerant, longest-first, case-insensitive) and every result-shaped number
   (percentages, decimal scores, `P@10` forms). The rules are the contract; the model is not.
4. **Per-paper leak-gate at freeze time.** `verify` audits each draft against *that paper's own gold
   names*, deliberately **stricter** than the guard: word-boundary surface match at all lengths
   (so `T5`, `F1` count), spacing/punctuation-insensitive normalised-substring match (≥5 alnum
   chars), and alias-table expansion of every gold name. Any hit — or any empty/degenerate brief —
   **blocks the freeze**. False positives are acceptable here (e.g. gold `DECODE` firing inside the
   word "decoder"); they are resolved by human review and recorded (paper #37 was held out of
   Setup 2 for exactly this, hence N=49).
5. **Frozen inputs as the only generation source.** `generate` reads only the frozen, verified
   briefs (`data/inputs/setup{N}/{stem}.txt`). The generator prompt is assembled by a single
   function (`build_prompt`) so what is shown in notebooks/demos is byte-for-byte what the model
   receives. Predictions' `citation` fields are force-emptied and never scored.

Complementing the input-side defence, the **contamination probe** (`exdeval probe`) measures the
*model-side* leak: closed-book (title/authors/venue only) design generation, scored with the same
matcher, flags papers the model may have memorised in pre-training. It deliberately sits outside the
guarded pipeline (it gives the model the paper identity on purpose) and writes to its own tree.

## 4. The gating model (cost + supervision safety)

Two stages are **manually gated**: `freeze` (commits the model inputs) and `generate` (spends real
API calls). The gate is enforced at *every* entry point:

| Entry point | Gate |
|---|---|
| `run_all_setups.py` | refuses `freeze`/`generate` in the stage slice without `--allow-generate` |
| `exdeval run` (`pipeline.run_pipeline`) | same refusal, plus fail-fast if `GEMINI_API_KEY` is missing for a model stage |
| `exdeval generate` | refuses without `--allow-generate` |
| `exdeval verify --freeze` | refuses without `--allow-generate` (plain `verify` stays read-only) |
| `exdeval probe` | **dry-run by default**; `--allow-run` to spend calls, `--score-only` to re-score offline |

Offline slices (`--start eval`, `--compare-only`, `verify`, `strip-report`, the whole test suite)
are safe by default: no key needed, nothing mutated, nothing billed.

## 5. Determinism, caching, provenance

- **Temperature 0 everywhere**; malformed JSON is retried once, then fails loudly.
- **Content-hash cache.** Every generation is keyed by `sha256(input_text + prompt_version +
  prompt_TEXT + model)` — hashing the prompt *text* means editing a template without renaming it can
  never silently replay stale cached output. Re-runs with unchanged inputs are no-ops; the network
  is hit at most once per (input, prompt, model).
- **Provenance on every record.** Each `GenerationRecord` stores the setup, generator model,
  distiller model (or `none (guard-only)`), input mode, prompt version, input hash, and timestamp —
  every reported number is traceable to the exact input and prompt that produced it.
- **Versioned prompts.** Prompt templates are files (`prompts/setup1.v1.txt`, `setup2.v2.txt`,
  `setup3.v1.txt`, `probe.v1.txt`) selected by name in `config.yaml`; superseded versions are kept
  in `prompts/_archive/`.

## 6. Evaluation design

Scoring is **name-set matching** per category (datasets, baselines, metrics), three passes, each
gold item matched at most once, each prediction used at most once:

1. **exact** — equal after normalisation (lowercase, alnum-only, parentheticals dropped);
2. **alias** — equal after resolving the shared `data/lexicons/aliases.csv` table (the guard and the
   matcher use the same table, so what is redacted and what is credited stay consistent);
3. **guarded fuzzy** — qualifier-stripped base names similar (ratio ≥ 0.82) **and** identical
   discriminating-suffix sets — so `ROUGE-1 F1` ≈ `ROUGE-1` but `ROUGE-1` never collapses into
   `ROUGE-L`.

Aggregation is reported both **micro** (pool TP/FP/FN across papers) and **macro-F1** (mean of
per-paper F1). A matched prediction is a true positive; an unmatched gold name a false negative; an
unmatched prediction a false positive. `significance_tests` exists in the schema but is not scored
(gold for it is a gated backfill). The cross-setup comparison
(`results/reports/setup1_vs_setup2_vs_setup3.json`) reports per-category F1 and deltas vs Setup 1.

## 7. Naming and join layer

One convention everywhere: every artifact is `{stem}.{ext}` where the **stem is the gold annotation
filename minus `.json`**. The join key is the integer serial (digits before the first underscore =
corpus `paper_id`); `anthology_id` lives only *inside* JSON records. `data/manifest.csv` is the join
table (rebuilt by `scripts/build_manifest.py`, which fails loudly on mismatches); `paths.py` is the
single resolver every module routes through. With no gold yet, `build_manifest` bootstraps stems
from paper titles so a new user can download/extract before annotating ("bring your own corpus").

## 8. Data policy

The repository ships **code, config, lexicons, prompts, and headline reports only**. Per-user corpus
data — PDFs, extracted sections, gold annotations, frozen inputs, generations, manifest — stays
local (git-ignored; `.gitkeep` placeholders keep the directories). Gold annotations are the answer
key and are never shared. API keys live in `.env` (names in `.env.example`), never in code or git.

## 9. Testing strategy

`tests/` (128 tests) exercises the real wiring with **mocked model clients — no network, no keys**:
the full offline Setup 1 pipeline (distil → guard → freeze-gate → generate → record), guard and
leak-gate behaviour (including the hardened variant classes: glued tokens, spacing/hyphenation
variants), matcher semantics (suffix preservation, alias resolution, qualifier tolerance), pipeline
gating (refusal without `--allow-generate`, missing-key fail-fast), the contamination probe
(dry-run default), schema validation, and path/manifest resolution. Heavy SDKs are imported lazily,
so the suite runs without `google-genai` installed. Lint: `ruff` + `black`.

## 10. Key design decisions (and why)

| Decision | Rationale |
|---|---|
| Deterministic guard over model-based scrubbing | An LLM scrubber can be sweet-talked or forgetful; a regex gazetteer is auditable and reproducible. The model distils for *fluency*; the rules enforce *safety*. |
| Leak-gate stricter than the guard | The guard must not over-redact (briefs must stay readable); the gate may over-flag because a human reviews every flag before freeze. Asymmetric costs → asymmetric strictness. |
| Freeze step (inputs committed to disk, then read-only) | Generation must be repeatable and auditable: the exact bytes the model saw are preserved, diffable, and hand-verifiable. |
| Single LLM (Gemini 2.5 Flash) for distil + generate | The plan fixes one LLM as the object of study. Distil and generate are separate stateless temperature-0 calls with a frozen, guarded, leak-gated brief between them, so the generator never shares context with its distillation. Only a Gemini client ships; an unrecognised model name in `config.yaml` fails loudly rather than at the first billed call. |
| Setups 2–3 are guard-only (no distiller call) | The verbatim-vs-summarised asymmetry *is* the experimental manipulation: Setup 1 tests an idea summary, Setups 2–3 test full sections. An LLM rewrite there would blur the condition. |
| Name-only scoring, citations force-emptied | Names are objectively matchable; free-text details are not (they go to the human-eval rubric instead). Empty citations remove any incentive-shaped leak channel. |
| Everything keyed by content hash | Re-runs are no-ops; a changed prompt/input/model is a *different* key, so results can never silently mix conditions. |

## 11. Extension points

- **New setup:** add a `DistilSpec` to `SETUP_DISTIL` (`scrub/distil.py`), a prompt template under
  `generate/prompts/`, a `setupN` entry in `config.yaml` — the pipeline, gating, and eval pick it up
  from `setup=N` with no other code changes.
- **New corpus:** `python scripts/load_corpus.py --list <your.md|csv>` (any source via a
  "Direct PDF" URL column), annotate per `docs/annotation_guide.md`, rebuild the manifest.
- **New model:** set `models.distiller` / `models.generator` in `config.yaml`; `build_client` picks
  the client by model-name prefix. Only `gemini-*` is supported — another provider means adding a
  client class satisfying the `ModelClient` protocol and a branch in `build_client`.
- **Guard vocabulary:** extend `data/lexicons/*.txt` / `aliases.csv` — the guard, leak-gate, and
  matcher all read the same lists, so one edit updates redaction, auditing, and scoring together.

## 12. Known limitations

- The gazetteer guard only redacts *known* names: a dataset absent from `data/lexicons/` survives
  redaction (mitigated by the per-paper leak-gate, which checks against gold rather than the lists,
  and by human review of the strip reports).
- Automatic eval measures *name overlap with the authors' choices*, not design quality; a defensible
  alternative design scores as wrong. This is by construction — trust/quality is the human-eval
  phase.
- The contamination probe has been run in the isolated `runs/phase2/` repeat (9/50 papers flagged at
  mean F1 ≥ .5, `runs/phase2/results/reports/contamination_probe.json`); a flag is evidence of
  recall or strong title cues, not proof of training exposure. Either way such a paper does not
  test design ability, so `exdeval decontaminate` re-runs the comparison without the flagged papers
  (`results/reports/decontaminated_comparison.json`). At the pre-registered .5 threshold (N = 41)
  only the S2→S3 baseline drop survives Holm (p = .045), S1→S3 does not (p = .147), and the metric
  trend is no longer monotonic; at .4 (N = 34) no effect survives.
- Gold is single-annotator. `exdeval agreement --other DIR` reports pairwise-F1 agreement against a
  second annotator's files once they exist.
- About two thirds of `data/lexicons/` are gold names from the 50 scored papers (the leak-gate's
  findings were added to the lists), so the guard is blind to each paper's own answer but not to the
  test set as a whole.
- The headline scores are one temperature-0 pass. `exdeval variance` measures how far micro-F1
  moves across k sampled generations at T > 0 (`results/reports/setupN_variance_t{T}_k{K}.json`).
- Section extraction is tuned to two-column ACL-style PDFs; other layouts rely on heading heuristics
  and the OCR fallback.
