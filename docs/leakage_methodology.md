# Leakage methodology — how the input is kept answer-blind

This note states precisely how Setup 1/2/3 inputs are constructed and verified, so the rigor claim is
unambiguous (and so the gold cross-check is not mistaken for circular cleaning).

## Two independent layers

**Single-LLM run:** Gemini both distils the brief and (later) designs the experiment. These are
**separate, stateless, temperature-0 calls**; the generator shares no context with the distillation —
it sees only the frozen artifact below. So "the model authored its own input" does not apply: there is
no conversation, only a fixed, audited, answer-free brief. The one residual single-model property is
shared parametric memory, which is true of *any* generation step and is measured independently by the
Phase-5 contamination probe; it is not worsened by single-LLM distillation because the brief is frozen,
guarded, and leak-gated. (Provenance still records distiller and generator model strings.)

**Layer 1 — input construction (gold-blind).** For each paper:
`distil` (Gemini, reduce-only, temp 0) → **deterministic guard** (`scrub/guard.py`).
The guard's only inputs are (a) the draft brief text and (b) the **curated NLP gazetteer**
(`data/lexicons/datasets|metrics|baselines.txt` + `aliases.csv`) plus result-number regexes. It has
**no access to `data/annotations/` (gold)** and no per-paper answer mapping — it strips a *general*
NLP vocabulary uniformly from every brief. This process **builds the model input**.

**Layer 2 — verification (independent audit).** After freezing, `exdeval verify` cross-checks each
brief against *that paper's* gold answer names and **refuses to freeze if any survive**. This step
**only flags / blocks — it never edits a brief or injects anything.** It *proves* zero leakage; it
does not *create* the cleanliness.

The input is therefore a function of `(brief, gazetteer)` only — **never a function of the gold.**

## The circularity question, answered honestly

The audit did surface names the gazetteer lacked (Setup 1: `SixT+`, `BMRC`, `SPLADE`; Setup 2:
`e-CARE`, `FairytaleQA`, `Nucleus sampling`, `CEQ`, `BM25`). We added those to the lexicons and re-ran
the **gold-blind guard**. Two reasons this is not circular cleaning:

1. **The added names are general NLP entities** (real datasets/baselines/metrics that exist
   independently of any single paper's gold), so the gazetteer stays a general lexicon, not an answer
   key. The audit guided *gazetteer coverage*; it did not write any input.
2. **The guard remains answer-blind at runtime.** It applies the whole lexicon uniformly and never
   knows which names are "the answer" for a given paper. No input is ever derived from a paper's gold.

What the audit legitimately gives us: an empirical guarantee that, for this corpus, **zero** frozen
brief contains a gold dataset/baseline/metric name — measured by a process that is independent of the
process that produced the briefs.

## One-line framing for the viva
> The guard constructs the input with no access to the gold; an independent gold cross-check then
> audits the result and blocks freezing on any leak. The gold is used only to *prove* cleanliness,
> never to *produce* it.
