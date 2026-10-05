"""``exdeval`` command-line interface.

    exdeval download                 # md -> data/papers/
    exdeval extract                  # PDFs -> data/sections/
    exdeval distil   --setup 1       # Setup 1: abstract+intro -> idea brief (Gemini) + guard strip
    exdeval distil   --setup 2       # Setup 2: full methodology -> guard-only (NO model call)
    exdeval verify   --setup N       # read-only leak-gate audit
    exdeval verify   --setup N --freeze --allow-generate  # commit audited frozen inputs
    exdeval strip-report --setup N   # per-paper guard strip report (CSV) for human review
    exdeval generate --setup N --allow-generate  # frozen inputs -> generations (Gemini)
    exdeval eval     --setup N       # score generations vs gold (name-set P/R/F1)
    exdeval variance --setup 1 2 3 --k 5 --allow-generate  # micro-F1 spread over T > 0 samples
    exdeval decontaminate            # re-run the comparison without probe-flagged papers (offline)
    exdeval --config config.validation.yaml select-prompt --setup 1 --candidates A B --allow-generate
    exdeval agreement --other DIR    # inter-annotator agreement vs a second annotator's gold
    exdeval run      --setup N       # all of the above, in order

Each verb loads + validates ``config.yaml`` once and logs one line per paper per stage.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import statistics
from collections import Counter
from pathlib import Path

from .config import Config, load_config
from .corpus.download import download_all, parse_paper_list
from .eval.metrics import evaluate
from .extract.sections import extract_sections
from .generate.run import load_papers, load_prompt, run_setup
from .paths import (
    annotation_path,
    brief_path,
    draft_path,
    metrics_report_path,
    removed_path,
    reports_dir,
    reports_slug,
    row_for_stem,
    sections_path,
)
from .pipeline import STAGES, run_pipeline
from .scrub.distil import SETUP_DISTIL, distil_for_setup
from .scrub.gazetteer import Gazetteer
from .scrub.guard import category_of, strip_leakage

logger = logging.getLogger("exdeval")


# --------------------------------------------------------------------------- commands
def cmd_download(config: Config, _args: argparse.Namespace) -> None:
    papers = parse_paper_list(config.paths.corpus_list)
    download_all(papers, config.paths.papers, config=config)


def cmd_extract(config: Config, _args: argparse.Namespace) -> None:
    pdfs = sorted(config.paths.papers.glob("*.pdf"))
    if not pdfs:
        logger.warning("no PDFs in %s — run `exdeval download` first", config.paths.papers)
    config.paths.sections.mkdir(parents=True, exist_ok=True)
    for pdf in pdfs:
        stem = pdf.stem  # PDFs are named by canonical stem
        sections = extract_sections(pdf)
        # Persist ONLY the model-facing sections. The experimental section is the answer region —
        # it is found during extraction (to bound the other sections) but never written to disk, so
        # no copy of the answer ever sits in the inputs tree. The gold lives sealed in annotations/.
        sections_path(config, stem).write_text(
            json.dumps(sections.model_facing(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("extracted %s", stem)


def cmd_distil(config: Config, args: argparse.Namespace) -> None:
    setup = args.setup
    if setup not in SETUP_DISTIL:
        raise SystemExit(f"no distil spec for setup {setup} (have {sorted(SETUP_DISTIL)})")

    spec = SETUP_DISTIL[setup]
    gz = Gazetteer.load(config.paths.lexicons)
    # Guard-only setups (e.g. Setup 2: full methodology) make no model call, so no client/API key.
    client = None
    if spec.summarise:
        from .generate.client import build_distiller

        client = build_distiller(config)
    mode = "distil" if spec.summarise else "guard-only (full section)"
    inputs_dir = config.inputs_dir(setup)
    inputs_dir.mkdir(parents=True, exist_ok=True)

    failures = 0
    for sec_path in sorted(config.paths.sections.glob("*.json")):
        stem = sec_path.stem
        try:
            sections = json.loads(sec_path.read_text(encoding="utf-8"))
            draft = distil_for_setup(setup, sections, client=client)
            clean, removed = strip_leakage(draft, gz)
            if _is_degenerate_brief(clean):
                raise ValueError(
                    f"draft is empty/near-empty ({len(clean.strip())} chars) — "
                    f"section(s) missing from extraction? Refusing to write it."
                )
            draft_path(config, stem, setup=setup).write_text(clean, encoding="utf-8")
            removed_path(config, stem, setup=setup).write_text(
                json.dumps(removed, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            logger.info(
                "prepared [setup %d · %s] %s (guard removed %d terms)",
                setup,
                mode,
                stem,
                len(removed),
            )
        except Exception as exc:  # noqa: BLE001 - log and continue, never abort the batch
            failures += 1
            logger.error("FAILED to prepare %s: %s", stem, exc)
    if failures:
        logger.warning("prepare finished with %d failure(s) — re-run to retry them", failures)


def _gold_answer_names(config: Config, stem: str) -> set[str]:
    """Names (>=2 chars) in a paper's GOLD design — used ONLY to QA briefs, never to feed a model.

    Short names (T5, F1, WS, ML) are real, discriminating answers and ARE checked — the word-boundary
    match below keeps them precise (T5 never fires inside T5000).
    """
    path = annotation_path(config, stem)
    if not path.is_file():
        return set()
    design = json.loads(path.read_text(encoding="utf-8")).get("experimental_design", {})
    names: set[str] = set()
    for category in ("datasets", "baselines", "metrics", "significance_tests"):
        for item in design.get(category, []):
            name = (item.get("name") or "").strip()
            if len(name) >= 2:
                names.add(name)
    return names


def _normalize_alnum(text: str) -> str:
    """Lowercase alnum-only view — spacing/punctuation variants collapse to one form."""
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _gold_surface_variants(name: str, aliases: dict[str, str]) -> set[str]:
    """A gold name plus every alias surface tied to it (variant → canonical and back)."""
    variants = {name}
    low = name.strip().lower()
    canonical = aliases.get(low)  # alias table maps variant(lower) → canonical
    if canonical:
        variants.add(canonical)
    canon_low = (canonical or name).strip().lower()
    for variant, canon in aliases.items():
        if canon.strip().lower() == canon_low:
            variants.add(variant)
            variants.add(canon)
    return {v for v in variants if v.strip()}


# Normalised-substring matching only for names long enough that a bare substring is unambiguous.
_MIN_NORM_MATCH = 5


def _leaked_gold_names(
    brief: str, gold_names: set[str], aliases: dict[str, str] | None = None
) -> list[str]:
    """Gold answer names that survive in a brief — i.e. leaks the freeze must refuse.

    Hardened audit (deliberately STRICTER than the guard):
    1. word-boundary, case-insensitive surface match — all lengths, so short names (T5, F1) count;
    2. spacing/punctuation-insensitive match (alnum-normalised substring) for names >= 5 alnum chars,
       so ``CNN/Daily Mail`` cannot evade a gold ``CNN/DailyMail``;
    3. every gold name is expanded through the alias table, so a surviving known variant (``CNNDM``)
       is caught even though the gold spells it differently.
    False positives are acceptable here: this gate only flags for human review / blocks freezing.
    """
    aliases = aliases or {}
    lowered = brief.lower()
    normalized, offsets = _normalize_alnum_with_offsets(brief)
    leaked: set[str] = set()
    for gold in gold_names:
        for surface in _gold_surface_variants(gold, aliases):
            s = surface.lower()
            if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", lowered):
                leaked.add(gold)
                break
            ns = _normalize_alnum(s)
            if len(ns) >= _MIN_NORM_MATCH and _normalized_hit(ns, brief, normalized, offsets):
                leaked.add(gold)
                break
    return sorted(leaked)


def _normalize_alnum_with_offsets(text: str) -> tuple[str, list[int]]:
    """``_normalize_alnum`` plus, for each kept character, its index in the original text."""
    kept: list[str] = []
    offsets: list[int] = []
    for i, char in enumerate(text.lower()):
        if char.isascii() and char.isalnum():
            kept.append(char)
            offsets.append(i)
    return "".join(kept), offsets


def _is_word_char(char: str) -> bool:
    return char.isascii() and char.isalnum()


def _normalized_hit(needle: str, text: str, normalized: str, offsets: list[int]) -> bool:
    """Is ``needle`` present in the normalised text *at whole-word boundaries*?

    The normalised comparison exists so a gold ``CNNDailyMail`` still catches a brief's
    ``CNN/Daily Mail`` — punctuation and spacing must not let a name through. But dropping every
    separator also fuses adjacent words, and a bare substring test then matches across the join: the
    phrase "a new quote recommendation model" normalises to ``...anewquoterecommendation...``, which
    contains ``quoter``, so a gold ``QuoteR`` was reported as leaked from a brief that never named
    it. That false positive cannot be fixed by curating lexicons — the phrase is ordinary English —
    and it blocks ``freeze`` outright, which is why an arbitrary corpus could never be frozen.

    So a normalised match must also begin where a word begins and end where a word ends in the
    original text. ``CNN/Daily Mail`` still matches (starts at ``C``, ends at ``l``); the
    ``quote recommendation`` join does not, because it would end inside "recommendation".
    """
    start = normalized.find(needle)
    while start != -1:
        first = offsets[start]
        last = offsets[start + len(needle) - 1]
        starts_word = first == 0 or not _is_word_char(text[first - 1])
        ends_word = last == len(text) - 1 or not _is_word_char(text[last + 1])
        if starts_word and ends_word:
            return True
        start = normalized.find(needle, start + 1)
    return False


# A draft this short cannot be a real brief (Setup 1 is 3-5 sentences; Setups 2-3 are full sections).
# Guards against the silent-empty-section failure: an empty input would pass the leak-gate vacuously.
MIN_BRIEF_CHARS = 100


def _is_degenerate_brief(text: str) -> bool:
    """True for empty/near-empty drafts that must never be frozen or generated against."""
    return len(text.strip()) < MIN_BRIEF_CHARS


def cmd_verify(config: Config, args: argparse.Namespace) -> None:
    setup = args.setup
    inputs_dir = config.inputs_dir(setup)
    drafts = sorted(inputs_dir.glob("*.draft.txt"))
    if not drafts:
        logger.warning(
            "no draft briefs in %s — run `exdeval distil --setup %d` first", inputs_dir, setup
        )

    gz = Gazetteer.load(config.paths.lexicons)  # aliases expand the gold names the audit checks
    leaky: dict[str, list[str]] = {}
    degenerate: list[str] = []
    total_removed = 0
    for draft_file in drafts:
        stem = draft_file.name.removesuffix(".draft.txt")
        brief = draft_file.read_text(encoding="utf-8")
        removed_file = removed_path(config, stem, setup=setup)
        removed = (
            json.loads(removed_file.read_text(encoding="utf-8")) if removed_file.is_file() else []
        )
        total_removed += len(removed)
        if _is_degenerate_brief(brief):
            degenerate.append(stem)
            print(f"[EMPTY] {stem}  -> brief is empty/near-empty ({len(brief.strip())} chars)")
            continue
        leaks = _leaked_gold_names(brief, _gold_answer_names(config, stem), aliases=gz.aliases)
        if leaks:
            leaky[stem] = leaks
            print(f"[LEAK] {stem}  -> gold names still present: {leaks}")
        else:
            print(f"[ ok ] {stem}  (guard removed {len(removed)})")
        if args.show_briefs:
            print("       " + " ".join(brief.split()))

    print(
        f"\n{len(drafts)} briefs · {total_removed} terms guarded · {len(leaky)} with residual leaks"
        + (f" · {len(degenerate)} empty" if degenerate else "")
    )

    if args.freeze:
        if not getattr(args, "allow_generate", False):
            raise SystemExit(
                "REFUSING to freeze without --allow-generate.\n"
                "Freezing commits the drafts as the model inputs (manually gated). "
                "Re-run with --allow-generate once you intend to; plain `verify` stays read-only."
            )
        if leaky or degenerate:
            if leaky:
                print("\nREFUSING to freeze — these briefs still contain a gold answer name:")
                for stem, names in leaky.items():
                    print(f"  {stem}: {names}")
                print(
                    "Add the names to data/lexicons/ and re-run distil (or re-guard), "
                    "then verify again."
                )
            if degenerate:
                print("\nREFUSING to freeze — these briefs are empty/near-empty (bad extraction?):")
                for stem in degenerate:
                    print(f"  {stem}")
            raise SystemExit(1)
        for draft_file in drafts:
            stem = draft_file.name.removesuffix(".draft.txt")
            brief_path(config, stem, setup=setup).write_text(
                draft_file.read_text(encoding="utf-8"), encoding="utf-8"
            )
        logger.info("FROZEN %d briefs -> %s", len(drafts), inputs_dir)
    elif drafts:
        print("Review above, then re-run with --freeze to commit the frozen inputs.")


def cmd_generate(config: Config, args: argparse.Namespace) -> None:
    if not getattr(args, "allow_generate", False):
        raise SystemExit(
            "REFUSING to generate without --allow-generate.\n"
            "Generation calls the LLM (real API cost) and is manually gated. "
            "Re-run with --allow-generate once you intend to spend calls."
        )
    setup = args.setup
    papers = load_papers(config)
    for stem in _frozen_stems(config, setup):
        run_setup(setup, stem, config=config, papers=papers)


def _frozen_stems(config: Config, setup: int) -> list[str]:
    """Stems with a frozen brief for ``setup`` that the manifest knows about."""
    frozen = sorted(config.inputs_dir(setup).glob("*.txt"))
    frozen = [p for p in frozen if not p.name.endswith(".draft.txt")]
    if not frozen:
        logger.warning(
            "no frozen briefs — run `exdeval verify --setup %d --freeze --allow-generate` first",
            setup,
        )
    stems = []
    for brief_file in frozen:
        try:
            row_for_stem(brief_file.stem, config=config)
        except KeyError:
            logger.error("skip %s: stem not in manifest", brief_file.stem)
            continue
        stems.append(brief_file.stem)
    return stems


def _generate_and_score(cfg, setup, stems, gold, aliases, papers) -> tuple[dict, list[str]]:
    """Generate every stem under ``cfg`` (cache-aware) and score the result against ``gold``."""
    failed = []
    for stem in stems:
        try:
            run_setup(setup, stem, config=cfg, papers=papers)
        except RuntimeError as exc:  # malformed JSON after retries: score the rest
            logger.error("setup %d %s: %s", setup, stem, exc)
            failed.append(stem)
    return evaluate(gold, _load_designs(cfg.generations_dir(setup)), aliases=aliases), failed


def cmd_select_prompt(config: Config, args: argparse.Namespace) -> None:
    """Pick a generate prompt on the VALIDATION corpus, never on the scored test set.

    Each candidate template generates designs for every frozen validation brief into its own folder
    and is scored like ``eval``; candidates are ranked by mean micro-F1 over the three categories.
    The winner is then written into the test config by hand, and the test set is run once.
    """
    if reports_slug(config) is None:
        raise SystemExit(
            f"REFUSING to select prompts with {config.source.name}: that is the scored test set.\n"
            "Run against the validation corpus, e.g. `exdeval --config config.validation.yaml "
            "select-prompt ...`."
        )
    if not args.allow_generate:
        raise SystemExit(
            "REFUSING to run without --allow-generate "
            f"({len(args.candidates)} candidates x every validation brief = real API calls)."
        )
    for candidate in args.candidates:
        load_prompt(candidate)  # fail on a typo before any call is spent
    gz = Gazetteer.load(config.paths.lexicons)
    gold = _load_designs(config.paths.annotations)
    papers = load_papers(config)
    stems = _frozen_stems(config, args.setup)
    base_dir = config.paths.generations

    ranking = []
    for candidate in args.candidates:
        cfg = config.model_copy(deep=True)
        setattr(cfg.prompts, f"setup{args.setup}", candidate)
        cfg.paths.generations = base_dir.with_name(f"{base_dir.name}-prompts") / candidate
        report, failed = _generate_and_score(cfg, args.setup, stems, gold, gz.aliases, papers)
        micro = {c: d["micro"]["f1"] for c, d in report["per_category"].items()}
        ranking.append(
            {
                "prompt": candidate,
                "n_papers": report["n_papers"],
                "failed": failed,
                "micro_f1": micro,
                "mean_micro_f1": round(statistics.mean(micro.values()), 4) if micro else 0.0,
            }
        )
    ranking.sort(key=lambda r: r["mean_micro_f1"], reverse=True)

    out = reports_dir(config) / f"prompt_selection_setup{args.setup}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {"setup": args.setup, "corpus": str(config.source), "ranking": ranking}, indent=2
        ),
        encoding="utf-8",
    )
    print(f"\nSetup {args.setup} prompt selection on {len(stems)} validation papers")
    for r in ranking:
        cats = "  ".join(f"{c} {f:.3f}" for c, f in r["micro_f1"].items())
        print(f"  {r['prompt']:14s} mean {r['mean_micro_f1']:.3f}   {cats}")
    print(f"\nselected: {ranking[0]['prompt']} — set prompts.setup{args.setup} in config.yaml")
    print(f"wrote {out}")


def cmd_agreement(config: Config, args: argparse.Namespace) -> None:
    """Inter-annotator agreement between this corpus's gold and a second annotator's files.

    Agreement on set-valued annotation is pairwise F1 under the same matcher used for scoring (it is
    symmetric, so neither annotator is privileged). Cohen's kappa needs a closed set of negative
    items, which name lists do not have.
    """
    gz = Gazetteer.load(config.paths.lexicons)
    primary = _load_designs(config.paths.annotations)
    second = _load_designs(Path(args.other))
    report = evaluate(primary, second, aliases=gz.aliases)
    if not report["n_papers"]:
        raise SystemExit(f"no annotation files in {args.other} share a stem with the gold")
    out = reports_dir(config) / "annotator_agreement.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nInter-annotator agreement (pairwise F1) over {report['n_papers']} papers")
    for cat, d in report["per_category"].items():
        print(f"  {cat:10s} micro-F1 {d['micro']['f1']:.3f}   macro-F1 {d['macro_f1']:.3f}")
    print(f"wrote {out}")


def cmd_decontaminate(config: Config, args: argparse.Namespace) -> None:
    """Recompute the three-way comparison without the papers the closed-book probe can reconstruct."""
    from .contamination.decontaminate import decontaminated_report, decontaminated_report_path
    from .contamination.probe import probe_report_path

    probe_path = Path(args.probe_report) if args.probe_report else probe_report_path(config)
    if not probe_path.is_file():
        raise SystemExit(
            f"no probe report at {probe_path} — run `exdeval probe` or pass --probe-report"
        )
    report = decontaminated_report(config, probe_path, args.thresholds)
    out = decontaminated_report_path(config)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for a in report["analyses"]:
        label = (
            "full test set"
            if a["threshold"] is None
            else f"exclude closed-book F1 >= {a['threshold']}"
        )
        print(f"\n{label}: {len(a['excluded'])} excluded, N = {a['n_papers']}")
        for setup, m in a["micro"].items():
            print(f"  S{setup}  " + "  ".join(f"{c} {m[c]['f1']:.3f}" for c in m))
        sig = [t for t in a["tests"] if t["significant_at_0.05_holm"]]
        for t in sig:
            print(
                f"  significant: {t['pair']} {t['category']} mean dF1 {t['mean_f1_delta']:+.3f} (Holm p {t['p_holm']})"
            )
        if not sig:
            print("  significant: none after Holm correction")
    print(f"\nwrote {out}")


def _spread(values: list[float]) -> dict:
    return {
        "mean": round(statistics.mean(values), 4),
        "std": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
        "min": min(values),
        "max": max(values),
    }


def cmd_variance(config: Config, args: argparse.Namespace) -> None:
    """Sampling variance: k generations per paper at temperature > 0, scored like ``eval``.

    The reported numbers come from one temperature-0 pass; this measures how much micro-F1 moves
    when the generator samples instead. Each sample writes to its own generations folder next to
    the scored one, and the temperature + sample index join the cache key, so the scored record is
    never read or overwritten. Re-running is free for samples already on disk.
    """
    if not args.allow_generate:
        raise SystemExit(
            "REFUSING to run without --allow-generate.\n"
            f"This makes up to k x papers x setups model calls (k={args.k}; real API cost)."
        )
    if args.temperature <= 0 or args.k < 2:
        raise SystemExit("variance needs --temperature > 0 and --k >= 2")
    gz = Gazetteer.load(config.paths.lexicons)
    gold = _load_designs(config.paths.annotations)
    papers = load_papers(config)
    base_dir = config.paths.generations
    for setup in args.setup:
        stems = _frozen_stems(config, setup)
        samples = []
        for i in range(args.k):
            cfg = config.model_copy(deep=True)
            cfg.generation.temperature = args.temperature
            cfg.generation.sample = i
            cfg.paths.generations = (
                base_dir.with_name(f"{base_dir.name}-variance") / f"t{args.temperature}-s{i}"
            )
            report, failed = _generate_and_score(cfg, setup, stems, gold, gz.aliases, papers)
            samples.append(
                {
                    "sample": i,
                    "n_papers": report["n_papers"],
                    "failed": failed,
                    "micro_f1": {c: d["micro"]["f1"] for c, d in report["per_category"].items()},
                    "macro_f1": {c: d["macro_f1"] for c, d in report["per_category"].items()},
                }
            )

        reference = None
        ref_path = metrics_report_path(config, setup=setup)
        if ref_path.is_file():
            ref = json.loads(ref_path.read_text(encoding="utf-8"))["per_category"]
            reference = {c: d["micro"]["f1"] for c, d in ref.items()}
        cats = samples[0]["micro_f1"].keys()
        out_report = {
            "setup": setup,
            "generator_model": config.models.generator,
            "temperature": args.temperature,
            "k": args.k,
            "temperature0_micro_f1": reference,
            "micro_f1": {c: _spread([s["micro_f1"][c] for s in samples]) for c in cats},
            "macro_f1": {c: _spread([s["macro_f1"][c] for s in samples]) for c in cats},
            "samples": samples,
        }
        out = reports_dir(config) / f"setup{setup}_variance_t{args.temperature}_k{args.k}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(out_report, ensure_ascii=False, indent=2), encoding="utf-8")

        print(f"\nSetup {setup} — micro-F1 over k={args.k} samples at T={args.temperature}")
        print(f"  {'category':10s} {'T=0':>6} {'mean':>6} {'std':>6} {'min':>6} {'max':>6}")
        for c, d in out_report["micro_f1"].items():
            t0 = f"{reference[c]:.3f}" if reference else "   -  "
            print(f"  {c:10s} {t0:>6} {d['mean']:.3f} {d['std']:.3f} {d['min']:.3f} {d['max']:.3f}")
        print(f"wrote {out}")


def _load_designs(directory) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in sorted(directory.glob("*.json")):
        out[f.stem] = json.loads(f.read_text(encoding="utf-8")).get("experimental_design", {})
    return out


def cmd_eval(config: Config, args: argparse.Namespace) -> None:
    setup = args.setup
    gz = Gazetteer.load(config.paths.lexicons)
    gold = _load_designs(config.paths.annotations)
    pred = _load_designs(config.generations_dir(setup))
    if not pred:
        logger.warning(
            "no generations for setup %d — run `exdeval generate --setup %d --allow-generate` first",
            setup,
            setup,
        )
        return

    report = evaluate(gold, pred, aliases=gz.aliases)
    out = metrics_report_path(config, setup=setup)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nSetup {setup} — name-set match P/R/F1 over {report['n_papers']} papers")
    print(f"  {'category':10s} {'P':>6} {'R':>6} {'F1':>6}   tp/fp/fn   macro-F1")
    for cat, d in report["per_category"].items():
        m = d["micro"]
        print(
            f"  {cat:10s} {m['precision']:.3f} {m['recall']:.3f} {m['f1']:.3f}   "
            f"{m['tp']}/{m['fp']}/{m['fn']}   {d['macro_f1']:.3f}"
        )
    print(f"\nwrote {out}")


def cmd_strip_report(config: Config, args: argparse.Namespace) -> None:
    """Per-paper guard strip report for a setup → results/reports/setup{N}_strip_report.csv.

    For each prepared paper: how many terms the guard removed (by category), the removed surface forms,
    and whether the leak-gate finds any gold answer name still present. This is the human-review
    artifact for the larger Setup 2 surface — read it before generation.
    """
    setup = args.setup
    gz = Gazetteer.load(config.paths.lexicons)
    inputs_dir = config.inputs_dir(setup)
    removed_files = sorted(inputs_dir.glob("*.removed.json"))
    if not removed_files:
        logger.warning(
            "no prepared inputs in %s — run `exdeval distil --setup %d` first", inputs_dir, setup
        )
        return

    rows: list[dict[str, object]] = []
    total_leaky = 0
    for removed_file in removed_files:
        stem = removed_file.name.removesuffix(".removed.json")
        removed = json.loads(removed_file.read_text(encoding="utf-8"))
        counts = Counter(category_of(t, gz) for t in removed)
        # Leak-gate over the frozen brief if present, else the draft.
        src = brief_path(config, stem, setup=setup)
        if not src.is_file():
            src = draft_path(config, stem, setup=setup)
        leaks: list[str] = []
        if src.is_file():
            leaks = _leaked_gold_names(
                src.read_text(encoding="utf-8"),
                _gold_answer_names(config, stem),
                aliases=gz.aliases,
            )
        if leaks:
            total_leaky += 1
        rows.append(
            {
                "stem": stem,
                "removed_total": len(removed),
                "datasets": counts.get("dataset", 0),
                "metrics": counts.get("metric", 0),
                "baselines": counts.get("baseline", 0),
                "numbers": counts.get("number", 0),
                "leak_flag": "LEAK" if leaks else "ok",
                "leaked_gold_names": "; ".join(leaks),
                "removed_terms": "; ".join(dict.fromkeys(removed)),  # unique, order-preserving
            }
        )

    out = reports_dir(config) / f"setup{setup}_strip_report.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "stem",
        "removed_total",
        "datasets",
        "metrics",
        "baselines",
        "numbers",
        "leak_flag",
        "leaked_gold_names",
        "removed_terms",
    ]
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    total_removed = sum(int(r["removed_total"]) for r in rows)
    print(
        f"Setup {setup} strip report: {len(rows)} papers · {total_removed} terms removed · "
        f"{total_leaky} with residual leak-gate flags"
    )
    print(f"wrote {out}")


def cmd_run(config: Config, args: argparse.Namespace) -> None:
    """Run the whole pipeline end to end (download → … → eval), or a slice via --start/--stop."""
    run_pipeline(
        config,
        setup=args.setup,
        start=args.start,
        stop=args.stop,
        allow_generate=args.allow_generate,
    )


def _print_probe_summary(report: dict, config: Config) -> None:
    from .contamination.probe import probe_report_path

    print(f"\nContamination probe — {report['n_papers']} papers, closed-book (title+venue only)")
    for cat, d in report.get("overall_closed_book", {}).items():
        print(f"  {cat:10s} closed-book F1 {d['micro']['f1']:.3f}")
    print(
        f"  suspect memorised (mean F1 >= {report['flag_threshold']}): "
        f"{report['n_suspect_memorised']}/{report['n_papers']}"
    )
    print(f"wrote {probe_report_path(config)}")


def cmd_probe(config: Config, args: argparse.Namespace) -> None:
    """Contamination/memorisation probe: closed-book (title+venue only) generation vs gold.

    Gated: a dry run by default (builds prompts, calls nothing). ``--allow-run`` actually calls the
    model (real API cost); ``--score-only`` re-scores existing probe outputs offline.
    """
    from .contamination.probe import build_probe_prompt, run_probe, score_probe
    from .generate.client import build_generator
    from .generate.run import load_papers
    from .paths import row_for_stem

    if args.score_only:
        _print_probe_summary(score_probe(config), config)
        return

    stems = [p.stem for p in sorted(config.paths.annotations.glob("*.json"))]
    papers = load_papers(config)

    if not args.allow_run:
        example = next(
            (
                build_probe_prompt(papers[row_for_stem(s, config=config).anthology_id])
                for s in stems
                if row_for_stem(s, config=config).anthology_id in papers
            ),
            None,
        )
        print(f"[dry run] {len(stems)} papers ready for the closed-book contamination probe.")
        key_name = config.api_key_name_for_model(config.models.generator)
        print(f"This calls the model once per paper (real API cost, uses {key_name}).")
        print("Pass --allow-run to proceed, or --score-only to score existing outputs offline.")
        if example:
            print("\nExample probe prompt (first paper):\n" + "-" * 60 + f"\n{example}")
        return

    client = build_generator(config)
    for stem in stems:
        run_probe(stem, config=config, client=client, papers=papers)
    _print_probe_summary(score_probe(config), config)


# --------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exdeval", description="Leakage-guarded design generation."
    )
    parser.add_argument("--config", default="config.yaml", help="path to config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("download", help="fetch PDFs from the corpus list").set_defaults(
        func=cmd_download
    )
    sub.add_parser("extract", help="PDFs -> section JSON").set_defaults(func=cmd_extract)

    p_distil = sub.add_parser(
        "distil", help="sections -> draft briefs (distiller model from config; API cost) + guard"
    )
    p_distil.add_argument("--setup", type=int, default=1)
    p_distil.set_defaults(func=cmd_distil)

    p_verify = sub.add_parser("verify", help="leak-check briefs; freeze with --freeze")
    p_verify.add_argument("--setup", type=int, default=1)
    p_verify.add_argument("--freeze", action="store_true", help="commit drafts as frozen inputs")
    p_verify.add_argument("--show-briefs", action="store_true", help="print each brief's full text")
    p_verify.add_argument(
        "--allow-generate",
        action="store_true",
        help="required together with --freeze — freezing commits the model inputs (manually gated)",
    )
    p_verify.set_defaults(func=cmd_verify)

    p_generate = sub.add_parser("generate", help="frozen briefs -> configured model generations")
    p_generate.add_argument("--setup", type=int, default=1)
    p_generate.add_argument(
        "--allow-generate",
        action="store_true",
        help="required — generation spends real API calls and is manually gated",
    )
    p_generate.set_defaults(func=cmd_generate)

    p_eval = sub.add_parser("eval", help="score generations vs gold (name-set P/R/F1)")
    p_eval.add_argument("--setup", type=int, default=1)
    p_eval.set_defaults(func=cmd_eval)

    p_var = sub.add_parser(
        "variance", help="k sampled generations per paper at T > 0 -> micro-F1 spread"
    )
    p_var.add_argument("--setup", type=int, nargs="+", default=[1])
    p_var.add_argument("--k", type=int, default=5, help="samples per paper")
    p_var.add_argument("--temperature", type=float, default=0.7)
    p_var.add_argument(
        "--allow-generate",
        action="store_true",
        help="required — every sample is a real API call",
    )
    p_var.set_defaults(func=cmd_variance)

    p_sel = sub.add_parser(
        "select-prompt", help="rank candidate prompts on the validation corpus (never the test set)"
    )
    p_sel.add_argument("--setup", type=int, default=1)
    p_sel.add_argument("--candidates", nargs="+", required=True, help="prompt versions to compare")
    p_sel.add_argument("--allow-generate", action="store_true", help="required — real API calls")
    p_sel.set_defaults(func=cmd_select_prompt)

    p_agree = sub.add_parser("agreement", help="inter-annotator agreement vs a second annotator")
    p_agree.add_argument("--other", required=True, help="folder of the second annotator's gold")
    p_agree.set_defaults(func=cmd_agreement)

    p_decon = sub.add_parser(
        "decontaminate", help="re-run the comparison without probe-flagged papers (offline)"
    )
    p_decon.add_argument("--probe-report", help="default: this config's contamination_probe.json")
    p_decon.add_argument("--thresholds", type=float, nargs="+", default=[0.5, 0.4, 0.3])
    p_decon.set_defaults(func=cmd_decontaminate)

    p_strip = sub.add_parser(
        "strip-report", help="per-paper guard strip report (CSV) for human review"
    )
    p_strip.add_argument("--setup", type=int, default=2)
    p_strip.set_defaults(func=cmd_strip_report)

    p_run = sub.add_parser(
        "run", help="run the whole pipeline end to end (download -> ... -> eval)"
    )
    p_run.add_argument("--setup", type=int, default=1)
    p_run.add_argument("--start", choices=STAGES, default="download", help="first stage to run")
    p_run.add_argument("--stop", choices=STAGES, default="eval", help="last stage to run")
    p_run.add_argument(
        "--allow-generate",
        action="store_true",
        help="required to run gated stages (freeze, generate) — real API cost, manually gated",
    )
    p_run.set_defaults(func=cmd_run)

    p_probe = sub.add_parser(
        "probe", help="contamination probe: closed-book (title+venue) design vs gold"
    )
    p_probe.add_argument(
        "--allow-run", action="store_true", help="actually call the model (real API cost)"
    )
    p_probe.add_argument(
        "--score-only", action="store_true", help="score existing probe outputs offline (no API)"
    )
    p_probe.set_defaults(func=cmd_probe)

    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config(args.config)
    args.func(config, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
