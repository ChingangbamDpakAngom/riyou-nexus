# Interactive results dashboard

Part of the riyou-nexus project. A Streamlit app that renders the benchmark's
findings interactively from the project's **public** report files in
`../results/reports/` — no API key and no private gold data. The answer key
stays withheld.

## Tabs
- **Context effect** — precision/recall/F1 by setup and category.
- **Significance** — the nine Wilcoxon/Holm tests; the one surviving (negative) effect.
- **Gemini vs DeepSeek** — the preregistered cross-generator comparison.
- **Leak-gate audit** — terms removed per setup and the 0 residual leaks.
- **Per-paper explorer** — per-paper F1 distribution and a sortable table.

## Run (from the project root)
```bash
uv pip install -e ".[dashboard]"       # or: pip install -e ".[dashboard]"
streamlit run dashboard/streamlit_app.py
```
Opens at http://localhost:8501. It reads `results/reports/`, which ships with
the code archive, so it works offline with no extra setup.

See `DEMO.md` for the live-demo runbook. The dashboard is a companion to the
CLI (`exdeval strip-report`, `exdeval eval`, `run_all_setups.py`), which
reproduce every number it shows.

## Deploy (optional)
On Streamlit Community Cloud, point a new app at this repo with main file
`dashboard/streamlit_app.py`.
