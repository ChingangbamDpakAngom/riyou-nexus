# Running the benchmark on your own corpus

End-to-end procedure for pointing `exdeval` at a paper list that is not the shipped fifty.
`README.md` covers loading a list and extracting sections; this document covers the whole
path, including the three steps that are easy to skip and that fail *quietly* when skipped.

**`run_all_setups.py` is the last step, not the process.** Run it first on a fresh corpus
and it fails immediately: the download stage resolves filenames through a manifest that does
not exist yet. Work through the steps below in order.

## What the code does for you, and what it does not

| Stage | Automated | Needs |
|---|---|---|
| Paper list → manifest → PDFs | yes | network access |
| PDFs → section JSON | yes | — |
| **Gold annotations** | **no — human, irreducible** | domain knowledge |
| Guard, leak-gate, freeze | yes | gold must already exist |
| Distil, generate | yes | API keys; real cost |
| Score, compare | yes | gold |

The gold annotations are the wall. Nothing here can produce them, and the leak-gate cannot
run without them: it works by proving no gold term survives in the model's input, so with no
gold there is nothing to prove. Expect the annotation effort to dominate the schedule.

## 1. Install, and prove the install

Python 3.11 or newer, from the repository root:

```bash
python -m venv .venv && .venv/Scripts/activate && pip install -e ".[dev]"
```

On macOS or Linux the activation line is `source .venv/bin/activate`.

```bash
pytest
```

The suite is offline — no network, no keys. If it does not pass, stop here; every later
stage assumes this one worked.

## 2. Write the paper list

A markdown table or a CSV. Each row needs a title and something fetchable: an
`Anthology Page` or a `Direct PDF` URL. A `Direct PDF` column makes the loader work for
**any** source, not only the ACL Anthology. `test_corpus_10_papers.md` is a working template.

Two rules the parser enforces:

- **Serials must be unique.** The `#` column becomes `paper_id`, the join key for every
  artifact.
- **Only tables with a corpus header are read.** A summary table or a changelog below your
  corpus is ignored rather than parsed as papers.

Include an anthology ID or landing page wherever you can. That field is what the loader
cross-checks to prove each downloaded PDF is filed under the right name (step 4). With only
a bare PDF URL there is nothing to compare against and the check stays silent.

## 3. Load the list

```bash
python scripts/load_corpus.py --list my_papers.md
```

Builds `data/manifest.csv` from that same list, then downloads each PDF to
`data/papers/{stem}.pdf`. Add `--no-download` to build the manifest alone and inspect it
first.

Read the log. It should report `Parsed N papers from <your list>` with your paper count. If
a second list appears, or the manifest row count is not yours, stop — the manifest and the
downloads have come from different sources.

Downloads are idempotent: an existing file is skipped. After a bad run, clear the artifacts
or the next run will keep them.

```bash
rm -f data/papers/*.pdf data/sections/*.json data/manifest.csv
```

Transient failures are logged as `FAIL <stem>: Server disconnected` and the loop continues.
Count the PDFs against your list before moving on; there is no retry loop.

## 4. Verify that filenames match contents

```bash
python -c "import pdfplumber,glob;[print(f.split(chr(92))[-1][:46],'->',' '.join((pdfplumber.open(f).pages[0].extract_text() or '').split())[:55]) for f in sorted(glob.glob('data/papers/*.pdf'))]"
```

Each line prints a filename and the title on that PDF's first page. They must correspond,
for every paper.

The loader refuses to write when a manifest row contradicts the paper being fetched
(`manifest mismatch at paper_id N`), so a mismatch should be impossible. Check anyway on a
new corpus: that guard can only fire when anthology IDs are present on both sides.

## 5. Extract sections

```bash
python -m exdeval.cli extract
```

One JSON per paper into `data/sections/`. The paper's experimental section is located only
so the extractor knows where the other sections end, and is then **never written to disk** —
that seal is the first of the three leakage-safety layers.

A `tesseract is not installed` warning means a page needed OCR and was skipped. It is a
handled fallback, not a failure.

## 6. Write the gold annotations

One `data/annotations/{stem}.json` per paper, recording the datasets, baselines and
evaluation metrics that paper actually used, under the authors' exact surface names. Surface
form carries the answer here — `ROUGE-1` and `ROUGE-L` are different metrics — so do not
normalise them away.

- Template: `examples/gold_annotation_example.json`
- Schema: `src/exdeval/schemas.py`
- Protocol and the judgement calls it involves: `docs/annotation_guide.md`

## 7. Rebuild the manifest so gold names become canonical

```bash
python scripts/build_manifest.py --list my_papers.md
```

Before gold exists, stems are derived from titles (bootstrap mode). Once
`data/annotations/` is populated the gold filenames take over as the naming authority and
every artifact re-joins on them.

**Pass `--list`.** Without it, `build_manifest` reads `paths.corpus_list` from `config.yaml`
and rebuilds the manifest for a different corpus.

## 8. Extend the gazetteer for your domain

`data/lexicons/` holds 277 entries — datasets, baselines, metrics and aliases, drawn from
**NLP**. The answer-blind guard strips exactly what it can recognise.

On a corpus from another field the guard will not recognise that field's resource names, so
it will not strip them, so answers survive into the model's input and the resulting scores
are inflated. Nothing warns you: the audit reports zero flags because it is checking against
a gazetteer that does not know the terms.

Add your domain's names to `datasets.txt`, `baselines.txt` and `metrics.txt` (one per line;
duplicates are harmless, they are de-duplicated on load) and any surface variants to
`aliases.csv` (`canonical,variant`) **before** freezing any input.

Then read the audit after freezing:

```bash
python -m exdeval.cli strip-report --setup 1
```

A corpus where almost nothing was stripped is a warning sign, not a clean bill of health.

## 9. Point the configuration at your list

`run_all_setups.py` has no `--list` flag; it reads `paths.corpus_list` from `config.yaml`.
Set it to your list, or every stage from here on quietly uses the shipped fifty.

## 10. Add keys, then run

The model stages need credentials in `.env`. `.env.example` holds variable **names only** —
no values, and none should ever be committed.

Run once *without* permission first and confirm the refusal:

```bash
python run_all_setups.py
```

It should decline the gated stages and exit non-zero. That refusal is a feature; watching it
work costs nothing, and discovering it does not work is expensive.

Then:

```bash
python run_all_setups.py --allow-generate
```

| Variant | Effect |
|---|---|
| `--setups 1` | one setup at a time |
| `--start eval` | re-score existing generations, no API cost |
| `--compare-only` | rebuild only the cross-setup comparison |
| `--continue-on-error` | keep going when one setup is not ready |

For a single setup the installed console command `exdeval run --setup N` does the same work.

## Outputs

| File | What it holds |
|---|---|
| `results/reports/setup{N}_metrics.json` | per-category and per-paper precision, recall, F1 |
| `results/reports/setup{N}_strip_report.csv` | per-paper guard-strip and leak-gate audit |
| `results/reports/setup1_vs_setup2_vs_setup3.json` | three-way comparison with deltas |

## Troubleshooting

| Symptom | Cause |
|---|---|
| `paper_id N not in manifest` | manifest missing, or built from a different list — redo step 7 with `--list` |
| `manifest mismatch at paper_id N` | the manifest describes another corpus; the loader refused rather than mislabel a file. Rebuild it for this list |
| Two lists named in the load log | `--list` is not reaching the manifest builder — you are on a pre-fix version |
| Downloads skipped, stale files kept | `download_all` skips existing files; clear `data/papers/` |
| Audit shows almost nothing stripped | the gazetteer does not cover your domain — step 8 |
| Gated stage refused | expected without `--allow-generate` |

## Cost and care

`distil` and `generate` call paid APIs once per paper per setup: three setups over fifty
papers is three hundred model calls. Run one setup over a handful of papers first and
confirm the outputs look sane before committing to a full run.

The offline slices — extract, freeze, the audits, scoring and the comparison — cost nothing
and can be repeated freely.
