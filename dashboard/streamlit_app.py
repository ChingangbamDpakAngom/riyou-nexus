"""
riyou-nexus — interactive results dashboard.

A leakage-safe benchmark for LLM experimental design. This app reads the
project's *public* report files (results/reports/) and renders the paper's
findings interactively. It needs no API key and no private gold data — the
answer key stays withheld.

Run:  streamlit run streamlit_app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# ------------------------------------------------------------------ paths ----
CATS = ["datasets", "baselines", "metrics"]
CAT_COLOR = {"datasets": "#38BDF8", "baselines": "#FBBF24", "metrics": "#34D399"}
SETUP_LABEL = {"1": "S1 · idea", "2": "S2 · methodology", "3": "S3 · related work"}


def find_reports() -> Path | None:
    """Prefer the bundled data/reports (standalone); else the repo's results/reports."""
    here = Path(__file__).resolve().parent
    bundled = here / "data" / "reports"
    if bundled.is_dir():
        return bundled
    for base in [here, *here.parents]:
        cand = base / "results" / "reports"
        if cand.is_dir():
            return cand
    return None


REPORTS = find_reports()


def load_json(name: str):
    if REPORTS is None:
        return None
    p = REPORTS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def load_strip(setup: int):
    if REPORTS is None:
        return None
    p = REPORTS / f"setup{setup}_strip_report.csv"
    return pd.read_csv(p) if p.exists() else None


# Published cross-generator summary (Gemini repeat vs DeepSeek, same frozen
# inputs). Ships here as a fallback because the live report is only generated
# with the private reproduction data; these are the numbers reported in the
# dissertation (Chapter 7).
CROSS_MODEL = [
    (1, "datasets", 0.0512, 0.1786, False),
    (1, "baselines", 0.0540, 0.1563, False),
    (1, "metrics", 0.0931, 0.1563, False),
    (2, "datasets", 0.0324, 0.6735, False),
    (2, "baselines", 0.0985, 0.0031, True),
    (2, "metrics", 0.1122, 0.0364, True),
    (3, "datasets", 0.1020, 0.0485, True),
    (3, "baselines", 0.1317, 0.0009, True),
    (3, "metrics", 0.0240, 0.8119, False),
]


def load_cross_model():
    """Prefer the live cross-generator report; else use the published summary."""
    live = None
    if REPORTS is not None:
        # bundled copy sits alongside the other reports
        target = REPORTS / "cross_generator_analysis.json"
        if not target.exists():
            target = None
            for base in [REPORTS.parent.parent, *REPORTS.parents]:
                c = (
                    base
                    / "runs"
                    / "deepseek_replication"
                    / "results"
                    / "reports"
                    / "cross_generator_analysis.json"
                )
                if c.exists():
                    target = c
                    break
        if target and target.exists():
            live = json.loads(target.read_text(encoding="utf-8"))
    if live and live.get("cross_model"):
        rows = []
        for r in live["cross_model"]:
            rows.append(
                (
                    r["setup"],
                    r["category"],
                    r["mean_delta"],
                    r.get("p_holm"),
                    bool(r.get("significant_at_0.05_holm", (r.get("p_holm") or 1) < 0.05)),
                )
            )
        return rows, True
    return CROSS_MODEL, False


# --------------------------------------------------------------- page setup --
st.set_page_config(page_title="riyou-nexus · results", page_icon="🧪", layout="wide")
st.markdown(
    """
<style>
  .stApp { background:#0B1220; }
  [data-testid="stSidebar"] { background:#0E1727; border-right:1px solid #1E2A40; }
  [data-testid="stSidebar"] * { color:#EAF1F8; }
  h1,h2,h3,h4,p,span,label,div { color:#EAF1F8; }
  [data-testid="stMetricValue"] { color:#38BDF8; font-weight:700; }
  [data-testid="stMetricLabel"] { color:#93A1B5; }
  .stTabs [data-baseweb="tab"] { color:#93A1B5; }
  .stTabs [aria-selected="true"] { color:#EAF1F8; }
  .hero { color:#93A1B5; font-size:0.95rem; }
  a { color:#38BDF8; }
</style>
""",
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown("### 🧪 riyou-nexus")
    st.markdown("**Can AI design experiments we can trust?**")
    st.markdown(
        '<span class="hero">A leakage-safe benchmark for LLM experimental design. '
        "This dashboard reads the project's public report files — no API key, no gold data.</span>",
        unsafe_allow_html=True,
    )
    st.divider()
    st.markdown("Deepak Angom Chingangbam  \nMSc Artificial Intelligence · University of Aberdeen")
    st.markdown("[Code & audits ↗](https://github.com/ChingangbamDpakAngom/riyou-nexus)")
    if REPORTS is None:
        st.error(
            "results/reports/ not found next to this app. Place the dashboard inside the repo."
        )

st.title("Can AI Design Experiments We Can Trust?")
st.markdown(
    '<span class="hero">Interactive results for a leakage-safe benchmark that tests whether an LLM '
    "can propose a paper's experimental design without ever seeing the answer.</span>",
    unsafe_allow_html=True,
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Papers", "50", "ACL & AACL 2022")
k2.metric("Input conditions", "3", "idea · method · related work")
k3.metric("Confirmed context effects", "1", "and it is a harm")
k4.metric("Confirmed hallucinations", "0.6%", "of false positives")

comp = load_json("setup1_vs_setup2_vs_setup3.json")
sig = load_json("significance_tests.json")

tab1, tab6, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "📈 Context effect",
        "🧩 Outcome matrix",
        "🧮 Significance",
        "⚔️ Gemini vs DeepSeek",
        "🛡️ Leak-gate audit",
        "🔎 Per-paper",
    ]
)

# ----------------------------------------------------- TAB 1 : context ------
with tab1:
    st.subheader("An asymmetric verdict on context")
    if comp is None:
        st.warning("Comparison report not found.")
    else:
        metric = st.radio(
            "Metric", ["f1", "precision", "recall"], horizontal=True, format_func=str.upper
        )
        rows = []
        for s in ["1", "2", "3"]:
            for c in CATS:
                rows.append(
                    {
                        "Setup": SETUP_LABEL[s],
                        "Category": c.title(),
                        "value": comp["per_setup"][s][c][metric],
                        "cat": c,
                    }
                )
        df = pd.DataFrame(rows)
        chart = (
            alt.Chart(df)
            .mark_bar()
            .encode(
                x=alt.X("Category:N", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("value:Q", title=metric.upper(), scale=alt.Scale(domain=[0, 0.42])),
                color=alt.Color(
                    "cat:N",
                    scale=alt.Scale(domain=CATS, range=[CAT_COLOR[c] for c in CATS]),
                    legend=None,
                ),
                column=alt.Column("Setup:N", title=None),
                tooltip=["Setup", "Category", alt.Tooltip("value:Q", format=".3f")],
            )
            .properties(height=320, width=180)
            .configure_view(strokeWidth=0)
            .configure_axis(
                labelColor="#93A1B5", titleColor="#93A1B5", grid=True, gridColor="#26324A"
            )
            .configure_header(labelColor="#EAF1F8")
        )
        st.altair_chart(chart, use_container_width=False)
        c1, c2, c3 = st.columns(3)
        c1.success("**Metrics rise** .270 → .323 → .340 · suggestive, not confirmed")
        c2.info("**Datasets flat** .280 → .253 → .245 · the idea already carries it")
        c3.error(
            "**Baselines collapse** .162 → .082 under related work — the only Holm-significant effect (p ≤ .007)"
        )

# ----------------------------------------------------- TAB 2 : significance -
with tab2:
    st.subheader("What survives correction")
    if sig is None:
        st.warning("Significance report not found.")
    else:
        rows = []
        for t in sig["tests"]:
            rows.append(
                {
                    "Comparison": t["pair"],
                    "Category": t["category"].title(),
                    "Mean ΔF1": round(t["mean_f1_delta"], 4),
                    "p (raw)": round(t["p_raw"], 4),
                    "p (Holm)": round(t["p_holm"], 4),
                    "Significant": "✅" if t["significant_at_0.05_holm"] else "—",
                }
            )
        df = pd.DataFrame(rows)
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            column_config={"Mean ΔF1": st.column_config.NumberColumn(format="%.4f")},
        )
        st.caption(sig.get("method", ""))
        st.error(
            "**One effect survives Holm correction — and it is negative:** related-work input significantly "
            "degrades baseline fidelity (S3 vs S1 p=.007, S3 vs S2 p=.006). No context effect is a confirmed *gain*."
        )

# ----------------------------------------------------- TAB 3 : cross-model --
with tab3:
    st.subheader("Does it generalise? Gemini → DeepSeek")
    rows, live = load_cross_model()
    n_sig = sum(1 for r in rows if r[4])
    m1, m2, m3 = st.columns(3)
    m1.metric("DeepSeek higher", "9 / 9", "every comparison")
    m2.metric("Significant after Holm", f"{n_sig} / 9")
    m3.metric("Model × context interactions", "0 / 9", "context pattern is stable")
    df = pd.DataFrame(
        [
            {
                "Setup": f"S{s}",
                "Category": c.title(),
                "ΔF1 (DeepSeek − Gemini)": d,
                "p (Holm)": p,
                "sig": "significant" if sg else "n.s.",
            }
            for s, c, d, p, sg in rows
        ]
    )
    chart = (
        alt.Chart(df)
        .mark_bar()
        .encode(
            x=alt.X("Category:N", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("ΔF1 (DeepSeek − Gemini):Q"),
            color=alt.Color(
                "sig:N",
                scale=alt.Scale(domain=["significant", "n.s."], range=["#34D399", "#3A4A63"]),
                legend=alt.Legend(title=None),
            ),
            column=alt.Column("Setup:N", title=None),
            tooltip=[
                "Setup",
                "Category",
                alt.Tooltip("ΔF1 (DeepSeek − Gemini):Q", format="+.4f"),
                "p (Holm)",
            ],
        )
        .properties(height=300, width=180)
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#93A1B5", titleColor="#93A1B5", grid=True, gridColor="#26324A")
        .configure_header(labelColor="#EAF1F8")
        .configure_legend(labelColor="#93A1B5")
    )
    st.altair_chart(chart, use_container_width=False)
    st.dataframe(df.drop(columns=["sig"]), use_container_width=True, hide_index=True)
    st.caption(
        ("Live report" if live else "Published summary (dissertation Ch. 7)")
        + " · DeepSeek scores higher in all nine, four survive correction, but **no interaction is significant** — "
        "the level differs, the context pattern does not. DeepSeek's S1 brief was distilled by Gemini, so this is a "
        "controlled swap, not a fully independent pipeline."
    )

# ----------------------------------------------------- TAB 4 : leak-gate ----
with tab4:
    st.subheader("Proving each input is answer-free")
    strips = {s: load_strip(s) for s in (1, 2, 3)}
    if all(v is None for v in strips.values()):
        st.warning("Strip-report CSVs not found.")
    else:
        cols = st.columns(3)
        bars = []
        for i, s in enumerate((1, 2, 3)):
            df = strips[s]
            if df is None:
                continue
            removed = int(df["removed_total"].sum())
            flagged = int((df["leak_flag"].astype(str) != "ok").sum())
            cols[i].metric(
                f"Setup {s} · terms removed",
                f"{removed:,}",
                f"{flagged} residual leaks",
                delta_color="off",
            )
            bars.append({"Setup": f"S{s}", "removed": removed})
        st.altair_chart(
            alt.Chart(pd.DataFrame(bars))
            .mark_bar(color="#38BDF8")
            .encode(
                x=alt.X("Setup:N", axis=alt.Axis(labelAngle=0)),
                y="removed:Q",
                tooltip=["Setup", "removed"],
            )
            .properties(height=260)
            .configure_axis(
                labelColor="#93A1B5", titleColor="#93A1B5", grid=True, gridColor="#26324A"
            )
            .configure_view(strokeWidth=0),
            use_container_width=True,
        )
        st.success(
            "Across all three setups the independent leak-gate finds **0 residual leaks** — cleanliness is "
            "proven per input, not assumed. Setup 2 removes the most (1,794 terms) because full methodology "
            "carries the most answer surface."
        )
        with st.expander("Per-paper strip detail (Setup 2)"):
            if strips[2] is not None:
                st.dataframe(
                    strips[2][
                        ["stem", "removed_total", "datasets", "metrics", "baselines", "leak_flag"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

# ----------------------------------------------------- TAB 5 : per-paper ----
with tab5:
    st.subheader("Per-paper explorer")
    c1, c2 = st.columns(2)
    setup = c1.selectbox("Setup", [1, 2, 3], format_func=lambda s: SETUP_LABEL[str(s)])
    cat = c2.selectbox("Category", CATS, format_func=str.title)
    m = load_json(f"setup{setup}_metrics.json")
    if m is None:
        st.warning("Metrics report not found.")
    else:
        rows = [
            {
                "paper": k.replace("_", " ")[:60],
                "F1": v[cat]["f1"],
                "P": v[cat]["precision"],
                "R": v[cat]["recall"],
                "tp": v[cat]["tp"],
                "fp": v[cat]["fp"],
                "fn": v[cat]["fn"],
            }
            for k, v in m["per_paper"].items()
        ]
        df = pd.DataFrame(rows)
        a, b, c = st.columns(3)
        a.metric("Papers", len(df))
        b.metric("Score zero", int((df["F1"] == 0).sum()))
        c.metric("Score ≥ 0.5", int((df["F1"] >= 0.5).sum()))
        st.altair_chart(
            alt.Chart(df)
            .mark_bar(color=CAT_COLOR[cat])
            .encode(
                x=alt.X("F1:Q", bin=alt.Bin(maxbins=20), title=f"per-paper {cat} F1"),
                y=alt.Y("count()", title="papers"),
            )
            .properties(height=240)
            .configure_axis(
                labelColor="#93A1B5", titleColor="#93A1B5", grid=True, gridColor="#26324A"
            )
            .configure_view(strokeWidth=0),
            use_container_width=True,
        )
        st.dataframe(
            df.sort_values("F1", ascending=False),
            use_container_width=True,
            hide_index=True,
            column_config={
                k: st.column_config.NumberColumn(format="%.3f") for k in ("F1", "P", "R")
            },
        )


# ----------------------------------------------------- TAB 6 : outcome ------
with tab6:
    st.subheader("Outcome matrix — TP · FP · FN by category, per setup")
    rows = []
    for s in (1, 2, 3):
        m = load_json(f"setup{s}_metrics.json")
        if not m:
            continue
        for c in CATS:
            mic = m["per_category"][c]["micro"]
            for outcome, key in (("TP", "tp"), ("FP", "fp"), ("FN", "fn")):
                rows.append(
                    {"Category": c.title(), "Outcome": outcome, "count": mic[key], "setup": s}
                )
    if not rows:
        st.warning("Metrics reports not found.")
    else:
        df = pd.DataFrame(rows)
        cols = st.columns(3)
        for i, s in enumerate((1, 2, 3)):
            sub = df[df["setup"] == s]
            if sub.empty:
                continue
            enc_x = alt.X(
                "Outcome:N", sort=["TP", "FP", "FN"], title=None, axis=alt.Axis(labelAngle=0)
            )
            enc_y = alt.Y("Category:N", title=None)
            heat = (
                alt.Chart(sub)
                .mark_rect()
                .encode(
                    x=enc_x,
                    y=enc_y,
                    color=alt.Color("count:Q", scale=alt.Scale(scheme="tealblues"), legend=None),
                    tooltip=["Category", "Outcome", "count"],
                )
            )
            label = (
                alt.Chart(sub)
                .mark_text(fontWeight="bold", fontSize=14)
                .encode(
                    x=enc_x,
                    y=enc_y,
                    text="count:Q",
                    color=alt.condition(
                        "datum.count > 180", alt.value("#0B1220"), alt.value("#EAF1F8")
                    ),
                )
            )
            chart = (
                (heat + label)
                .properties(height=220, title=SETUP_LABEL[str(s)])
                .configure_view(strokeWidth=0)
                .configure_axis(labelColor="#EAF1F8", titleColor="#93A1B5")
                .configure_title(color="#EAF1F8", fontSize=13)
            )
            cols[i].altair_chart(chart, use_container_width=True)
        st.caption(
            "Counts are micro totals per category. There is no true-negative cell: the task is "
            "open-vocabulary set prediction, so names neither proposed nor in the gold set are "
            "unbounded. Read FP as over-proposal and FN as missed gold names — the baseline FN "
            "column growing from S1 to S3 is the related-work substitution effect."
        )
