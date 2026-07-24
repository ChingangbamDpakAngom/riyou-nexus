# Bring your own corpus + gold annotations

This repo ships **code, config, lexicons, and headline reports** — not paper PDFs or gold answers.
Each user supplies their own. This guide covers the whole bring-your-own-data flow: a paper list in,
downloaded PDFs and (your) gold annotations, scored designs out.

> **One corpus per clone.** The pipeline reads and writes `data/` in place. To work on a
> second corpus, use a separate clone — don't point the loader at a clone whose `data/`
> already holds a corpus you care about.

Nothing here is shared via GitHub: your paper list, PDFs, gold, and every derived artifact under
`data/` are git-ignored (see `.gitignore` → "Bring-your-own-data"). Only the folder placeholders
(`.gitkeep`) are tracked.

---

## 1. Provide a paper list

Point the loader at a list of papers in **Markdown** (a GitHub-flavoured table, like the shipped
`corpus_papers_list.md`) or **CSV** (same column names). The format is detected from the extension.

Columns (order-independent; header matching is case-insensitive and ignores spaces/underscores):

| Column            | Aliases                                  | Required?                    | Meaning |
|-------------------|------------------------------------------|------------------------------|---------|
| `#` / `id`        | `paper_id`, `no`                         | optional (defaults to order) | integer serial = the join key |
| `Title`           | `paper`                                  | recommended                  | used to name a fresh corpus |
| `Authors`         | `author`                                 | optional                     | split on `,`/`;`/` and ` |
| `Anthology Page`  | `anthology`, `anthology_id`, `acl`, `url`| one of these **or** Direct PDF | landing URL → anthology id |
| `Direct PDF`      | `pdf`, `pdf_url`, `pdf_link`             | one of these **or** Anthology | explicit PDF URL (any source) |

A **Direct PDF** URL is fetched verbatim, so the loader works for **any** source, not just ACL
Anthology. A minimal CSV example is in [`examples/corpus_list_example.csv`](../examples/corpus_list_example.csv).

## 2. Load the corpus (one command)

```bash
python scripts/load_corpus.py --list corpus_papers_list.md
# or a CSV, or your own file:
python scripts/load_corpus.py --list examples/corpus_list_example.csv
```

This (a) parses the list, (b) builds `data/manifest.csv` (the join table), and (c) downloads each PDF
to `data/papers/{stem}.pdf` (idempotent — present files are skipped). Use `--no-download` to build the
manifest only, `--bootstrap` to force title-derived names (see below).

Then extract sections:

```bash
exdeval extract          # data/papers/*.pdf → data/sections/{stem}.json
```

## 3. The naming authority (`stem`) — why two modes

Every artifact is named `{stem}.{ext}`. The **stem is the single source of truth**, and the integer
serial before its first underscore is the `paper_id` join key.

- **Bootstrap (fresh corpus, no gold yet).** With no gold to name from, `build_manifest` derives the
  stem from the title: `{serial:02d}_{TitleWords}` (e.g. `01_BRIO_Bringing_Order_to_Abstractive_Summarization`).
  This lets you download + extract before annotating anything.
- **Gold-authority (once gold exists).** When `data/annotations/` holds gold `*.json`, the gold
  **filename** (minus `.json`) becomes the canonical stem, and `build_manifest` verifies every corpus
  serial matches a gold serial exactly (it aborts on any mismatch rather than guessing).

Keep your gold filenames equal to the bootstrap stems and the two modes agree. Rebuild any time with:

```bash
python scripts/build_manifest.py            # gold-authority when gold exists, else bootstrap
python scripts/build_manifest.py --bootstrap  # force title-derived stems
```

## 4. Write gold annotations

Gold is **human-only, read-only, and never enters any model input.** One JSON file per paper at
`data/annotations/{stem}.json`, matching the schema in `src/exdeval/schemas.py`. A complete, annotated
template is in [`examples/gold_annotation_example.json`](../examples/gold_annotation_example.json).

For the methodology behind *how* annotation is done — decision rules for what counts as a
dataset/baseline/metric, naming conventions, and the reliability limitation — see
[`annotation_guidelines.md`](annotation_guidelines.md). This section stays the mechanical how-to.

Shape:

```jsonc
{
  "paper_id": 1,
  "title": "...",
  "authors": ["..."],
  "year": "2022",
  "anthology_id": "2022.acl-long.207",
  "link": "https://aclanthology.org/2022.acl-long.207/",
  "experimental_design": {
    "datasets":  [{ "name": "...", "citation": "...", "details": "..." }],
    "baselines": [{ "name": "...", "citation": "...", "details": "..." }],
    "metrics":   [{ "name": "...", "citation": "...", "details": "..." }],
    "significance_tests": []
  }
}
```

Rules that matter for scoring:

- **`name` is the only scored field.** `citation` and `details` feed the human rubric / error analysis
  and are never matched. Keep `name` to the canonical surface form the paper uses.
- **Suffixes discriminate.** `ROUGE-1`, `ROUGE-2`, `ROUGE-L` are three separate items — annotate each
  variant the paper actually reports.
- **Annotate what the authors used**, from the paper's experimental section — the *answer* the model
  is later judged against. Datasets, baselines, and metrics are scored today; `significance_tests` may
  stay empty until backfilled.
- Optionally maintain `data/lexicons/` (name lists + `aliases.csv`) so the leak-gate and the scorer
  recognise alternate spellings (`CNNDM` ↔ `CNN/DailyMail`).

## 5. Run the pipeline

```bash
python scripts/build_manifest.py                     # now gold-authority
exdeval distil   --setup 1                            # sections → guarded draft briefs
exdeval verify   --setup 1 --freeze                   # leak-gate; freezes inputs only if 0 leaks
exdeval generate --setup 1 --allow-generate           # frozen briefs → designs (Gemini)
exdeval eval     --setup 1                            # score vs your gold → results/reports/
```

The **leak-gate is the contract**: `verify --freeze` refuses to freeze any brief that still contains a
gold answer name, so the answer can never reach the generator. If it flags a name, add that surface to
`data/lexicons/` and re-distil — never edit the gold to pass the gate.

---

### Where everything lives (all git-ignored except lexicons + placeholders)

| Path                         | What | In git? |
|------------------------------|------|---------|
| `corpus_papers_list.md`      | your paper list (or a `.csv`) | yes (example) |
| `data/manifest.csv`          | join table (rebuilt) | no |
| `data/papers/{stem}.pdf`     | downloaded PDFs | no |
| `data/sections/{stem}.json`  | extracted sections | no |
| `data/annotations/{stem}.json` | **your gold** | no |
| `data/inputs/setupN/`        | frozen, leak-gated briefs | no |
| `data/generations/setupN/`   | model designs | no |
| `data/lexicons/`             | guard/scorer name lists | **yes** |
| `results/reports/`           | headline metrics | **yes** |
