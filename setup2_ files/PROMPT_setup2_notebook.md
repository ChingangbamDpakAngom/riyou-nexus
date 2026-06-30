# Claude Code — Build the Setup 2 presentation notebook

**Target file:** `notebooks/03_setup2_end_to_end.ipynb` (same pattern as `02_setup1_end_to_end.ipynb`).
**Audience:** Dr Wei Zhao, ~10-minute walkthrough.
**Goal:** tell the Setup 2 story — the *detailed-methodology* condition — start to end, and land the payoff: **does more context produce a better design than the idea alone?**

> **PREREQUISITE:** This notebook reads Setup 2 artifacts. **Build it only after `generate --setup 2` and `eval --setup 2` have run** (i.e. after the Setup 2 redesign gate clears). Until then there are no Setup 2 generations to present. It is NOT for the first Setup 1 demo.

---

## Hard rules (identical discipline to the Setup 1 notebook)

1. **Import-only.** Every code cell calls existing `exdeval` functions; define no logic in the notebook.
2. **Present from disk, no live API.** Read sections, frozen Setup 2 input, stored generation, gold, and the two metrics reports. The only live computation is the deterministic guard (to show the strip-diff).
3. **Restart & Run All clean**, zero errors, offline.
4. **One paper the whole way** for Beats 1–4 — use the same example paper as the Setup 1 notebook (e-CARE, `9`) so the audience can compare like with like.
5. **Compact visuals:** one architecture diagram, one strip-diff view, one comparison table, and the Setup 1-vs-Setup 2 chart. Nothing oversized.
6. **Markdown copy used verbatim** — written to be spoken, human, not robotic.

---

## Asset to add

Save as `notebooks/assets/setup2_pipeline.svg`; display via `<img src="assets/setup2_pipeline.svg" width="840">`. The key visual difference from Setup 1: **there is no distil step** — the full methodology goes straight to the guard.

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="920" viewBox="0 0 920 400" font-family="DejaVu Sans Mono, monospace">
<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M2 1L8 5L2 9" fill="none" stroke="#5B6B7B" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>
<rect x="24" y="22" width="150" height="48" rx="8" fill="#E1F0ED" stroke="#0F766E"/><text x="99" y="42" text-anchor="middle" fill="#0B4A45" font-size="12.5" font-weight="600">corpus list</text><text x="99" y="59" text-anchor="middle" fill="#0B4A45" font-size="10">50 papers</text>
<line x1="174" y1="46" x2="198" y2="46" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="198" y="22" width="150" height="48" rx="8" fill="#E1F0ED" stroke="#0F766E"/><text x="273" y="42" text-anchor="middle" fill="#0B4A45" font-size="12.5" font-weight="600">download</text><text x="273" y="59" text-anchor="middle" fill="#0B4A45" font-size="10">data/papers</text>
<line x1="348" y1="46" x2="372" y2="46" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="372" y="22" width="176" height="48" rx="8" fill="#E1F0ED" stroke="#0F766E"/><text x="460" y="42" text-anchor="middle" fill="#0B4A45" font-size="12.5" font-weight="600">extract</text><text x="460" y="59" text-anchor="middle" fill="#0B4A45" font-size="10">4 sections</text>
<line x1="548" y1="46" x2="572" y2="46" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="572" y="22" width="160" height="48" rx="8" fill="#FBE9E9" stroke="#9F1D1D" stroke-width="1.3"/><text x="652" y="42" text-anchor="middle" fill="#5E1414" font-size="12.5" font-weight="600">gold (sealed)</text><text x="652" y="59" text-anchor="middle" fill="#5E1414" font-size="10">answer key</text>
<line x1="460" y1="70" x2="460" y2="116" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="350" y="116" width="220" height="50" rx="8" fill="#E1F0ED" stroke="#0F766E"/><text x="460" y="136" text-anchor="middle" fill="#0B4A45" font-size="12.5" font-weight="600">full methodology</text><text x="460" y="153" text-anchor="middle" fill="#0B4A45" font-size="10">NOT summarised</text>
<line x1="460" y1="166" x2="460" y2="186" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="350" y="186" width="220" height="46" rx="8" fill="#FBEEDC" stroke="#B45309" stroke-width="1.3"/><text x="460" y="205" text-anchor="middle" fill="#6B3208" font-size="12.5" font-weight="600">guard → strip names</text><text x="460" y="221" text-anchor="middle" fill="#6B3208" font-size="10">+ result numbers</text>
<line x1="460" y1="232" x2="460" y2="252" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="350" y="252" width="220" height="46" rx="8" fill="#E9F2DD" stroke="#3B6D11" stroke-width="1.2"/><text x="460" y="271" text-anchor="middle" fill="#1F3A08" font-size="12.5" font-weight="600">verify + freeze</text><text x="460" y="287" text-anchor="middle" fill="#1F3A08" font-size="10">full method · names redacted</text>
<path d="M652 70 L652 240 L460 240 L460 252" fill="none" stroke="#5B6B7B" stroke-width="1.6" stroke-dasharray="4 4" marker-end="url(#ah)"/><text x="612" y="235" text-anchor="middle" fill="#5E1414" font-size="10">audit only</text>
<line x1="570" y1="275" x2="640" y2="275" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="640" y="252" width="210" height="46" rx="8" fill="#EEF1F4" stroke="#5B6B7B"/><text x="745" y="271" text-anchor="middle" fill="#2A3742" font-size="12.5" font-weight="600">generate → design</text><text x="745" y="287" text-anchor="middle" fill="#2A3742" font-size="10">temp 0 · JSON</text>
<line x1="745" y1="298" x2="745" y2="330" stroke="#5B6B7B" stroke-width="1.6" marker-end="url(#ah)"/>
<rect x="640" y="330" width="210" height="44" rx="8" fill="#E9F2DD" stroke="#3B6D11" stroke-width="1.2"/><text x="745" y="349" text-anchor="middle" fill="#1F3A08" font-size="12.5" font-weight="600">score → P / R / F1</text><text x="745" y="365" text-anchor="middle" fill="#1F3A08" font-size="10">+ compare vs Setup 1</text>
<rect x="24" y="120" width="300" height="60" rx="8" fill="#FFFFFF" stroke="#0F766E" stroke-dasharray="3 3"/><text x="174" y="143" text-anchor="middle" fill="#0B4A45" font-size="11" font-weight="600">No distillation step</text><text x="174" y="161" text-anchor="middle" fill="#0B4A45" font-size="10">Setup 1 reduces to a brief;</text><text x="174" y="175" text-anchor="middle" fill="#0B4A45" font-size="10">Setup 2 keeps the full method.</text>
</svg>
```

---

## Notebook structure — cell by cell (`MD` verbatim · `CODE` intent)

**1. MD — title**
```
# Does more context help?  ·  Setup 2, end to end
**CS5917 MSc Project**  ·  Deepak Angom Chingangbam  ·  Supervisor: Dr Wei Zhao

Setup 1 gave the model only the *idea*. Setup 2 gives it the **detailed methodology** — the full method,
with only the answer-specifics removed. This notebook walks Setup 2 from a paper to a scored prediction,
then compares it directly against Setup 1.
```

**2. MD — the architecture (diagram + the one-line story + stage table)**
```
## How Setup 2 works, end to end

Setup 2 tests whether giving the model the *detailed method* — not just the idea — lets it design a
better experiment. The crucial difference from Setup 1 is what we feed in: Setup 1 distils the paper down
to a short idea brief, but **Setup 2 keeps the full methodology** and only redacts the answer-specifics
(dataset, baseline, and metric names, and result numbers). Nothing is summarised away.
```
*(then the `<img>` of `setup2_pipeline.svg`, then:)*
```
| # | Stage | What happens | Why it matters |
|---|-------|--------------|----------------|
| 1 | Extract | Pull the methodology from the PDF; the experimental section is located only to bound it, then discarded. | The answer never enters the system. |
| 2 | Guard (no distil) | Strip dataset / baseline / metric names and result numbers from the **full** methodology. No summarisation. | Keeps the rich method detail while removing what could be copied. |
| 3 | Verify + freeze | Cross-check against gold; refuse to freeze on any leak; save the redacted methodology. | Proves zero leakage over the larger text; reproducible input. |
| 4 | Generate | The model reads the full redacted method and proposes a design. | The design step, now with more context. |
| 5 | Score + compare | P/R/F1 vs gold, then Setup 2 vs Setup 1. | Answers: does more context help? |
```

**3. CODE — setup.** Imports; `PAPER = 9`; resolve stem; clean display defaults. One-line "loaded paper N".

**4. MD — Step 1**
```
### Step 1 — Still sealed

As in Setup 1, the experimental section never reaches the model. Setup 2 only changes the *input* the
model is allowed to reason from — it does not relax what is hidden.
```
**5. CODE — sealed proof** (same as Setup 1: confirm no experimental section persisted).

**6. MD — Step 2 (the contrast — key moment)**
```
### Step 2 — Full method in, answers redacted out

Here is the paper's full methodology and the version the model receives. Unlike Setup 1, this is **not a
summary** — it is the complete method with only the names and numbers struck out. The table shows what
the guard removed; notice how much method detail remains.
```
**7. CODE — strip-diff over full method.** Load raw methodology (from sections) and the frozen Setup 2 input. Run the deterministic guard to list removed terms; render the strip-diff table (Visual A). Show a short side-by-side: raw length vs redacted length, to make visible that the *content* is preserved and only names are gone.

**8. MD — rigor callout (blockquote, verbatim)**
```
> **Why Setup 2 is even cleaner than Setup 1.** Setup 1 uses a model to distil the idea, so it carries a
> small rewrite step. Setup 2 has no such step — the input is the authors' own methodology text with names
> deterministically removed, never paraphrased by a model. The guard reads only the input; the verify step
> audits against gold and can only remove, never add. Prompt-side leakage is closed; weight-side
> memorisation is tested later with the post-cutoff held-out set.
```

**9. MD — Step 3** 
```
### Step 3 — The prompt and the design

The prompt now contains the redacted full methodology. Citations stay empty; provenance records that this
run used the full method with no distillation.
```
**10. CODE — prompt + prediction.** Show the rendered Setup 2 prompt and the stored generation `data/generations/setup2/{stem}.json`; pretty-print the design; print provenance (note `distiller: none`).

**11. MD — Step 4**
```
### Step 4 — How close did it get?
```
**12. CODE — comparison table** (prediction vs gold, colour-coded — Visual B); print this paper's per-category P/R/F1.

**13. MD — Step 5 (the payoff)**
```
### Step 5 — Did more context help?

This is the question the project exists to answer. The chart compares Setup 1 (idea only) against Setup 2
(detailed method) on the same 50 papers, per category. A rise from Setup 1 to Setup 2 means context helps;
a flat or mixed result is itself a finding.
```
**14. CODE — Setup 1 vs Setup 2 chart** (Visual C). Load both metrics reports (and `setup1_vs_setup2.json`); render the grouped comparison. One sentence stating the deltas in words.

**15. MD — honest read (close)**
```
### Reading the comparison honestly

[Written after the numbers exist — state plainly whether Setup 2 beat Setup 1, by how much, and in which
categories. If it helped, that supports "more context → better design". If it did not, that is an equally
real result: the detailed method did not give the model what it needed to recover the authors' choices.
Either way, avoid overclaiming from one comparison; the statistics in Phase 5 will test significance.]
```

**16. MD — reproducibility footer** (same wording as Setup 1's footer, adjusted to Setup 2).

---

## Visual specifications

**Visual A — strip-diff over full method** (pandas). Columns `Removed term` · `Category` · `Count`. Add a one-line summary above it: raw method ≈ N words → redacted ≈ M words, K names removed — to show content is preserved.

**Visual B — prediction vs gold** (pandas Styler). Same scheme as the Setup 1 notebook: matched `#E9F2DD`, missed `#FBEEDC`, spurious `#EEF1F4`, mono header, no index.

**Visual C — Setup 1 vs Setup 2** (matplotlib). Grouped bars: x = categories (datasets, metrics, baselines); two bars per category = Setup 1 F1, Setup 2 F1. `figsize=(6.5, 3.2)`, `dpi=120`. Setup 1 `#5B6B7B`, Setup 2 `#0F766E`. Remove top/right spines, light y-grid, y-range 0–1, value labels 2 dp, title `Idea-only vs detailed-method — F1 by category (50 papers)`. End cell with `;`.

---

## Definition of done

- [ ] `03_setup2_end_to_end.ipynb` runs clean via Restart & Run All, offline, no errors.
- [ ] Architecture diagram makes the "no distil" contrast explicit; stage table present.
- [ ] Strip-diff shows full method preserved with names removed (word-count line included).
- [ ] Prediction-vs-gold colour-coded; per-paper and corpus F1 shown.
- [ ] Setup 1 vs Setup 2 comparison chart present; deltas stated in words.
- [ ] All markdown verbatim; tone human. Executed copy committed.
