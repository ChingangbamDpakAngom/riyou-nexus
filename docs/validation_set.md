# Validation set — separate from the 50-paper gold test set

Addresses Prof. Ehud's 2nd-marker point: prompt/guard design must never be tuned
against the scored test set. This document records a held-out corpus reserved for
that purpose, and the isolation contract that keeps the two sets from mixing.

## What this is

10 ACL 2022 (Volume 1, Long Papers) papers, same venue/year as 22 of the 50 gold
test papers, chosen to be topically diverse (text generation, reasoning, word
identification, dialog, summarization, NMT, dialogue disentanglement, emotional
support conversation, recommendation) and to **not overlap** with any of the 50
anthology IDs already in `data/manifest.csv`.

| # | Title | Anthology ID |
|---|-------|--------------|
| 1 | Rare Tokens Degenerate All Tokens | 2022.acl-long.3 |
| 2 | Learning to Imagine: Integrating Counterfactual Thinking in Neural Discrete Reasoning | 2022.acl-long.5 |
| 3 | Domain Adaptation in Multilingual and Multi-Domain Monolingual Settings for Complex Word Identification | 2022.acl-long.6 |
| 4 | UniTranSeR: A Unified Transformer Semantic Representation Framework for Multimodal Task-Oriented Dialog System | 2022.acl-long.9 |
| 5 | TopWORDS-Seg | 2022.acl-long.13 |
| 6 | Discriminative Marginalized Probabilistic Neural Method for Multi-Document Summarization of Medical Literature | 2022.acl-long.15 |
| 7 | CipherDAug: Ciphertext Based Data Augmentation for Neural Machine Translation | 2022.acl-long.17 |
| 8 | Structural Characterization for Dialogue Disentanglement | 2022.acl-long.23 |
| 9 | MISC: A Mixed Strategy-Aware Model Integrating COMET for Emotional Support Conversation | 2022.acl-long.25 |
| 10 | QuoteR: A Benchmark of Quote Recommendation for Writing | 2022.acl-long.27 |

## Isolation contract

The pipeline is one-corpus-per-clone by default (`docs/annotation_guide.md`), so
this validation set runs through a **separate config**, `config.validation.yaml`,
pointing every path at `data-validation/` instead of `data/`:

- `validation_papers_list.csv` — the paper list (repo root, tracked; public
  references only, no gold).
- `config.validation.yaml` — paths repointed to `data-validation/{papers,sections,
  annotations,inputs,generations}`, separate manifest and generation cache.
  Reuses `data/lexicons/` (name lists only, not scoring data).
- `data-validation/` — same per-user-data gitignore treatment as `data/`: PDFs and
  manifest/annotations/sections contents are local-only, placeholders tracked.

Built 2026-07-20: manifest built, all 10 PDFs downloaded, sections extracted
(`python scripts/load_corpus.py --config config.validation.yaml --list
validation_papers_list.csv --bootstrap` then `exdeval --config
config.validation.yaml extract`) — both steps are local/offline, no LLM calls.

## What it is (and isn't) used for

**Is:** the designated corpus for any future prompt wording, guard-rule, or
lexicon changes. If Setup 1/2/3 prompts are ever revised, the check is run here
first, never against the 50 gold test papers.

**Is not:** scored. This set is never referenced by `results/reports/`, never
included in `results/reports/*_metrics.json`, and gold annotations for it (once
written) are only ever consulted for prompt sanity-checking, never for a headline
number.

**Retrospective note on the existing prompts:** Setups 1-3's prompts and guard
rules were finalized before this validation set was built (2026-07-20, after all
three setups had already run and been scored). Their design was driven by the
leak-gate contract (`docs/leakage_methodology.md`) and structural rules (name-only
scoring, distil-then-guard), not by iterating against gold answers in the 50-paper
test set — but there was no separate held-out set actively in use during that
design phase either. This document is the mechanism that closes that gap for any
future iteration and gives an honest, citable answer if asked at viva: *"a
dedicated validation set, disjoint from the scored test papers, now exists and any
future prompt change is checked here first."*

## Gold annotation status

Done (2026-07-20). All 10 papers annotated by hand, written to
`data-validation/annotations/{stem}.json`, following the schema in
`src/exdeval/schemas.py` / `examples/gold_annotation_example.json`.
`build_manifest.py --config config.validation.yaml` confirms gold-authority mode
with all 10 stems aligned. 157 dataset/baseline/metric names total across the
set; no `significance_tests` entries, matching the 50-paper gold set's own
convention (that field stays empty project-wide, per the schema's docstring).

**Done (2026-07-20):** annotation methodology written up in
[`annotation_guidelines.md`](annotation_guidelines.md) — applies identically to
this set and the 50-paper test set. This closes C5.
