"""Contamination / memorisation probe (robustness check).

Closed-book test: prompt the generator with ONLY a paper's publication details (title, authors,
venue, year) — no abstract, method, or results — and ask it to reproduce that paper's experimental
design. If the model can do this well, it has likely memorised the paper during pre-training, and that
paper's normal ("open-book") score is contaminated. The probe output is scored with the *same*
name-set matcher as the main results, so a paper's closed-book F1 and its open-book Setup 1 F1 are
directly comparable.

This is a *measurement*, deliberately outside the leakage-guarded pipeline: it gives the model the
paper's identity on purpose. It never reads gold as input, and writes to its own generations dir
(``data/generations/probe/``) and report (``results/reports/contamination_probe.json``).
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from ..config import Config
from ..eval.metrics import CATEGORIES, evaluate
from ..generate.client import DiskCache, ModelClient, build_generator, content_hash
from ..generate.run import _generate_design, _parse_design, load_papers, load_prompt
from ..paths import metrics_report_path, reports_dir, row_for_stem
from ..schemas import GenerationRecord, PaperRecord
from ..scrub.gazetteer import Gazetteer

logger = logging.getLogger(__name__)

PROBE_PROMPT_VERSION = "probe.v1"


def _venue(anthology_id: str) -> str:
    """``2022.acl-long.1`` -> ``ACL 2022`` (best-effort; falls back to the raw id)."""
    parts = anthology_id.split(".")
    if len(parts) >= 2 and parts[0].isdigit():
        return f"{parts[1].split('-')[0].upper()} {parts[0]}"
    return anthology_id


def build_probe_input(paper: PaperRecord) -> str:
    """The closed-book context: publication details only — NO abstract/method/results."""
    authors = ", ".join(paper.authors) if paper.authors else "(authors not listed)"
    return (
        f"Title: {paper.title}\n"
        f"Authors: {authors}\n"
        f"Venue: {_venue(paper.anthology_id)}\n"
        f"Year: {paper.year}\n"
        f"Anthology ID: {paper.anthology_id}"
    )


def build_probe_prompt(paper: PaperRecord) -> str:
    """Full probe prompt: closed-book template + this paper's publication details."""
    return load_prompt(PROBE_PROMPT_VERSION).replace("{brief}", build_probe_input(paper))


def probe_dir(config: Config):
    """Where closed-book probe generations land — a sibling of the real generations, kept apart."""
    return config.paths.generations / "probe"


def probe_report_path(config: Config):
    """Destination for the scored probe report (memorisation flags + open/closed-book comparison)."""
    return reports_dir(config) / "contamination_probe.json"


def run_probe(
    stem: str,
    *,
    config: Config,
    client: ModelClient | None = None,
    papers: dict[str, PaperRecord] | None = None,
) -> GenerationRecord:
    """Closed-book generate (or cache-load) one paper's design and persist it. Temperature 0, cached."""
    if papers is None:
        papers = load_papers(config)
    row = row_for_stem(stem, config=config)
    if row.anthology_id not in papers:
        raise KeyError(f"{row.anthology_id} (stem {stem}) not in corpus list")
    paper = papers[row.anthology_id]

    generator_model = client.model if client is not None else config.models.generator
    probe_input = build_probe_input(paper)
    # Key includes the prompt TEXT so editing probe.v1.txt can never replay stale cached output.
    cache_key = content_hash(
        probe_input, PROBE_PROMPT_VERSION, load_prompt(PROBE_PROMPT_VERSION), generator_model
    )
    out_path = probe_dir(config) / f"{stem}.json"

    if out_path.is_file():
        existing = GenerationRecord.model_validate_json(out_path.read_text(encoding="utf-8"))
        if existing.provenance.get("input_hash") == cache_key:
            logger.info("skip   %s (cache hit, unchanged)", stem)
            return existing

    cache = DiskCache(config.paths.cache)
    cached = cache.get(cache_key)
    provider_metadata: dict = {}
    if cached is not None:
        design = _parse_design(cached["response"])
        provider_metadata = cached.get("provider_metadata", {})
        logger.info("reuse  %s (cached model response)", stem)
    else:
        if client is None:
            client = build_generator(config)
        design, raw = _generate_design(
            client, build_probe_prompt(paper), max_retries=config.generation.max_retries
        )
        provider_metadata = getattr(client, "last_response_metadata", {})
        cache.set(cache_key, {"response": raw, "provider_metadata": provider_metadata})
        logger.info("ok     %s (closed-book generated)", stem)

    provenance = {
        "mode": "contamination probe (closed-book: title+venue+year only)",
        "generator_model": generator_model,
        "prompt_version": PROBE_PROMPT_VERSION,
        "input_hash": cache_key,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    if provider_metadata:
        provenance["provider_metadata"] = provider_metadata

    record = GenerationRecord(
        **paper.model_dump(),
        experimental_design=design,
        provenance=provenance,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return record


def _load_designs(directory) -> dict[str, dict]:
    """Load every ``<stem>.json`` in a dir into ``{stem: experimental_design}`` for scoring."""
    out: dict[str, dict] = {}
    for f in sorted(directory.glob("*.json")):
        out[f.stem] = json.loads(f.read_text(encoding="utf-8")).get("experimental_design", {})
    return out


def _mean_f1(cats: dict) -> float:
    """Macro-average F1 across the fixed CATEGORIES so probe and Setup 1 use the same headline number."""
    return round(sum(cats[c]["f1"] for c in CATEGORIES) / len(CATEGORIES), 4)


def score_probe(config: Config, *, flag_threshold: float = 0.5) -> dict:
    """Score closed-book predictions vs gold; flag likely-memorised papers; write the report.

    A paper is flagged ``suspect_memorised`` when its closed-book mean F1 >= ``flag_threshold`` — the
    model reproduced much of the real design from the title alone. Open-book Setup 1 F1 is attached
    per paper (when available) so the two are comparable at a glance.
    """
    gz = Gazetteer.load(config.paths.lexicons)
    gold = _load_designs(config.paths.annotations)
    pred = _load_designs(probe_dir(config))
    if not pred:
        logger.warning(
            "no probe generations in %s — run `exdeval probe --allow-run` first", probe_dir(config)
        )
    report = evaluate(gold, pred, aliases=gz.aliases)

    setup1_path = metrics_report_path(config, setup=1)
    open_book = {}
    if setup1_path.is_file():
        open_book = json.loads(setup1_path.read_text(encoding="utf-8")).get("per_paper", {})

    rows = []
    for stem, cats in report.get("per_paper", {}).items():
        cb = _mean_f1(cats)
        entry = {"stem": stem, "closed_book_f1": cb, "suspect_memorised": cb >= flag_threshold}
        if stem in open_book:
            entry["open_book_setup1_f1"] = _mean_f1(open_book[stem])
        rows.append(entry)
    rows.sort(key=lambda e: e["closed_book_f1"], reverse=True)

    out = {
        "generated_at": datetime.now(UTC).isoformat(),
        "flag_threshold": flag_threshold,
        "n_papers": report.get("n_papers", 0),
        "n_suspect_memorised": sum(1 for r in rows if r["suspect_memorised"]),
        "overall_closed_book": report.get("per_category", {}),
        "per_paper": rows,
    }
    dest = probe_report_path(config)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
