# Riyou-Nexus v2 — research and architecture design

Status: **draft for supervisor review**, 2026-10-06. Supersedes nothing yet: `ARCHITECTURE.md`
describes v1 as built and submitted. This document specifies v2 before any v2 code is written, so
the evaluation is designed rather than retrofitted.

## 0. Why v2 exists

v1 asked a good question and built a careful pipeline, but its evaluation could not carry its
claims. Every point below was measured on the v1 artefacts, not inferred
(see `results/reports/decontaminated_comparison.json` and the review of 2026-10-06):

| # | v1 defect | Evidence | Consequence |
|---|---|---|---|
| D1 | Conditions not nested; length and redaction vary with condition | S2 = methodology *without* the idea, S3 = related work *without* the method. Median input 90 / 1,481 / 482 words; median `[REMOVED]` 0 / 12 / 7 | No difference between setups can be attributed to "more context" |
| D2 | Experimental section not reliably sealed | Results tables and "outperforms all baselines" text inside S2 inputs (papers 05, 46); 14/49 S2 inputs reference tables | "Sealed" claim false |
| D3 | Citation leak channel the gate cannot see | Gold dataset/baseline citations present in S2 84/433 (32 papers), S3 123/441 (38 papers) | "Provably answer-free" false for S2/S3 |
| D4 | Guard vocabulary built from test gold | 174/263 lexicon names (66%) are test gold; a test-blind list leaks in 30/50 S2 inputs | Guard not answer-blind |
| D5 | Contamination measured, not acted on | 9/50 test, 2/10 validation papers reconstructable from title; at the pre-registered exclusion only 1 of 2 effects survives, at .4 none | Headline results fragile |
| D6 | Output length uncontrolled | Baselines: gold median 7, predicted 4 (recall ceiling ≈ .57). Metrics: predicted length 5→4→3 while precision .222→.315 | "Metrics improve with context" confounded with list length |
| D7 | Matcher unvalidated | 102/403 TPs from the fuzzy tier; threshold 0.82 never derived; ±7.4/−3.5% TPs at 0.75/0.90 | Scores depend on an untested constant |
| D8 | Underpowered, single model, single sample | N=50 detects ΔF1 ≈ .08 for baselines only, ≈ .13 for datasets/metrics; 1 model, 1 T=0 call | Null results uninterpretable; no generality |
| D9 | Single annotator, author-rater | Gold and human ratings by the author; test–retest κ .11–.16 unweighted | Gold and validity claims unverified |
| D10 | "No effect" claimed from non-significance | "Dataset choice is flat" rests on p > .05 | Invalid inference |

The second marker's three requests map onto D5 (exclude memorised papers), D4/D7 (tune on a
validation set, never the test set) and D9 (how gold is made). v2 is designed so that each is
answered by construction, not by argument.

## 1. Research questions and hypotheses

The overarching question is unchanged: *can an LLM design the experiment a study needs — its
datasets, baselines and metrics — well enough to be trusted?* v2 decomposes it into six questions,
each with a pre-registered hypothesis, a named design element and a named analysis.

| RQ | Question | Hypothesis (pre-registered) | Primary? |
|---|---|---|---|
| RQ1 | **Capability on unseen papers.** From a paper's idea alone, how much of the authors' design do LLMs recover on papers they cannot have seen, relative to non-LLM reference strategies? | H1: On the unseen cohort, idea-only R-Precision exceeds the task-popularity baseline for datasets and metrics, and does not exceed it for baselines. | secondary |
| RQ2 | **Value of context.** What does each further part of the paper (method, related work) add — and is any gain information or merely length? | H2: Idea+method raises metric R-Precision over idea-only, and by more than idea + a length-matched *unrelated* method (the gain is information, not tokens). | secondary |
| RQ3 | **Contamination.** How much of measured ability on pre-cutoff papers is recall? | H3: The seen − unseen cohort gap is largest under title-only input and shrinks as context grows (condition × cohort interaction). | **primary** |
| RQ4 | **Mechanism.** Does related-work context displace compared baselines with cited ones? (v1's exploratory finding, now confirmatory on a fresh corpus.) | H4: Adding related work lowers baseline R-Precision vs idea-only, and raises the share of predicted baselines that are mentioned in the input but absent from gold. | **primary** |
| RQ5 | **Measurement validity.** Where does the automatic score agree with expert judgement, and can a calibrated LLM jury extend expert judgement to the full corpus? | H5: Expert trust correlates with R-Precision for baselines (ρ > 0) more strongly than for datasets and metrics. | secondary |
| RQ6 | **Generality.** Do RQ1–RQ4 hold across model families, sizes, prompt paraphrases and sampling? | H6 (descriptive): the sign of the H2–H4 effects is the same for every model; variance attributable to prompt paraphrase is reported, not hypothesised. | secondary |

Primary family = {H3, H4}, Holm-corrected. Everything else is secondary (Benjamini–Hochberg), and
any analysis not listed here is reported in a separate *exploratory* section.

Two equivalence claims are pre-registered so that "no effect" can be asserted when true (D10):
dataset R-Precision is unchanged by method context, and by related-work context, within a smallest
effect size of interest (SESOI) of ±0.05 (two one-sided tests, TOST).

## 2. Corpus

### 2.1 Cohorts by first public appearance

Contamination is controlled by **date**, the natural-experiment design of Roberts et al. (2024) and
the time-segmented evaluation of LiveCodeBench (Jain et al., 2024), not only by probing.

| Cohort | Papers | Role |
|---|---|---|
| **Unseen** (primary test) | ACL / EMNLP / NAACL 2025 long papers whose *first public appearance* (arXiv v1, OpenReview, Anthology — earliest) is ≥ 3 months after the latest documented training cutoff of every evaluated model | Answers RQ1, RQ2, RQ4–RQ6 without recall |
| **Seen** (contrast) | The 50 v1 papers (ACL/AACL 2022) | RQ3 contrast; continuity with v1 |
| **Validation** | 10 v1 validation papers + 10 new unseen-cohort papers | All tuning: guard catalogue, matcher threshold, prompt parse rates, jury prompt. Never scored for results |

The first-appearance rule matters: many 2025 venue papers had 2024 arXiv preprints that predate a
January-2025 cutoff. Documented cutoffs are themselves approximate (Cheng et al., 2024), hence the
three-month margin. Gemini 2.5 Flash's documented cutoff is January 2025; every other model's cutoff
is taken from its model card at selection time and recorded in the corpus datasheet.

### 2.2 Size, from v1's measured variance

Paired per-paper differences in v1 have SD 0.16 (baselines) to 0.32 (datasets). For 80% power at
α = .05 (Wilcoxon, ARE-adjusted):

| Category | N for Δ = .05 | N for Δ = .08 | N for Δ = .10 |
|---|---|---|---|
| Baselines | 86–95 | 34–37 | 22–24 |
| Metrics | 223–262 | 87–103 | 56–66 |
| Datasets | 287–334 | 113–131 | 72–84 |

**Target: 120 unseen papers** (detects Δ ≈ .08 in every category per paired contrast; floor 80,
which detects ≈ .10). Averaging k samples per cell and analysing at the gold-item level (§8) both
reduce variance below these per-paper figures, so this is conservative. The seen-vs-unseen
comparison (unpaired, 50 vs 120) detects ≈ .08 for baselines and ≈ .14 for datasets; H3 is therefore
tested as an *interaction* within papers (§8), which is more powerful than the raw cohort gap.

### 2.3 Gold annotation v2

- Schema adds, per item: canonical **entity ID** (Papers-with-Code ID where one exists, else a
  project ID), a **core/peripheral** flag (core = appears in the main results table), and the
  item's **bibliography key** (feeds the citation audit, §4.4).
- **Two annotators**, independent. Both annotate the validation set and ≥ 30% of the unseen cohort
  (≥ 36 papers); disagreements adjudicated and logged.
- Agreement reported per category as pairwise F1 under the scorer's matcher (Hripcsak & Rothschild,
  2005) — the right statistic for set annotation, where κ has no negative class — and Krippendorff's
  α for the core flag. Target α ≥ .67 before the gold is used (Krippendorff, 2004).
  `exdeval agreement` already implements the pairwise F1.
- Annotators see only the paper. No LLM touches the gold (unchanged from v1).
- A datasheet (Gebru et al., 2021) records selection rule, dates, cutoffs, annotators and exclusions.

## 3. Conditions

All conditions are **nested** and built by the same deterministic redaction (§4); only the input
label in the prompt changes. The v1 LLM distiller is dropped: an LLM in the input path is itself a
recall channel, and raw guarded text removes it.

| Code | Input | Purpose |
|---|---|---|
| T | Title + venue + year only | Closed-book reference; per-model contamination probe (RQ3) |
| I | Abstract + introduction | Idea-only (RQ1) |
| I+M | I + methodology | Value of the method (RQ2) |
| I+R | I + related work | Value of related work; substitution (RQ4) |
| I+M+R | I + methodology + related work | Full non-experimental paper |
| I+M̃ | I + the methodology of a *different* same-subfield unseen paper, length-matched to I+M | Length/irrelevant-context control (H2) |

Input length (tokens) and redaction count are recorded per input and enter every model as
covariates, so any residual length effect is estimated rather than assumed away.

## 4. Leakage control v2

### 4.1 Structural extraction
PDFs are parsed with GROBID (Lopez, 2009) to TEI XML. Sections, tables, figures and bibliographic
references are separate elements, so the experimental section is excluded **by structure**: every
`<table>` and `<figure>` is dropped from model-facing text, and sections are classified by header
with a per-paper section map that the annotator confirms during annotation (one extra minute per
paper). v1's heading-regex extractor is retained only as a fallback and its output is always
human-checked.

### 4.2 Redaction (answer-blind by construction)
Applied identically to every condition:
1. **Entity names** from a catalogue built *only* from the Papers-with-Code archive
   (`pwc-archive/files`, July 2025) and validation-set gold — never test gold. Single ordinary
   words are excluded except standard metric terms; the filter is tuned on the validation set.
2. **All citations** → `[CIT]` (TEI `<ref type="bibr">`). Uniform masking removes the citation
   channel (D3) without consulting which citations are answers.
3. **Result-shaped numbers** (as v1) and sentences referencing tables/figures.

### 4.3 Catalogue governance
The catalogue is versioned data with a recorded source for every entry. A CI check fails if any
entry's only source is test-cohort gold. This makes D4 impossible rather than discouraged.

### 4.4 Leak audit (fail closed)
Per input, against that paper's gold: names (all lengths), alias expansions, normalised variants
(v1 rules), **gold bibliography keys** (author + year within a window), and structural signals
(results verbs, table references). Any hit **excludes the paper from that condition**; inputs are
never patched by adding test gold to the catalogue. Residual exclusion rates per condition are
reported, and analyses use papers present in all compared conditions.

### 4.5 Contamination audit
- Cohort-by-date is the primary control (§2.1).
- Condition T is the per-model closed-book probe. Probe scores are split by entity *specificity*
  (paper-specific vs task-generic entities) to separate recall from title cues — a v1 ambiguity.
- **Ground truth for one model:** for an open-weights model with open training data (OLMo 2, trained
  on Dolma), seen-cohort membership is checked directly by n-gram search over its training corpus
  (infini-gram, Liu et al., 2024). This validates the closed-book probe as a membership detector
  (AUC), which the contamination literature rarely can (Golchin & Surdeanu, 2024; Oren et al., 2024).
- Pre-registered exclusion: a seen-cohort paper is excluded from RQ1/RQ2/RQ4 analyses if its T-condition
  mean R-Precision ≥ .5 for the model under analysis (v1's rule, kept for comparability).

## 5. Generation protocol

| Factor | Levels | Rationale |
|---|---|---|
| Models | ≥ 4 from ≥ 3 families: Gemini 2.5 Flash (v1 continuity); OLMo 2 Instruct (open data, §4.5); one large open-weights model; one further closed model. Each must have a documented cutoff before the unseen window | Generality (RQ6); avoids single-model claims |
| Prompts | 3 paraphrased templates, fixed before the test run; chosen on validation for parse rate only, not score | Single-prompt results are brittle (Sclar et al., 2024; Mizrahi et al., 2024) |
| Samples | 3 per cell at T = 0.7, plus one T = 0 reference | Sampling variance is part of the estimate, not noise to hide (`exdeval variance`) |
| Output | Provider-enforced JSON schema; **exactly k = 10 ranked items per category**, each with name, one-line rationale, confidence | Removes the length confound (D6); enables ranked metrics |

Run matrix: papers × conditions × models × prompts × samples. At 120 + 50 papers, 6 conditions,
4 models, 3 prompts, 3 samples ≈ 73k generations (≈ 4 × 10⁸ input tokens). This is priced per
provider before any run, and the runner enforces a hard budget cap (§9.1). Reductions, in order: drop
I+M+R; 2 samples; 3 models.

## 6. Scoring

### 6.1 Entity linking and matching
Every gold and predicted name is linked to a canonical entity (Papers-with-Code alias table + v1's
guarded fuzzy rules as fallback). The matcher is **validated**: two annotators label ~500
candidate (gold, prediction) pairs from validation outputs as same/different entity; matcher
precision and recall against those labels are reported, and the fuzzy threshold is chosen on that
set (target precision ≥ .95). This replaces v1's untested 0.82 (D7).

### 6.2 Metrics
| Metric | Role |
|---|---|
| **R-Precision** (precision at rank \|G\|, = recall at \|G\|) | **Primary.** Length-controlled by construction |
| Recall@10, nDCG@10 (core = 2, peripheral = 1) | Secondary: coverage and ranking quality (Järvelin & Kekäläinen, 2002) |
| Set P/R/F1 over the full list | v1 comparability only |
| Hallucination rate | Predicted entities with no referent (catalogue miss + manual check) |
| Substitution share (H4) | Predicted baselines mentioned in the input but absent from gold |
| Acceptable-alternative rate | Off-gold predictions judged appropriate (§7) |

### 6.3 Reference strategies (anchors for RQ1)
A score is uninterpretable without reference points. Four are computed on the same papers:
- **Task-popularity prior** — the most frequent datasets/metrics/models on Papers-with-Code
  leaderboards for the paper's task, restricted to entries dated before publication.
- **Nearest-neighbour copy** — the gold-style design of the most similar earlier paper (abstract
  embedding) from a pre-cutoff pool.
- **Random-within-task** — floor.
- **Human expert** — two researchers write designs from condition I for 20 unseen papers (ceiling).

## 7. Human evaluation and the LLM jury

- **Raters:** ≥ 2 NLP researchers, at least one not the author; blind to model, condition and gold.
- **Items:** ~90 designs, one per paper, condition and model randomised. Independent items give
  ≈ 80% power to detect ρ = .3 (H5), avoiding v1's pseudo-replication (36 ratings of 12 papers).
- **Rubric:** trust, rigour, completeness per category on anchored 1–5 scales with written
  descriptors and worked examples; a free-text reason per row (kept from v1).
- **Reliability:** Krippendorff's α (ordinal) between raters; target ≥ .67.
- **Jury:** three judge models from families *different* from every generator (self-preference bias,
  Panickssery et al., 2024; juries over single judges, Verga et al., 2024), prompted with the same
  rubric. Calibrated on the 90 human-rated items; used to extend judgements to the full corpus only
  if jury–human α ≥ human–human α (Bavaresco et al., 2024; Zheng et al., 2023). Otherwise human
  ratings alone are reported.

## 8. Statistical analysis plan

- **Unit:** the paper is the cluster; prompts and samples are nested within paper (Miller, 2024).
- **Primary model:** per category, a generalised linear mixed model at the gold-item level —
  logit P(gold item recovered within rank \|G\|) ~ condition × cohort + model + log(input length)
  + (1 | paper) + (1 | prompt) + (1 | entity) — with the maximal random-effects structure that
  converges (Barr et al., 2013). H3 is the condition × cohort interaction; H4 the I+R vs I contrast.
- **Robustness:** paired cluster bootstrap over papers (10,000 resamples); Bayesian beta-binomial
  intervals for small cells, since CLT intervals under-cover below a few hundred items
  (Bowyer et al., 2025); Wilcoxon on per-paper means for continuity with v1 (`exdeval.eval.stats`).
- **Multiplicity:** Holm within the primary family; Benjamini–Hochberg for secondary.
- **Effect sizes** with 95% intervals for every contrast; TOST for the equivalence claims (§1).
- **Variance decomposition:** share of variance from paper, model, prompt and sample, reported for
  each category (Madaan et al., 2024; Mizrahi et al., 2024).
- **Pre-registration:** this plan, the hypotheses, the exclusion rules and the SESOI are frozen in
  `docs/v2/PREREGISTRATION.md`; its SHA-256 is recorded in the run log before the first test-cohort
  call, and the runner refuses test-cohort runs without it (Nosek et al., 2018).

## 9. Software architecture

### 9.1 Principles
1. **Library first, CLI thin.** Every safety-critical rule (redaction, audit) is a tested library
   function; the CLI only parses arguments (v1's leak-gate lived in `cli.py`).
2. **One experiment spec → one run matrix.** A YAML spec declares cohorts, conditions, models,
   prompts, samples and budget; the runner expands it into content-addressed rows and executes
   resumably. Nothing is configured by editing code.
3. **Fail closed.** Audit failures exclude; missing pre-registration refuses; budget exhaustion
   stops. Every refusal names its reason.
4. **Every number reproducible from the store.** Analyses read only the results store and write
   tables/figures with a provenance footer; `verify_numbers` re-derives every reported number.
5. **Validation before test, enforced.** Tuning commands refuse the test cohort
   (`select-prompt` already does).

### 9.2 Components

```
sources/     ACL Anthology + arXiv metadata (first-appearance dates), PwC archive, GROBID client
corpus/      cohort assignment vs model cutoffs, manifest, datasheet
extract/     TEI -> Section objects (header, page span, element type); structural seal
annotate/    gold schema v2, double-annotation workflow, agreement, adjudication log
catalogue/   versioned entity catalogue with per-entry source; CI source check
conditions/  pure builders: paper -> input text for T, I, I+M, I+R, I+M+R, I+M~
redact/      names, citations -> [CIT], numbers, table/figure sentences
audit/       fail-closed leak gate: names, aliases, bib keys, structural signals
models/      provider adapters (Gemini, OpenAI-compatible incl. vLLM/Ollama, Anthropic);
             async, rate limits, budget cap, structured output, request-hash cache
runs/        spec -> run matrix -> resumable executor; prereg hash check
score/       entity linker, validated matcher, ranked + set metrics, substitution share
judge/       LLM jury, calibration against human ratings
analysis/    GLMM (statsmodels), cluster bootstrap, Bayesian intervals, TOST, power,
             variance decomposition, figures/tables, verify_numbers
store/       DuckDB over Parquet: append-only rows with full provenance columns
```

### 9.3 The run-matrix row
Each generation is one row: paper, cohort, condition, model, model version, prompt ID, sample index,
temperature, input hash, input length, redaction count, audit status, raw response, parsed design,
latency, token usage, cost, timestamp. Scores and judgements are separate tables joined by row ID,
so re-scoring never touches generations.

### 9.4 What carries over from v1
Manifest/naming layer, content-hash caching, the `--allow-generate` gating model, provenance stamps,
Pydantic schemas (extended), the leak-gate's normalisation rules, `exdeval.eval.stats`,
`decontaminate`, `variance`, `select-prompt` and `agreement`. The frozen v1 record is untouched and
remains the seen-cohort baseline.

### 9.5 Testing
Unit and property-based tests for redaction and audit (e.g. "no gold name survives any input"
generated over random gold/text pairs); golden tests for TEI parsing; statistics checked against
reference implementations on fixed data; an end-to-end run on the validation cohort with mocked
providers in CI.

## 10. Traceability: question → evidence → component

| RQ | Data | Conditions | Metric | Analysis | Components |
|---|---|---|---|---|---|
| RQ1 | Unseen | I | R-Precision vs reference strategies | GLMM contrasts vs anchors | conditions, score, analysis |
| RQ2 | Unseen | I, I+M, I+M̃ | R-Precision; TOST for datasets | Contrast I+M − I+M̃ | conditions, redact, analysis |
| RQ3 | Seen + unseen | T, I, I+M, I+R | R-Precision; probe AUC vs infini-gram | Condition × cohort interaction | corpus, sources, audit |
| RQ4 | Unseen | I, I+R | R-Precision; substitution share | I+R − I contrast; substitution GLMM | score, analysis |
| RQ5 | 90 rated designs | all | Expert trust; α; jury–human α | Spearman with bootstrap CI; α | judge, annotate |
| RQ6 | All | all | All of the above per model/prompt | Interactions with model; variance decomposition | models, runs |

## 11. Phases and gates

| Phase | Output | Gate to proceed |
|---|---|---|
| 0 | This design + pre-registration draft | Supervisor sign-off |
| 1 | Unseen cohort selected by date rule; GROBID extraction; double annotation | Annotator α ≥ .67 on validation |
| 2 | Pipeline v2 on the validation cohort; catalogue; matcher validation; prompt parse rates | Audit leak rate reported; matcher precision ≥ .95 |
| 3 | Freeze inputs; record pre-registration hash | Hash in run log |
| 4 | Test-cohort runs within budget | All cells complete or exclusions logged |
| 5 | Human ratings + jury calibration | Rater α reported |
| 6 | Pre-registered analysis, then a separate exploratory section | `verify_numbers` passes |

## 12. Threats to validity (v2)

- **Residual contamination** through preprints or post-cutoff training updates: mitigated by the
  first-appearance rule and margin, measured by condition T, verified for one model by infini-gram.
- **Gold subjectivity**: two annotators, α reported; core/peripheral separates disputed tails.
- **Domain:** NLP only; claims are limited to NLP venues.
- **Single-reference scoring**: acceptable-alternative rate (§7) quantifies what strict scoring misses.
- **Jury bias**: used only if calibrated; cross-family judges only.
- **Cost-driven reductions**: any reduction from §5 is recorded with its effect on power.

## References

- Barr, D. J., Levy, R., Scheepers, C., & Tily, H. J. (2013). Random effects structure for confirmatory hypothesis testing: Keep it maximal. *Journal of Memory and Language*, 68(3).
- Bavaresco, A., et al. (2024). LLMs instead of human judges? A large scale empirical study across 20 NLP evaluation tasks. arXiv:2406.18403.
- Bowyer, S., Aitchison, L., & Ivanova, D. R. (2025). Position: Don't use the CLT in LLM evals with fewer than a few hundred datapoints. *ICML 2025*, PMLR 267.
- Card, D., et al. (2020). With little power comes great responsibility. *EMNLP 2020*.
- Cheng, J., et al. (2024). Dated data: Tracing knowledge cutoffs in large language models. *COLM 2024*.
- Dror, R., Baumer, G., Shlomov, S., & Reichart, R. (2018). The hitchhiker's guide to testing statistical significance in natural language processing. *ACL 2018*.
- Gebru, T., et al. (2021). Datasheets for datasets. *Communications of the ACM*, 64(12).
- Golchin, S., & Surdeanu, M. (2024). Time travel in LLMs: Tracing data contamination in large language models. *ICLR 2024*.
- Hripcsak, G., & Rothschild, A. S. (2005). Agreement, the F-measure, and reliability in information retrieval. *JAMIA*, 12(3).
- Jain, N., et al. (2024). LiveCodeBench: Holistic and contamination free evaluation of large language models for code. arXiv:2403.07974.
- Järvelin, K., & Kekäläinen, J. (2002). Cumulated gain-based evaluation of IR techniques. *ACM TOIS*, 20(4).
- Kon, P. T. J., et al. (2026). EXP-Bench: Can AI conduct AI research experiments? *ICLR 2026*.
- Krippendorff, K. (2004). *Content Analysis: An Introduction to Its Methodology* (2nd ed.). Sage.
- Liu, J., et al. (2024). Infini-gram: Scaling unbounded n-gram language models to a trillion tokens. *COLM 2024*.
- Lopez, P. (2009). GROBID: Combining automatic bibliographic data recognition and term extraction for scholarship publications. *ECDL 2009*.
- Madaan, L., et al. (2024). Quantifying variance in evaluation benchmarks. arXiv:2406.10229.
- Miller, E. (2024). Adding error bars to evals: A statistical approach to language model evaluations. arXiv:2411.00640.
- Mizrahi, M., et al. (2024). State of what art? A call for multi-prompt LLM evaluation. *TACL*, 12.
- Nosek, B. A., et al. (2018). The preregistration revolution. *PNAS*, 115(11).
- Oren, Y., et al. (2024). Proving test set contamination in black-box language models. *ICLR 2024*.
- Panickssery, A., Bowman, S. R., & Feng, S. (2024). LLM evaluators recognize and favor their own generations. *NeurIPS 2024*.
- Roberts, M., et al. (2024). To the cutoff... and beyond? A longitudinal perspective on LLM data contamination. *ICLR 2024*.
- Sclar, M., et al. (2024). Quantifying language models' sensitivity to spurious features in prompt design. *ICLR 2024*.
- Verga, P., et al. (2024). Replacing judges with juries: Evaluating LLM generations with a panel of diverse models. arXiv:2404.18796.
- Zhao, Y., et al. (2025). AbGen: Evaluating large language models in ablation study design and evaluation for scientific research. *ACL 2025*.
- Zheng, L., et al. (2023). Judging LLM-as-a-judge with MT-Bench and Chatbot Arena. *NeurIPS 2023 Datasets and Benchmarks*.
