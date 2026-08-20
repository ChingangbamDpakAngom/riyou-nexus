# Notebooks — workflow & underlying principles

Companion document for the notebooks. It explains **how each setup's pipeline works**, the
**principles that make the results trustworthy**, and closes with the **cross-setup comparison**.

The notebooks come in two tracks, one per purpose:

| Track | Notebooks | What it does |
|---|---|---|
| **Live** | [`01_setup1_run.ipynb`](../notebooks/01_setup1_run.ipynb), [`02_setup2_run.ipynb`](../notebooks/02_setup2_run.ipynb), [`03_setup3_run.ipynb`](../notebooks/03_setup3_run.ipynb) | **Performs** a run on *your* papers, one setup per notebook, calling the `exdeval` modules directly — no command line needed. Writes your config, builds your manifest, and logs every run to `runs/<slug>/run_log.md`. |
| **All at once** | [`00_run_all_setups.ipynb`](../notebooks/00_run_all_setups.ipynb) | Drives all three setups in sequence through `run_all_setups.py`, then builds the comparison. |
| **Demo** | [`demo/`](../notebooks/demo/) | The finished exhibit of **our** run, cell outputs preserved. Reads existing artifacts and runs no stages. |

| Condition | Input the model sees |
|-----------|----------------------|
| **Setup 1 — idea only** | an LLM-distilled 3–5 sentence idea (abstract + introduction) |
| **Setup 2 — detailed methods** | the full *methodology* section, verbatim, specifics redacted |
| **Setup 3 — related work** | the full *related-work* section, verbatim, specifics redacted |

A live run never touches the scored record: reports from any config other than `config.yaml` are
written under `results/<config-name>/reports/`, and the gated stages refuse to run against the
scored corpus at all.

All three feed the **same generator** the **same way** and are scored the **same way**. The only thing that
changes between them is the section shown to the model — so any difference in score is caused by the
**context**, and nothing else. That single-variable isolation is what makes the three-way comparison a fair
test.

---

## The shared spine (identical in every setup)

```
paper PDF → extract sections (seal the answer) → build input (per setup) → GUARD → LEAK-GATE →
FREEZE → GENERATE → SCORE vs gold → Precision / Recall / F1
```

Only **build input** differs per setup. Everything else — extraction, guard, leak-gate, freeze, generation,
scoring — is one shared code path (`exdeval`), so the conditions cannot silently diverge.

## Underlying principles

**1. The answer never enters the model's world.** The experimental section (which lists the datasets,
baselines and metrics the authors actually used) is **sealed** at extraction: it is located only to bound
the other sections, then **never written to disk and never shown to any model**. The answer exists only in
the human-authored, read-only **gold** file.

**2. Distil-then-guard — the model is a convenience, not the contract.** In Setup 1 an LLM distils the idea
to a brief; in Setups 2–3 no model is called at all. In every case a **deterministic guard** then strips
every dataset/baseline/metric name (from editable gazetteer lists) and every result-shaped number, replacing
each with `[REMOVED]`. The rules are the contract — the guard catches whatever a model left behind, including
names a model might have recalled from training.

**3. A separate leak-gate audits, and refuses to freeze on any leak.** After the guard, an **independent**
check compares each candidate input against *that paper's* gold names. It is deliberately **stricter than the
guard**: word-boundary matching for all lengths (so short names like `T5`/`F1` count), a
spacing/punctuation-insensitive normalised-substring match for longer names (so `CNN/Daily Mail` cannot evade
a gold `CNN/DailyMail`), and alias expansion. If any gold name survives, the pipeline **refuses to freeze
that input** — nothing is ever generated against a leaking brief.

**4. Determinism and caching.** Generation runs at temperature 0 with a content-hash disk cache keyed on
`input + prompt + model`. Re-runs are exact no-ops, so the numbers reproduce and re-generating an unchanged
paper costs nothing.

**5. One naming/join layer.** Every artifact is `{stem}.{ext}`; the integer serial before the first
underscore is the paper's join key, tying PDF ↔ sections ↔ input ↔ gold through `data/manifest.csv`. A
paper's files can never silently disagree.

**6. Scoring is a name-set comparison.** For each category, predicted names are matched to gold in stages —
exact (suffix-preserving, so `ROUGE-1` ≠ `ROUGE-L`) → alias → guarded fuzzy → one-to-one — then reported as
micro/macro Precision, Recall and F1. Gold is hand-annotated; **no model is ever used to build the answer
key** (that would be circular).

---

## Setup 1 — idea only

![Setup 1 workflow](../notebooks/assets/setup1_workflow.svg)

The leanest condition: the model is told roughly *what* the paper is about and must design the experiment
from the idea alone. **This is the only setup that calls a model to build the input** — an LLM reduces the
abstract + introduction to a 3–5 sentence brief (reduce-only, every specific removed) — after which the guard
strips anything that survived. It tests how much of a real experimental design is recoverable from the idea
by itself.

## Setup 2 — detailed methods

![Setup 2 workflow](../notebooks/assets/setup2_workflow.svg)

The **detailed-methods** condition. No model is called to build the input: the full *methodology* section is
passed through **verbatim**, and only the guard redacts specifics. The model designs the experiment from the
detailed method with its evaluation names and numbers removed. Versus Setup 1 this changes exactly one thing
— a *summary of the idea* becomes the *full method* — isolating the effect of method-level detail.

## Setup 3 — related work

![Setup 3 workflow](../notebooks/assets/setup3_workflow.svg)

The **related-work** condition, also guard-only. Related work is special: it legitimately discusses **other
papers'** datasets, baselines and metrics, so the guard (which strips by vocabulary, not per paper) redacts a
great deal. The leak-gate then audits only against **this** paper's gold, so the frozen input is guaranteed
free of the answer even while dense with other papers' names.

---

## Cross-setup comparison

Micro F1 by category (read from the committed metrics reports):

| Setup | Context given | Datasets | Baselines | Metrics |
|-------|---------------|:--------:|:---------:|:-------:|
| 1 | idea only | 0.280 | 0.162 | 0.270 |
| 2 | detailed methods (N=49) | 0.253 | 0.158 | **0.323** |
| 3 | related work | 0.245 | 0.082 | **0.340** |

**Δ vs Setup 1:** metrics **+0.05 → +0.07** (up), datasets **−0.03 → −0.04** (flat/down), baselines
**−0.00 → −0.08** (flat/down).

**Finding.** More context helps the model name the right **evaluation metrics** — those are discussed in the
methodology and related-work prose — but it does **not** help recover the **datasets or baselines** the
authors chose, which are specific decisions no amount of surrounding text pins down. Context helps where the
answer is derivable from prose, and not where it is an author-specific choice.

### Caveats (each a review point, not a bug)

1. **Setup 2 is N=49.** Paper #37's gold baseline `DECODE` is a substring of the ordinary word "decoder", so
   the leak-gate conservatively refuses it — a false positive; the input is genuinely clean. It is held out
   rather than weaken the gate or redact the word "decoder". *Annotation-QA item.*
2. **Some gold baselines are ordinary words** (`Global`, `RECENT`, `Pyramid`, `Reranker`, `Dense Retrieval`).
   The case-insensitive guard redacts them corpus-wide wherever they appear — conservative (never leaks), but
   it removes some ordinary words from the inputs. *D2 stripping-policy item.*
3. **A few names arrive fused to PDF artifacts** (`5SimCSE`, `SPLADEencoded`, `ContraDeBERTa`,
   `OpenAI detector7`) — footnote digits or adjacent words glued on by two-column extraction; handled with
   explicit de-glue entries. *Extraction-artifact item.*

---

## Reproducing the notebooks

To view the published demo notebooks, unpack `riyou-nexus-code.zip`, overlay
`reproduction-data.zip` into the same project folder, and run these commands from that folder:

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux:       source .venv/bin/activate
pip install -e ".[dev,notebook,analysis]"
jupyter lab notebooks/
```

The demo notebooks only read the supplied artifacts, so `Restart & Run All` makes no API call.
Notebook 00 and the live-run notebooks are different: use them only in a separate code-only
workspace with an own-corpus config, as described in
[`bring_your_own_corpus.md`](bring_your_own_corpus.md). Do not overlay the reproduction archive into
that workspace.

For a completely new corpus, the paid, gated pipeline behind the notebooks is:

```bash
exdeval --config config.mycorpus.yaml extract
exdeval --config config.mycorpus.yaml distil --setup N
exdeval --config config.mycorpus.yaml verify --setup N --freeze --allow-generate
exdeval --config config.mycorpus.yaml generate --setup N --allow-generate
exdeval --config config.mycorpus.yaml eval --setup N
python run_all_setups.py --config config.mycorpus.yaml --compare-only
```

Setup 1 distillation and all generation calls require `GEMINI_API_KEY` and may incur cost. Freezing
is not paid, but it commits the audited model inputs and therefore shares the explicit opt-in flag.
For the published run, do not rebuild the freeze: the private data archive already supplies the exact
audited inputs used for the paper.

The workflow diagrams are generated from `notebooks/assets/setup{1,2,3}_workflow.dot` with Graphviz
(`dot -Tsvg`), so they stay editable and reproducible alongside the code.
