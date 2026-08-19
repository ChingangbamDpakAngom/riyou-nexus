# DeepSeek cross-generator replication protocol

Status: locked before the first DeepSeek API call.

## Research question

Does the effect of supplied context on experimental-design fidelity replicate when the generator
changes from Gemini 2.5 Flash to DeepSeek, with every frozen input and prompt held constant?

## Design

- Factor 1: generator (`gemini-2.5-flash`, existing; `deepseek-v4-flash`, new).
- Factor 2: context (S1 idea, S2 methodology, S3 related work).
- S1/S3 use N=50; S2 uses the existing leak-gated N=49 exclusion.
- DeepSeek consumes the exact published frozen inputs and versioned prompts.
- No extraction, distillation, guard, freeze, annotation or prompt stage is rerun.
- DeepSeek thinking mode is disabled, temperature is 0, and JSON mode is enabled.
- New generations, cache, probe outputs and reports are isolated under this directory.

The design is therefore a cross-generator replication, not a full end-to-end DeepSeek pipeline:
the S1 frozen brief was produced by the published Gemini distillation stage.

## Predeclared pilot

The pilot uses the lowest, median and highest mean Setup-1 F1 papers in the published report:

1. `11_FewNLU_Benchmarking_State-of-the-Art_Methods_for_Few-Shot`
2. `13_TableFormer_Robust_Transformer_Modeling_for_Table-Text`
3. `36_SummVD_An_efficient_approach_for_unsupervised`

Each is run under S1/S2/S3: nine calls maximum. Proceed to the full run only if all nine records are
schema-valid after the configured retry, provenance identifies DeepSeek, no published artefact was
modified, and the complete offline test/lint suite passes.

## Primary run and contamination audit

- Generate S1=50, S2=49 and S3=50 DeepSeek records (149 total; pilot cache hits included).
- Run the identity-only closed-book probe for all 50 papers (50 calls).
- Preserve the published threshold of mean F1 >= .5 for a contamination-risk flag.
- Never remove flagged papers from the primary analysis.

## Analysis specified before results

1. Within DeepSeek: micro P/R/F1; per-paper F1; Friedman omnibus; paired two-sided Wilcoxon tests;
   Holm correction; paired bootstrap confidence intervals; median differences; win/tie/loss counts.
2. Cross-model: paired Gemini-DeepSeek differences for each setup/category, with paired bootstrap
   intervals, two-sided Wilcoxon tests and Holm correction across the nine comparisons.
3. Interaction: paired difference-in-differences for S2-S1, S3-S1 and S3-S2 by category, tested by
   sign-flip permutation and paired bootstrap intervals, with the family declared explicitly.
4. Robustness: leave-one-paper-out estimates; matcher-policy sensitivity; exclusions based on each
   model's probe flags and their union; exploratory ACL/AACL splits.

All null, contradictory and model-specific results will be reported. No endpoint, threshold or
comparison will be changed after inspecting DeepSeek outcomes.

## Stop rules

- Do not proceed if the requested model identifier is unavailable; revise the protocol first and
  record the exact available identifier before any substantive run.
- Stop if more than one pilot record remains invalid after the configured retry.
- Stop if any command targets the published Gemini generation or report directories.
- Retain the already-approved release if complete results are not stable by 18 August 2026.
