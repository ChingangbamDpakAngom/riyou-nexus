"""LLM distiller: reduce a paper's section(s) to a short, specifics-free brief (reduce only).

The distiller model comes from ``config.yaml`` (``models.distiller``; the reported runs used
``gemini-2.5-flash`` — a single-LLM setup where Gemini both distils and generates as separate,
stateless temperature-0 calls).

Each setup feeds the distiller a different source — Setup 1 the idea (abstract + introduction),
Setup 2 the methodology — and a setup-appropriate system prompt, but the contract is identical:
**reduce only, never add or recall, and never mention any dataset, baseline, metric, evaluation
method, result, or number.** The distiller is a convenience, *not* trusted — whatever specifics it
leaves behind are caught by the deterministic guard afterwards (distil-then-guard). The model client
is injected so tests can mock it and no network is touched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

IDEA_SYSTEM = (
    "You compress a research paper's idea into a brief. You REDUCE only — never add, infer, or "
    "recall anything not present in the given text. State the problem and the proposed approach in "
    "3-5 sentences. Do NOT mention any dataset, baseline, metric, evaluation method, result, or "
    "number. Do NOT reference the experimental section. Output only the brief, no preamble."
)

METHOD_SYSTEM = (
    "You compress a research paper's METHOD into a brief. You REDUCE only — never add, infer, or "
    "recall anything not present in the given text. Describe the proposed method/approach (its key "
    "components and how they work) in 3-5 sentences. Do NOT mention any dataset, baseline, metric, "
    "evaluation method, result, or number, and do NOT describe the experimental setup. Output only "
    "the brief, no preamble."
)

RELATED_WORK_SYSTEM = (
    "You compress a research paper's RELATED WORK into a brief. You REDUCE only — never add, infer, "
    "or recall anything not present in the given text. Describe how the paper situates itself against "
    "prior work in 3-5 sentences. Do NOT mention any dataset, baseline, metric, evaluation method, "
    "result, or number, and do NOT describe the experimental setup. Output only the brief, no preamble."
)

# Backwards-compatible alias (Setup 1 imported this name).
DISTIL_SYSTEM_PROMPT = IDEA_SYSTEM


class _Client(Protocol):
    def complete(self, prompt: str, *, system: str | None = ...) -> str: ...


@dataclass(frozen=True)
class DistilSpec:
    """Which section(s) feed a setup's input, plus how they are reduced.

    ``summarise=True`` (Setup 1): an LLM compresses the section(s) to a short brief, using
    ``instruction`` + ``system``. ``summarise=False`` (Setup 2): **no model call** — the section text
    passes through verbatim and only the deterministic guard (applied downstream) strips the
    answer-specifics. The summarise vs verbatim asymmetry is the experiment's independent variable:
    Setup 1 = idea *summary*, Setup 2 = *detailed methodology* (see docs project plan).
    """

    sections: tuple[str, ...]
    instruction: str
    system: str
    summarise: bool = True


SETUP_DISTIL: dict[int, DistilSpec] = {
    1: DistilSpec(
        sections=("abstract", "introduction"),
        instruction=(
            "Distil the idea of this paper into a 3-5 sentence brief (problem + proposed approach), "
            "with every evaluation specific removed."
        ),
        system=IDEA_SYSTEM,
    ),
    2: DistilSpec(
        sections=("methodology",),
        # Setup 2 is the DETAILED-method condition: the full methodology is used verbatim (no LLM
        # rewrite) and only the guard strips dataset/baseline/metric names + result numbers. The
        # instruction/system below are kept for the record but are NOT called when summarise=False.
        instruction="(guard-only: full methodology used verbatim, then the guard strips specifics)",
        system=METHOD_SYSTEM,
        summarise=False,
    ),
    3: DistilSpec(
        sections=("related_work",),
        # Setup 3 is the RELATED-WORK condition: the full related_work section is used verbatim (no
        # LLM rewrite), mirroring Setup 2's guard-only construction, and only the guard strips
        # dataset/baseline/metric names + result numbers. NOTE: related-work legitimately names *other*
        # papers' datasets/baselines/metrics, which the gazetteer strips uniformly by vocabulary — so
        # redaction volume is expected to run higher here than in Setup 2; the per-paper leak-gate then
        # audits the frozen brief against *this* paper's gold. instruction/system kept for the record.
        instruction="(guard-only: full related work used verbatim, then the guard strips specifics)",
        system=RELATED_WORK_SYSTEM,
        summarise=False,
    ),
}


# PDF extraction preserves end-of-line hyphenation ("IEMO-\nCAP"), which splits entity names so the
# guard's surface patterns cannot see them (the hardened leak-gate caught exactly this). Rejoining
# hyphen+newline word breaks reassembles those names before the guard runs. The join drops the hyphen —
# right for split names (IEMOCAP), cosmetically imperfect for split compounds ("state-of-\nthe-art" →
# "state-ofthe-art") — an accepted trade-off: leakage-safety over prose polish.
_HYPHEN_BREAK = re.compile(r"(\w)-\s*\n\s*(\w)")


def _dehyphenate(text: str) -> str:
    return _HYPHEN_BREAK.sub(r"\1\2", text)


def _join_sections(sections: dict[str, str], keys: tuple[str, ...]) -> str:
    return "\n\n".join(_dehyphenate((sections.get(key) or "").strip()) for key in keys).strip()


def distil_for_setup(setup: int, sections: dict[str, str], *, client: _Client | None = None) -> str:
    """Produce a setup's draft input from its section(s).

    Setup 1 (``summarise=True``) calls the injected ``client`` to compress the section(s) to a brief.
    Setup 2 (``summarise=False``) returns the full section text verbatim — **no model call** — so the
    downstream guard alone removes the answer-specifics. ``client`` may be ``None`` for guard-only setups.
    """
    if setup not in SETUP_DISTIL:
        raise ValueError(f"no distil spec for setup {setup}")
    spec = SETUP_DISTIL[setup]
    # Guard-only setups (2, 3) skip the model entirely: verbatim section text is the safest input we
    # can hand to a deterministic guard, since nothing was rewritten and nothing was recalled.
    if not spec.summarise:
        return _join_sections(sections, spec.sections)
    if client is None:
        raise ValueError(f"setup {setup} distillation needs a model client (summarise=True)")
    # One labelled block per requested section, in spec order, so the prompt is stable across runs
    # for a given paper. Whatever the model returns is still untrusted — the downstream guard is the
    # actual leakage barrier, not this prompt's instructions.
    blocks = [
        f"{key.upper()}:\n{_dehyphenate((sections.get(key) or '').strip())}"
        for key in spec.sections
    ]
    prompt = spec.instruction + "\n\n" + "\n\n".join(blocks) + "\n"
    return client.complete(prompt, system=spec.system).strip()


def distil_idea(abstract: str, introduction: str, *, client: _Client) -> str:
    """Setup 1 convenience wrapper — distil an idea brief from abstract + introduction."""
    return distil_for_setup(1, {"abstract": abstract, "introduction": introduction}, client=client)
