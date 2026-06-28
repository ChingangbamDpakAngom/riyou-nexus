"""Shared test fixtures. No network is ever touched — model clients are mocked."""

from __future__ import annotations

from pathlib import Path

import pytest

from exdeval.config import Config, DeepSeek, Generation, Models, Paths, Prompts
from exdeval.paths import clear_manifest_cache
from exdeval.scrub.gazetteer import Gazetteer

FIXTURES = Path(__file__).parent / "fixtures"

# Stems for the three fixture papers (serial_ prefix joins to the corpus paper_id).
FIXTURE_STEMS = {
    "2022.aacl-main.44": "38_SAPGraph_Structure-aware_Extractive_Summarization",
    "2022.acl-long.207": "01_BRIO_Bringing_Order_to_Abstractive_Summarization",
    "2022.naacl-main.20": "24_A_Robustly_Optimized_BMRC",
}
SAPGRAPH_STEM = FIXTURE_STEMS["2022.aacl-main.44"]


@pytest.fixture
def gazetteer() -> Gazetteer:
    """A small, self-contained gazetteer covering the planted leakage in the guard fixture."""
    return Gazetteer(
        datasets={"CNN/DailyMail", "XSum", "SQuAD"},
        metrics={"ROUGE", "ROUGE-1", "ROUGE-2", "ROUGE-L", "BLEU", "F1"},
        baselines={"BERT", "BART", "Pointer-Generator"},
        aliases={"cnndm": "CNN/DailyMail", "rougel": "ROUGE-L"},
    )


@pytest.fixture
def tmp_config(tmp_path: Path) -> Config:
    """A Config rooted at a temp dir, with the corpus fixture + a matching manifest written in."""
    clear_manifest_cache()
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    corpus = tmp_path / "corpus_papers_list.md"
    corpus.write_text((FIXTURES / "sample_papers.md").read_text(encoding="utf-8"), encoding="utf-8")

    # Manifest joining the fixture papers to their canonical stems.
    manifest = data / "manifest.csv"
    rows = [
        "paper_id,anthology_id,stem,title,url",
        f"38,2022.aacl-main.44,{FIXTURE_STEMS['2022.aacl-main.44']},SAPGraph: Structure-aware Extractive Summarization,https://aclanthology.org/2022.aacl-main.44/",
        f"1,2022.acl-long.207,{FIXTURE_STEMS['2022.acl-long.207']},BRIO: Bringing Order to Abstractive Summarization,https://aclanthology.org/2022.acl-long.207/",
        f"24,2022.naacl-main.20,{FIXTURE_STEMS['2022.naacl-main.20']},A Robustly Optimized BMRC,https://aclanthology.org/2022.naacl-main.20/",
    ]
    manifest.write_text("\n".join(rows) + "\n", encoding="utf-8")

    paths = Paths(
        corpus_list=corpus,
        manifest=manifest,
        papers=data / "papers",
        sections=data / "sections",
        annotations=data / "annotations",
        lexicons=data / "lexicons",
        inputs=data / "inputs",
        generations=data / "generations",
        cache=tmp_path / ".cache",
    )
    config = Config(
        paths=paths,
        models=Models(distiller="deepseek-chat", generator="gemini-2.5-flash"),
        deepseek=DeepSeek(),
        generation=Generation(temperature=0, max_retries=1),
        prompts=Prompts(setup1="setup1.v1"),
        root=tmp_path,
    )
    config.inputs_dir(1).mkdir(parents=True, exist_ok=True)
    return config


class MockClient:
    """A stand-in ModelClient that returns a canned response and counts calls."""

    def __init__(self, response: str, model: str = "mock-model"):
        self.model = model
        self.response = response
        self.calls = 0

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.calls += 1
        return self.response


@pytest.fixture
def make_client():
    """Factory for a MockClient with a canned response (no network)."""

    def _make(response: str, model: str = "mock-model") -> MockClient:
        return MockClient(response, model)

    return _make
