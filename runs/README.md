# Controlled repeat runs

`phase1/` is a read-only snapshot of the frozen inputs, generations, configuration and reports
used by the paper before the repeat experiment.

`phase2/` uses the same frozen inputs, annotations, manifest, lexicons, model names and prompt
versions, but writes to an independent generation directory, cache and reports directory. This
keeps the repeat generation from overwriting or replaying Phase 1.

The repeat and probe are complete. Start with
`phase2/results/reports/README_FINDINGS.md`, then inspect `phase1_vs_phase2.json` for the
full paired comparison and `contamination_probe.json` for per-paper probe results. The one
syntax-only repair required by the provider response is preserved with raw text and hashes
under `phase2/debug/`; no experimental-design content was changed.
