# DeepSeek cross-generator replication: findings

## Scope

This is a controlled cross-generator replication on the exact frozen inputs and prompts used in the
published Gemini experiment. It is not a full DeepSeek pipeline: the Setup 1 brief remains the
published Gemini-distilled brief. No annotations, extraction, distillation, leak-gating or prompt
definitions were changed.

- Generator: `deepseek-v4-flash`, thinking disabled, temperature 0, JSON mode.
- Primary generations: S1=50, S2=49, S3=50 (149 total; 149/149 schema-valid).
- Identity-only contamination probe: 50/50 schema-valid.
- Total recorded usage: 362,200 tokens (315,169 primary; 47,031 probe).
- Locked protocol: `PROTOCOL.md`; full deterministic statistics:
  `results/reports/cross_generator_analysis.json`.

## Primary automatic results

Micro-F1 under the unchanged matcher (threshold .82):

| Model | Setup | Datasets | Baselines | Metrics |
|---|---:|---:|---:|---:|
| Gemini 2.5 Flash | S1 | .252 | .154 | .263 |
| Gemini 2.5 Flash | S2 | .259 | .151 | .327 |
| Gemini 2.5 Flash | S3 | .247 | .085 | .323 |
| DeepSeek V4 Flash | S1 | .304 | .205 | .362 |
| DeepSeek V4 Flash | S2 | .290 | .244 | .448 |
| DeepSeek V4 Flash | S3 | .316 | .220 | .361 |

Within DeepSeek, S2-S1 mean per-paper F1 was -.013 for datasets, +.037 for baselines and +.085 for
metrics. No Friedman omnibus or paired context contrast remained significant after Holm correction.
Accordingly, the replication does not establish a general context effect within DeepSeek.

DeepSeek exceeded Gemini micro-F1 in every setup/category cell. In paired per-paper tests, four of
nine cross-model differences survived Holm correction: S2 baselines (mean difference +.099,
adjusted p=.0031), S2 metrics (+.112, adjusted p=.0364), S3 datasets (+.102, adjusted p=.0485), and
S3 baselines (+.132, adjusted p=.0009). The other five comparisons were not significant after family
correction.

None of the nine model-by-context difference-in-differences tests survived Holm correction. The
supported conclusion is therefore that DeepSeek achieved higher fidelity in several conditions,
not that the two generators respond differently to context amount or type.

## Contamination and robustness

The closed-book probe supplied only title, authors, venue, year and Anthology ID. At the unchanged
mean-F1 >= .5 threshold, 7/50 DeepSeek papers were flagged (Gemini Phase 2: 9/50). DeepSeek
closed-book micro-F1 was .277 for datasets, .305 for baselines and .414 for metrics. These flags are
evidence consistent with identity recall or strong bibliographic cues; they are not proof of
training-data membership and were not removed from the primary analysis.

DeepSeek remained above Gemini in all nine micro-F1 cells at matcher thresholds .75, .82 and .90.
All nine macro-F1 differences also remained positive after excluding each model's own flagged papers
and after excluding the 11-paper union of flags. Leave-one-out ranges, exploratory ACL/AACL splits
and all threshold/exclusion values are preserved in the machine-readable analysis report.

## Defensible conclusion

Changing the generator materially changed absolute design-fidelity scores, so the original findings
are not model-independent. DeepSeek performed better than the repeated Gemini run in all nine
aggregate cells, with corrected paired evidence in four. However, the preregistered interaction tests
were null, so the study cannot claim that generator choice changes the effect of context. This is a
useful boundary result and strengthens the paper through external model replication without
new human-subject activity or new annotation.
