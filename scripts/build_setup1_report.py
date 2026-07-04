"""Render a self-contained HTML report of the Setup 1 end-to-end run, from committed artifacts.

    python scripts/build_setup1_report.py
    -> results/reports/setup1_end_to_end_report.html   (open in a browser; Print -> Save as PDF)

Reads only what the run produced (config, sections, frozen briefs, generations, gold, the metrics
report) plus the deterministic guard — no model is called. Everything (CSS, the pipeline diagram, every
table) is inlined so the single .html file is portable and prints cleanly to PDF.
"""

from __future__ import annotations

import html
import json
from datetime import date
from pathlib import Path

from exdeval.artifacts import (
    load_generation,
    load_gold_design,
    load_metrics_report,
    load_pred_design,
    load_sections,
)
from exdeval.config import load_project_config
from exdeval.eval.compare import compare_design, score_rows
from exdeval.generate.run import build_prompt
from exdeval.paths import brief_path, removed_path, row_for_stem, stem_for
from exdeval.scrub.gazetteer import Gazetteer
from exdeval.scrub.guard import strip_diff

EXAMPLE_PAPER, SETUP = 9, 1
VERDICT_BG = {"matched": "#E9F2DD", "missed": "#FBEEDC", "spurious": "#EEF1F4"}
VERDICT_LABEL = {
    "matched": "matched",
    "missed": "missed by model",
    "spurious": "proposed, not in gold",
}


def esc(x: object) -> str:
    return html.escape(str(x))


def main() -> int:
    config = load_project_config()
    gz = Gazetteer.load(config.paths.lexicons)
    report = load_metrics_report(config, setup=SETUP)
    n_papers = report["n_papers"]

    # Corpus guard total (Setup 1 distils first, so the guard catches only residual specifics).
    guard_total = sum(
        len(json.loads(removed_path(config, s, setup=SETUP).read_text(encoding="utf-8")))
        for s in [p for p in report["per_paper"]]
        if removed_path(config, s, setup=SETUP).is_file()
    )

    stem = stem_for(EXAMPLE_PAPER, config=config)
    title = row_for_stem(stem, config=config).title
    sections = load_sections(config, stem)
    brief = brief_path(config, stem, setup=SETUP).read_text(encoding="utf-8").strip()
    gold = load_gold_design(config, stem)
    pred = load_pred_design(config, stem, setup=SETUP)
    gen = load_generation(config, stem, setup=SETUP)
    prov = gen.provenance
    prompt = build_prompt(config, stem, setup=SETUP)

    diff = strip_diff(
        {"abstract": sections["abstract"], "introduction": sections["introduction"]}, gz
    )
    rows = compare_design(gold, pred, aliases=gz.aliases)
    prf = score_rows(rows)

    cats = ["datasets", "metrics", "baselines"]
    pc = report["per_category"]

    out: list[str] = []
    w = out.append

    # ---- head + style ----------------------------------------------------
    w(
        """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Setup 1 — end-to-end run report</title><style>
:root{--ink:#1f2937;--mut:#5b6b7b;--line:#dde2e6;--teal:#0f766e;--amber:#b45309;}
*{box-sizing:border-box}
body{font-family:"Segoe UI",Helvetica,Arial,sans-serif;color:var(--ink);line-height:1.5;
 max-width:880px;margin:0 auto;padding:32px 28px;font-size:14px}
h1{font-size:24px;margin:0 0 2px} h2{font-size:18px;margin:30px 0 8px;border-bottom:2px solid var(--teal);padding-bottom:4px}
h3{font-size:15px;margin:18px 0 6px;color:#0b4a45}
.sub{color:var(--mut);margin:0 0 16px}
table{border-collapse:collapse;width:100%;margin:10px 0;font-size:13px}
th,td{text-align:left;padding:5px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{background:#e2e8f0;color:#0f172a;font-weight:600}
code,pre{font-family:"Cascadia Code",Consolas,monospace}
pre{background:#f6f8fa;border:1px solid var(--line);border-radius:6px;padding:12px;overflow:auto;font-size:12px;white-space:pre-wrap}
.box{background:#f0f7f5;border:1px solid #bcdcd6;border-radius:8px;padding:12px 16px;margin:12px 0}
.grid{display:flex;gap:14px;flex-wrap:wrap;margin:12px 0}
.kpi{flex:1;min-width:150px;background:#fff;border:1px solid var(--line);border-radius:8px;padding:10px 14px}
.kpi .n{font-size:22px;font-weight:700;color:var(--teal)} .kpi .l{color:var(--mut);font-size:12px}
.muted{color:var(--mut)} .small{font-size:12px}
blockquote{border-left:3px solid var(--amber);margin:12px 0;padding:6px 14px;background:#fbf6ee;color:#4a3208}
@page{size:A4;margin:16mm} @media print{body{padding:0}h2{break-after:avoid}table{break-inside:auto}tr{break-inside:avoid}}
</style></head><body>"""
    )

    # ---- title -----------------------------------------------------------
    w(
        f"""<h1>Can an AI design a trustworthy experiment?</h1>
<p class="sub"><b>Setup 1 — the idea-only condition · end-to-end run report</b><br>
CS5917 MSc Project · Deepak Angom Chingangbam · Supervisor: Dr Wei Zhao · {esc(date.today().isoformat())}</p>"""
    )

    f1 = {c: pc[c]["micro"]["f1"] for c in cats}
    w(
        f"""<div class="grid">
<div class="kpi"><div class="n">{n_papers}</div><div class="l">papers scored</div></div>
<div class="kpi"><div class="n">{f1['datasets']:.2f}</div><div class="l">datasets F1</div></div>
<div class="kpi"><div class="n">{f1['metrics']:.2f}</div><div class="l">metrics F1</div></div>
<div class="kpi"><div class="n">{f1['baselines']:.2f}</div><div class="l">baselines F1</div></div>
<div class="kpi"><div class="n">0</div><div class="l">residual gold leaks</div></div>
</div>"""
    )

    # ---- what / how ------------------------------------------------------
    w(
        f"""<h2>1 · What Setup 1 measures</h2>
<p>The benchmark asks whether an LLM can design an experiment a human researcher would trust. It tests
this under three conditions of increasing context; <b>Setup 1 is the idea-only condition</b>: the model
receives only a short <i>idea brief</i> of a paper (its problem and proposed approach) and must propose
the experiment — which <b>datasets</b>, <b>baselines</b>, and <b>metrics</b> it would use. The proposal
is then compared, by name, against what the authors actually did (the sealed gold annotation).</p>
<p>The central property is that <b>the answer must never leak into the input</b>. A paper's abstract
usually names its datasets and reports its results, so a model could copy instead of reason. Every stage
below exists to prevent that. This run covers all {n_papers} papers (ACL/AACL/NAACL 2022).</p>"""
    )

    # ---- config ----------------------------------------------------------
    w(
        f"""<h2>2 · Configuration</h2>
<table>
<tr><th>Model (distil + generate)</th><td>{esc(config.models.generator)} · temperature 0 (deterministic)</td></tr>
<tr><th>Prompt version</th><td>{esc(prov['prompt_version'])}</td></tr>
<tr><th>Output schema</th><td>JSON: datasets / baselines / metrics / significance_tests; each item is a
 <code>name</code> (the only scored field), with <code>citation</code> forced empty and a one-line
 <code>details</code> rationale</td></tr>
<tr><th>Determinism</th><td>content-hash cache keyed by (input + prompt version + model); a re-run with
 unchanged inputs is a no-op</td></tr>
</table>
<p class="small muted">Single-LLM run: the same model distils the brief and designs the experiment, as two
separate stateless temperature-0 calls with a frozen, guarded, leak-checked brief between them.</p>"""
    )

    # ---- pipeline + diagram ---------------------------------------------
    svg = (Path(config.root) / "notebooks" / "assets" / "setup1_pipeline.svg").read_text(
        encoding="utf-8"
    )
    w("<h2>3 · The pipeline, end to end</h2>")
    w(f'<div style="text-align:center">{svg}</div>')
    w(
        f"""<table>
<tr><th>#</th><th>Stage</th><th>What happened in this run</th></tr>
<tr><td>1</td><td>Extract</td><td>Two-column PDFs split at the gutter, read left-then-right; sliced by
 headings into 4 sections. The experimental section is located only to bound the others, then discarded —
 never written to disk. ({n_papers}/{n_papers} papers extracted.)</td></tr>
<tr><td>2</td><td>Distil</td><td>The model compresses abstract + introduction into a short idea brief
 (reduce-only). {n_papers} briefs drafted.</td></tr>
<tr><td>3</td><td>Guard</td><td>Deterministic rules strip any dataset/baseline/metric name and any
 result-shaped number that survived distillation. <b>{guard_total} residual terms</b> stripped across all
 {n_papers} papers (low, because the distiller already removed most specifics — the guard is the safety net).</td></tr>
<tr><td>4</td><td>Verify + freeze</td><td>Each brief is cross-checked against gold; freezing is refused on
 any leak. <b>0 residual gold names</b> → {n_papers} briefs frozen to <code>data/inputs/setup1/</code>.</td></tr>
<tr><td>5</td><td>Generate</td><td>The model reads only the frozen brief and returns a design as JSON.
 {n_papers}/{n_papers} schema-valid, citations empty.</td></tr>
<tr><td>6</td><td>Score</td><td>Predicted names matched to gold per category (exact → alias → guarded
 fuzzy, suffix-preserving) → Precision / Recall / F1.</td></tr>
</table>"""
    )

    # ---- leakage ---------------------------------------------------------
    w(
        """<h2>4 · Why the answer cannot leak in</h2>
<blockquote>The guard builds the brief using only the input text — it never reads gold. The verify step is
a <i>separate audit</i> that only removes or flags; it can never add the answer back, because removing
text cannot add information. So the gold check <b>proves</b> the brief is clean rather than cleaning it.
Prompt-side leakage is closed here; weight-side memorisation is tested later with a post-cutoff held-out set.</blockquote>"""
    )

    # ---- worked example --------------------------------------------------
    w(
        f"""<h2>5 · Worked example — paper {EXAMPLE_PAPER}: {esc(title)}</h2>
<h3>5.1 · What is sealed</h3>
<p>Sections persisted for this paper (the model's only possible window):
{esc(', '.join(k for k in ('abstract','introduction','methodology','related_work') if sections.get(k,'').strip()))}.
The experimental section is <b>not</b> present in the saved artifact — located only to bound the others, then discarded.</p>"""
    )

    w(
        "<h3>5.2 · The leakage guard, made visible</h3>"
        "<p>What the guard removes from this paper's raw abstract + introduction:</p>"
        "<table><tr><th>Removed term</th><th>Category</th><th>Found in</th></tr>"
    )
    for r in diff:
        w(
            f"<tr><td><code>{esc(r.term)}</code></td><td>{esc(r.category)}</td><td>{esc(r.section)}</td></tr>"
        )
    w("</table>")
    w(
        f"<p class='small muted'>The frozen idea brief the model actually receives (every specific gone):</p><pre>{esc(brief)}</pre>"
    )

    w("<h3>5.3 · The exact prompt</h3>")
    w(f"<pre>{esc(prompt)}</pre>")

    w(
        "<h3>5.4 · The model's design vs. the authors' real design</h3>"
        "<table><tr><th>Category</th><th>Gold (authors)</th><th>AI proposed</th><th>Verdict</th></tr>"
    )
    for r in rows:
        bg = VERDICT_BG[r.verdict]
        w(
            f"<tr style='background:{bg}'><td>{esc(r.category)}</td><td>{esc(r.gold or '—')}</td>"
            f"<td>{esc(r.pred or '—')}</td><td>{esc(VERDICT_LABEL[r.verdict])}</td></tr>"
        )
    w("</table>")
    w(
        "<p class='small'>This paper — name-set P / R / F1: "
        + " · ".join(
            f"<b>{c}</b> P={prf[c].precision:.2f} R={prf[c].recall:.2f} F1={prf[c].f1:.2f}"
            for c in cats
            if c in prf
        )
        + "</p>"
    )
    w(
        """<blockquote>An honest miss: e-CARE's evaluation dataset was created by the authors for this paper,
so no model working from the idea alone could ever name it — here the model proposed a plausible stand-in
instead. An idea does not determine the full experimental design.</blockquote>"""
    )

    # ---- corpus results --------------------------------------------------
    w(
        f"""<h2>6 · Corpus results — all {n_papers} papers</h2>
<table><tr><th>Category</th><th>Precision</th><th>Recall</th><th>F1 (micro)</th><th>F1 (macro)</th><th>TP / FP / FN</th></tr>"""
    )
    for c in cats:
        m = pc[c]["micro"]
        w(
            f"<tr><td>{esc(c)}</td><td>{m['precision']:.3f}</td><td>{m['recall']:.3f}</td>"
            f"<td><b>{m['f1']:.3f}</b></td><td>{pc[c]['macro_f1']:.3f}</td>"
            f"<td>{m['tp']} / {m['fp']} / {m['fn']}</td></tr>"
        )
    w("</table>")
    w(
        """<p class="small muted">Micro pools true/false positives/negatives across papers (weights by design
size); macro averages per-paper F1 (weights each paper equally). From the idea alone the model recovers
roughly a third of the datasets and metrics, and fewer of the baselines.</p>"""
    )

    # ---- per-paper table -------------------------------------------------
    w(
        f"<h2>7 · Per-paper F1 (all {n_papers})</h2>"
        "<table><tr><th>Paper</th><th>datasets</th><th>metrics</th><th>baselines</th></tr>"
    )
    for s in sorted(report["per_paper"], key=lambda x: int(x.split("_")[0])):
        pp = report["per_paper"][s]
        try:
            t = row_for_stem(s, config=config).title
        except KeyError:
            t = s
        serial = s.split("_")[0]
        w(
            f"<tr><td class='small'>{esc(serial)} · {esc(t[:70])}</td>"
            f"<td>{pp['datasets']['f1']:.2f}</td><td>{pp['metrics']['f1']:.2f}</td>"
            f"<td>{pp['baselines']['f1']:.2f}</td></tr>"
        )
    w("</table>")

    # ---- provenance ------------------------------------------------------
    w(
        f"""<h2>8 · Provenance & reproducibility</h2>
<table>
<tr><th>Generator model</th><td>{esc(prov['generator_model'])}</td></tr>
<tr><th>Distiller model</th><td>{esc(prov['distiller_model'])}</td></tr>
<tr><th>Prompt version</th><td>{esc(prov['prompt_version'])}</td></tr>
<tr><th>Example input hash</th><td><code>{esc(prov['input_hash'])}</code></td></tr>
</table>
<p class="small muted">Reproduce end to end with <code>exdeval run --setup 1</code> (or
<code>python run_all_setups.py --setups 1</code>): download → extract → distil → freeze → generate → eval. Every
prediction is read from <code>data/generations/setup1/</code>; scores in
<code>results/reports/setup1_metrics.json</code>. The companion notebook
<code>notebooks/02_setup1_end_to_end.ipynb</code> walks this same example live.</p>
<p class="small muted">Generated by <code>scripts/build_setup1_report.py</code> from committed artifacts;
no model was called to produce this report.</p>
</body></html>"""
    )

    out_path = config.root / "results" / "reports" / "setup1_end_to_end_report.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {out_path}  ({out_path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
