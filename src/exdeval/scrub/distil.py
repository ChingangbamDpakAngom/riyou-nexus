"""DeepSeek distiller: abstract + introduction → a short idea brief (reduce only, add nothing).

The distiller is a convenience, *not* trusted — whatever specifics it leaves behind are caught by the
deterministic guard afterwards (distil-then-guard, in that order). The model client is injected so
tests can mock it and no network is touched.
"""

from __future__ import annotations

from typing import Protocol

DISTIL_SYSTEM_PROMPT = (
    "You compress a research paper's idea into a brief. You REDUCE only — never add, infer, or "
    "recall anything not present in the given text. State the problem and the proposed approach in "
    "3-5 sentences. Do NOT mention any dataset, baseline, metric, evaluation method, result, or "
    "number. Do NOT reference the experimental section. Output only the brief, no preamble."
)


class _Client(Protocol):
    def complete(self, prompt: str, *, system: str | None = ...) -> str: ...


def _build_prompt(abstract: str, introduction: str) -> str:
    return (
        "Distil the idea of this paper into a 3-5 sentence brief (problem + proposed approach), "
        "with every evaluation specific removed.\n\n"
        f"ABSTRACT:\n{abstract.strip()}\n\n"
        f"INTRODUCTION:\n{introduction.strip()}\n"
    )


def distil_idea(abstract: str, introduction: str, *, client: _Client) -> str:
    """Produce a draft idea brief from a paper's abstract + introduction via the injected client."""
    prompt = _build_prompt(abstract, introduction)
    return client.complete(prompt, system=DISTIL_SYSTEM_PROMPT).strip()
