# Demoing the dashboard (viva)

A safe, offline showcase: the app runs locally, reads only the public report
files, and calls no API. Use it as the "results, live" moment of your demo —
about 2–3 minutes.

## Before the demo (do this once, in advance)

From the repository root (so the app finds `results/reports/`):

```bash
uv pip install -r dashboard/requirements.txt      # or: pip install -r dashboard/requirements.txt
streamlit run dashboard/streamlit_app.py
```

It opens at **http://localhost:8501**. **Launch it before you present and leave
it running in a browser tab** — don't start it cold in the room. Keep the
`dashboard/screenshots/` folder open too, as a fallback.

## 2–3 minute walkthrough

1. **Header KPIs** — "50 papers, three input conditions, exactly one confirmed
   context effect — and it's a harm. Confirmed hallucinations: 0.6%."
2. **Context effect** — the bars: *metrics rise, datasets stay flat, baselines
   collapse* under related work. Toggle **Precision / Recall** to show the model
   over-proposes metrics (recall leads) but under-proposes baselines.
3. **Significance** — "Of nine Wilcoxon tests, only one survives Holm correction,
   and it is negative — the S3 baseline collapse (p ≤ .007)."
4. **Gemini vs DeepSeek** — "DeepSeek is higher in all nine, four survive
   correction, but **zero** interactions are significant. The level moves; the
   context pattern doesn't."
5. **Leak-gate audit** — "Zero residual leaks across all three setups —
   cleanliness is proven per input, not assumed. Setup 2 strips the most (1,794
   terms)."
6. *(optional)* **Per-paper** — pick a paper, show its tp/fp/fn to make the
   scoring concrete.

## If something breaks

- Fall back to `dashboard/screenshots/` — representative screens (overview/context and
  Gemini-vs-DeepSeek). Tip: while the app is up during your pre-demo setup, screenshot
  the remaining tabs (Significance, Leak-gate, Per-paper) so you have a full backup set.
- The dashboard is a **companion**, not the core. Your primary demo is the CLI
  leak-gate audit (`exdeval strip-report`) and the reproduction (`exdeval eval`,
  `python runs/deepseek_replication/analyse.py`), which reproduce every number.

## One line to open and one to close

- Open: "Everything you'll read in the report, computed live from the shipped
  reports — no API key, no gold data."
- Close: "The answer key stays withheld, so the benchmark — and this dashboard —
  can be shared publicly without leaking what it measures."
