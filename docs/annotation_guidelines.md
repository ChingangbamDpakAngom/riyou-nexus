# Annotation guidelines

This document answers a specific methodological question: *how is the gold annotation done?* It is the methodology write-up; the mechanical
how-to (file locations, CLI commands, JSON shape) lives in
[`annotation_guide.md`](annotation_guide.md) and is not repeated here.

## Who annotates, and from what

Every gold record — all 50 test-set papers (`data/annotations/`) and all 10 validation-set papers
(`data-validation/annotations/`, see [`validation_set.md`](validation_set.md)) — is annotated by a
single human annotator (the project author), reading **only the paper's own Experiments/Results
section**: the table(s) and surrounding text where the authors report what they actually ran.

**No LLM is involved in producing gold, at any stage.** This is deliberate, not an oversight: the
system under evaluation is an LLM, so if gold were LLM-assisted the evaluation would partly be
checking a model's design extraction against another model's design extraction — the same failure
mode the leak-gate exists to prevent, just moved upstream. Gold is fully manual so it is an
independent ground truth, not a second sample from the same distribution.

Gold for a paper is written **before** that paper's briefs are ever frozen or generated
(`exdeval verify --freeze` enforces this structurally — see the leak-gate contract in
`annotation_guide.md` §5) and the experimental section itself is never extracted into the
model-facing sections in the first place (`sections_path` output has no experimental-section key;
see `artifacts.load_sections`). Gold and the pipeline's view of the paper are sealed apart at two
independent points, not just by policy.

## What counts as a dataset / baseline / metric

Three categories are scored today (`significance_tests` stays empty across every existing gold
file — schema note: it "stays empty until backfilled," not a per-paper omission):

- **Datasets** — named corpora/benchmarks the paper trains and/or evaluates on. A dataset the
  paper only cites in related work, without running on it, is not annotated.
- **Baselines** — prior systems the paper compares against in its main results table. The paper's
  **own proposed model is never a baseline of itself** — only competing/prior methods count.
  Ablation variants of the proposed model (`Ours w/o X`, `-attention`, etc.) are not separate
  baselines either; they describe the same system, not a different one.
- **Metrics** — evaluation metrics actually reported alongside results in the experimental
  section. A metric named only in a footnote or appendix without a reported number is not
  annotated.

Implementation/hyperparameter details (learning rate, batch size, optimizer) are never annotated
as any of the above — they're neither a dataset, baseline, nor metric.

## Naming (`name` is the only scored field)

- Use the **canonical surface form** the paper itself uses most often in its results table —
  not an abbreviation the paper never actually writes, and not a name borrowed from a different
  paper's convention for the same resource.
- **Suffixes are discriminating.** `ROUGE-1`, `ROUGE-2`, `ROUGE-L` are three separate items;
  annotate each variant the paper reports, never collapse them to one `ROUGE` entry.
- **One canonical spelling per gold entry — aliases are handled at scoring time, not in gold.**
  If a resource has multiple surface forms across the corpus (`CNN/DailyMail` vs `CNNDM`), gold
  records the one this paper uses; `data/lexicons/aliases.csv` is where equivalent spellings are
  taught to the matcher. Do not hedge by writing two names into one gold entry.
- `citation` and `details` are best-effort, human-rubric-only context (never scored, never
  matched) — see `examples/gold_annotation_example.json` for the intended level of detail.

## Reliability — current limitation, and the mitigation in place

Gold is single-annotated: there is no second independent annotator, so no formal inter-annotator
agreement (Cohen's κ) exists yet. This is a known, documented limitation, not a hidden one — it
belongs in the report's limitations section alongside the contamination statement (§7 / thesis
§6.6), not glossed over.

**Mitigation:** a self-consistency check — re-annotating a random ~10% subsample after a gap and
comparing to the original — is the practical substitute available to a single annotator, and
should be run and its agreement rate reported before the report cites annotation quality as a
strength. If a second rater becomes available (e.g. Abrar, already engaged for the human-eval
side — see `docs/annotation_guide.md` and the C3 item in `HANDOFF.md`), a real Cohen's κ on a
small shared subsample would upgrade this from mitigation to a proper reliability figure — worth
raising with them opportunistically, not a blocker for anything currently in flight.

**Measuring it:** the second annotator writes `{stem}.json` files in the same schema to a separate
folder, without seeing the primary gold; `exdeval agreement --other <folder>` then reports
pairwise F1 per category under the scoring matcher. Pairwise F1 rather than Cohen's κ, because
κ needs a closed set of negative items and a list of names has none.

## Worked example

See [`examples/gold_annotation_example.json`](../examples/gold_annotation_example.json) for a
complete annotated record, including the ROUGE-1/2/L suffix case above.
