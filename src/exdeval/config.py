"""Load + validate ``config.yaml`` once. No magic constants live in code — they live here.

API keys are read from the environment (loaded from ``.env`` via python-dotenv); only key *names*
ever appear in the repo (see ``.env.example``).
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

DEFAULT_CONFIG_PATH = Path("config.yaml")


class Paths(BaseModel):
    corpus_list: Path
    manifest: Path
    papers: Path
    sections: Path
    annotations: Path
    lexicons: Path
    inputs: Path
    generations: Path
    cache: Path


class Models(BaseModel):
    distiller: str
    generator: str


class Generation(BaseModel):
    temperature: float = 0.0
    max_retries: int = 1


class Prompts(BaseModel):
    # Versioned prompt ids (e.g. "setup2.v2"), pinned so a run records exactly which prompt text
    # produced it — bumping a prompt means a new id, never an in-place edit, for reproducibility.
    setup1: str
    setup2: str = "setup2.v2"
    setup3: str = "setup3.v1"


class Config(BaseModel):
    """Validated view of ``config.yaml``, with paths resolved against the project root."""

    project: str = "Riyou-Nexus"
    paths: Paths
    models: Models
    generation: Generation = Field(default_factory=Generation)
    prompts: Prompts

    # Absolute project root the relative paths were resolved against (not serialised from YAML).
    root: Path = Field(default=Path("."), exclude=True)
    # The config file this was loaded from. Reports are scoped by it, so a run under a copied
    # config cannot write over the scored record — see ``paths.reports_dir``.
    source: Path = Field(default=DEFAULT_CONFIG_PATH, exclude=True)

    def inputs_dir(self, setup: int) -> Path:
        """Frozen, hand-verified input directory for a setup, e.g. ``data/inputs/setup1``."""
        return self.paths.inputs / f"setup{setup}"

    def generations_dir(self, setup: int) -> Path:
        """Output directory for a setup, e.g. ``data/generations/setup1``."""
        return self.paths.generations / f"setup{setup}"

    def gemini_api_key(self) -> str:
        return _require_env("GEMINI_API_KEY")

    def deepseek_api_key(self) -> str:
        return _require_env("DEEPSEEK_API_KEY")

    def api_key_name_for_model(self, model: str) -> str:
        """Environment variable required by ``model``; fail before any billed request."""
        lowered = model.lower()
        if lowered.startswith("gemini"):
            return "GEMINI_API_KEY"
        if lowered.startswith("deepseek"):
            return "DEEPSEEK_API_KEY"
        raise ValueError(f"unsupported model {model!r}: expected a Gemini or DeepSeek model")

    def api_key_for_model(self, model: str) -> str:
        return _require_env(self.api_key_name_for_model(model))


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Environment variable {name} is not set. Copy .env.example to .env and fill it in."
        )
    return value


def find_project_root(start: str | Path | None = None) -> Path:
    """Walk up from ``start`` (default: CWD) to the first directory containing ``config.yaml``.

    Lets notebooks/scripts locate the repo root regardless of where they run from (e.g. a notebook
    launched in ``notebooks/``), so they never hard-code a relative path to ``config.yaml``.
    """
    root = Path(start or Path.cwd()).resolve()
    while not (root / "config.yaml").is_file() and root != root.parent:
        root = root.parent
    if not (root / "config.yaml").is_file():
        raise FileNotFoundError(
            f"config.yaml not found in {start or Path.cwd()} or any parent directory"
        )
    return root


def load_project_config(start: str | Path | None = None) -> Config:
    """Find the project root from ``start`` and load its ``config.yaml`` (convenience for notebooks)."""
    return load_config(find_project_root(start) / "config.yaml")


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> Config:
    """Read + validate ``config.yaml`` and resolve every path relative to its directory.

    Loads ``.env`` (if present) so API keys are available via ``os.environ`` later.
    """
    load_dotenv()  # no-op if .env is absent

    config_path = Path(path).resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    config = Config.model_validate(raw)

    # Anchor the run to the config file's own directory: root/source drive both path resolution
    # below and the reports scoping in paths.py, so behaviour is independent of the caller's CWD.
    root = config_path.parent
    config.root = root
    config.source = config_path
    # Resolve all declared paths against the project root for location-independent use.
    config.paths = Paths.model_validate(
        {key: (root / value) for key, value in config.paths.model_dump().items()}
    )
    return config
