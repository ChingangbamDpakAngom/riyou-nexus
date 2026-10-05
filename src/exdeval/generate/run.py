"""Build input → call generator → validate → attach metadata + provenance → store.

``run_setup1`` is intentionally thin so Setups 2-3 can later collapse into a shared
``run_setup(setup, ...)`` that differs only in which input builder and prompt template it uses.

Determinism + reproducibility: generation runs at temperature 0 and is keyed by
``content_hash(input_text + prompt_version + generator_model)``. A re-run with unchanged input,
prompt and model is a no-op (cache hit); the model output is also disk-cached so the network is hit
at most once per (input, prompt, model).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from ..config import Config
from ..corpus.download import parse_paper_list
from ..paths import generation_path, row_for_stem
from ..schemas import ExperimentalDesign, GenerationRecord, PaperRecord
from ..scrub.build_input import build_setup_input
from ..scrub.distil import SETUP_DISTIL
from .client import DiskCache, ModelClient, build_generator, content_hash

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).parent / "prompts"


def load_papers(config: Config) -> dict[str, PaperRecord]:
    """Index the corpus list by anthology id (the canonical key for metadata attachment)."""
    papers = parse_paper_list(config.paths.corpus_list)
    return {p.anthology_id: p for p in papers}


def prompt_version_for(config: Config, setup: int) -> str:
    """The generate prompt version configured for a setup (e.g. ``setup1.v1``)."""
    try:
        return getattr(config.prompts, f"setup{setup}")
    except AttributeError as exc:
        raise ValueError(f"no prompt configured for setup {setup}") from exc


def load_prompt(prompt_version: str) -> str:
    """Read the versioned prompt template, e.g. ``setup1.v1`` → ``prompts/setup1.v1.txt``."""
    path = PROMPTS_DIR / f"{prompt_version}.txt"
    if not path.is_file():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


def build_prompt(config: Config, stem: str, *, setup: int) -> str:
    """Render the exact generator prompt for ``stem`` under ``setup``: template + frozen brief.

    Single source of truth for prompt assembly — both :func:`run_setup` and presentation/inspection
    code (e.g. the demo notebook) call this so what is shown is byte-for-byte what the model receives.
    """
    input_text = build_setup_input(config, stem, setup=setup)
    prompt_version = prompt_version_for(config, setup)
    return load_prompt(prompt_version).replace("{brief}", input_text)


def _extract_json(raw: str) -> dict:
    """Pull a JSON object out of a model response, tolerating ```json fences / stray prose."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.MULTILINE)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in model response")
    return json.loads(text[start : end + 1])


def _parse_design(raw: str) -> ExperimentalDesign:
    """Parse + validate the model's design block, forcing every prediction's citation empty."""
    design = ExperimentalDesign.model_validate(_extract_json(raw))
    for category in (design.datasets, design.baselines, design.metrics, design.significance_tests):
        for item in category:
            item.citation = ""  # predictions never carry citations; never scored
    return design


def _generate_design(
    client: ModelClient, prompt: str, *, max_retries: int
) -> tuple[ExperimentalDesign, str]:
    """Call the model and parse; retry once on malformed JSON, then fail loudly.

    Returns the validated design together with the raw response that produced it (so the caller can
    cache the exact text that parsed cleanly).
    """
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        raw = client.complete(prompt)
        try:
            return _parse_design(raw), raw
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            last_error = exc
            logger.warning("malformed generation (attempt %d): %s", attempt + 1, exc)
    raise RuntimeError(f"Generation failed to produce valid JSON after retries: {last_error}")


def run_setup(
    setup: int,
    stem: str,
    *,
    config: Config,
    client: ModelClient | None = None,
    papers: dict[str, PaperRecord] | None = None,
) -> GenerationRecord:
    """Generate (or load from cache) one paper's design for ``setup`` (keyed by ``stem``) and persist it.

    Setup-agnostic: the only per-setup differences are the frozen input file, the generate prompt
    version, and the output directory — all resolved from ``setup``. The stem is the filename
    authority; the manifest joins it to the corpus ``PaperRecord`` (whose ``anthology_id`` is the
    lookup key) for the metadata the pipeline attaches. ``client`` is injectable so tests pass a mock;
    in production it defaults to the Gemini generator.
    """
    if papers is None:
        papers = load_papers(config)
    row = row_for_stem(stem, config=config)
    if row.anthology_id not in papers:
        raise KeyError(
            f"{row.anthology_id} (stem {stem}) not found in corpus list {config.paths.corpus_list}"
        )
    paper = papers[row.anthology_id]

    input_text = build_setup_input(config, stem, setup=setup)
    prompt_version = prompt_version_for(config, setup)
    generator_model = client.model if client is not None else config.models.generator

    # The key hashes the prompt TEXT (not just its version name), so editing a template without
    # renaming it can never silently replay stale cached output. ``legacy_key`` (the pre-hardening
    # scheme) is still accepted on read so existing records/caches aren't re-billed.
    prompt_template = load_prompt(prompt_version)
    # Sampling settings join the key only when they leave the temperature-0 default, so the scored
    # record's keys are unchanged while a sampled run can never replay a temperature-0 response.
    gen = config.generation
    sampled = gen.temperature != 0 or gen.sample != 0
    sampling = (f"t={gen.temperature}", f"s={gen.sample}") if sampled else ()
    cache_key = content_hash(
        input_text, prompt_version, prompt_template, generator_model, *sampling
    )
    legacy_key = cache_key if sampled else content_hash(input_text, prompt_version, generator_model)
    out_path = generation_path(config, stem, setup=setup)

    # True no-op: an existing record produced from the same input/prompt/model.
    if out_path.is_file():
        existing = GenerationRecord.model_validate_json(out_path.read_text(encoding="utf-8"))
        if existing.provenance.get("input_hash") in (cache_key, legacy_key):
            logger.info("skip   %s (cache hit, unchanged)", stem)
            return existing

    cache = DiskCache(config.paths.cache)
    cached = cache.get(cache_key) or cache.get(legacy_key)
    provider_metadata: dict = {}
    if cached is not None:
        design = _parse_design(cached["response"])
        provider_metadata = cached.get("provider_metadata", {})
        logger.info("reuse  %s (cached model response)", stem)
    else:
        if client is None:
            client = build_generator(config)
        prompt = build_prompt(config, stem, setup=setup)  # single render path (template + brief)
        design, raw = _generate_design(client, prompt, max_retries=config.generation.max_retries)
        provider_metadata = getattr(client, "last_response_metadata", {})
        cache.set(
            cache_key,
            {"response": raw, "provider_metadata": provider_metadata},
        )
        logger.info("ok     %s (generated)", stem)

    # Guard-only setups (Setup 2: full methodology) make no distiller call — the provenance must say so.
    spec = SETUP_DISTIL.get(setup)
    guard_only = spec is not None and not spec.summarise
    provenance = {
        "setup": setup,
        "generator_model": generator_model,
        "distiller_model": "none (guard-only)" if guard_only else config.models.distiller,
        "input_mode": "full methodology, guarded" if guard_only else "distilled brief",
        "prompt_version": prompt_version,
        "temperature": gen.temperature,
        "sample": gen.sample,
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


def run_setup1(
    stem: str,
    *,
    config: Config,
    client: ModelClient | None = None,
    papers: dict[str, PaperRecord] | None = None,
) -> GenerationRecord:
    """Thin Setup 1 wrapper over :func:`run_setup` (kept for callers/tests)."""
    return run_setup(1, stem, config=config, client=client, papers=papers)
