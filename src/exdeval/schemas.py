"""Pydantic v2 data contracts shared by gold annotations and model predictions.

Gold and prediction share **one** schema so set-matching has a clean comparison. The model produces
only the `experimental_design` block; the pipeline wraps it with paper metadata + provenance.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Item(BaseModel):
    """A single design element (a dataset, baseline, metric, or significance test).

    `name` is the only matched field — suffixes are discriminating, so ``ROUGE-1``, ``ROUGE-2`` and
    ``ROUGE-L`` are three distinct items. `citation` may appear in gold but is left empty in
    predictions and never scored. `details` carries gold's factual notes or the model's rationale;
    never scored (feeds the human rubric + error analysis).
    """

    name: str
    citation: str = ""
    details: str = ""


class ExperimentalDesign(BaseModel):
    """The design categories. Three are scored; `significance_tests` is deliberately empty.

    The fourth category was planned and dropped after measurement: only 17 of the 50 corpus
    papers (34%) report any statistical testing at all, so for two papers in three the gold
    would be an empty set — precision and recall are undefined against it, and a model would
    score well by predicting nothing. The field is kept so the benchmark can be extended to a
    venue where significance testing is standard practice. This is a settled scope decision,
    not a backlog item; see §3 of the dissertation.
    """

    datasets: list[Item] = Field(default_factory=list)
    baselines: list[Item] = Field(default_factory=list)
    metrics: list[Item] = Field(default_factory=list)
    significance_tests: list[Item] = Field(default_factory=list)


class PaperRecord(BaseModel):
    """Paper metadata. `anthology_id` is the canonical key tying PDF ↔ sections ↔ gold ↔ generation,
    the basis of the PDF URL, and the 2022-vs-post-cutoff partition. Every artifact is named by it.

    `pdf_url` is an optional explicit download URL. When set (a paper list carries a "Direct PDF"
    column) it is fetched verbatim, so the loader works for *any* source, not only ACL Anthology; when
    empty the URL is derived from `anthology_id`.
    """

    paper_id: int
    title: str
    authors: list[str] = Field(default_factory=list)
    year: str
    anthology_id: str
    link: str
    pdf_url: str = ""


class GenerationRecord(PaperRecord):
    """What the pipeline writes to ``data/generations/setup{n}/{anthology_id}.json``.

    The model contributes only `experimental_design`; everything else is attached by the pipeline.
    """

    experimental_design: ExperimentalDesign
    provenance: dict
