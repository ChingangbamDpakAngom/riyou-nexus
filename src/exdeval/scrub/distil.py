"""DeepSeek distiller: reduce a paper's section(s) to a short, specifics-free brief (reduce only).

Each setup feeds the distiller a different source — Setup 1 the idea (abstract + introduction),
Setup 2 the methodology — and a setup-appropriate system prompt, but the contract is identical:
**reduce only, never add or recall, and never mention any dataset, baseline, metric, evaluation
method, result, or number.** The distiller is a convenience, *not* trusted — whatever specifics it
leaves behind are caught by the deterministic guard afterwards (distil-then-guard). The model client
is injected so tests can mock it and no network is touched.
"""

from __future__ import annotations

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

# Backwards-compatible alias (Setup 1 imported this name).
DISTIL_SYSTEM_PROMPT = IDEA_SYSTEM


class _Client(Protocol):
    def complete(self, prompt: str, *, system: str | None = ...) -> str: ...


@dataclass(frozen=True)
class DistilSpec:
    """Which section(s) feed the distiller for a setup, plus its instruction + system prompt."""

    sections: tuple[str, ...]
    instruction: str
    system: str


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
        instruction=(
            "Distil the methodology of this paper into a 3-5 sentence brief (the proposed "
            "method/approach and how it works), with every evaluation specific removed."
        ),
        system=METHOD_SYSTEM,
    ),
}


def distil_for_setup(setup: int, sections: dict[str, str], *, client: _Client) -> str:
    """Produce a draft brief for ``setup`` from the relevant section(s) via the injected client."""
    if setup not in SETUP_DISTIL:
        raise ValueError(f"no distil spec for setup {setup}")
    spec = SETUP_DISTIL[setup]
    blocks = [f"{key.upper()}:\n{(sections.get(key) or '').strip()}" for key in spec.sections]
    prompt = spec.instruction + "\n\n" + "\n\n".join(blocks) + "\n"
    return client.complete(prompt, system=spec.system).strip()


def distil_idea(abstract: str, introduction: str, *, client: _Client) -> str:
    """Setup 1 convenience wrapper — distil an idea brief from abstract + introduction."""
    return distil_for_setup(1, {"abstract": abstract, "introduction": introduction}, client=client)
