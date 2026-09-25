"""Filename authority for the whole pipeline.

Every artifact — pdf, sections, frozen input, generation, gold annotation — is named ``{stem}.{ext}``
where the **stem is the gold annotation filename minus ``.json``** (e.g.
``38_SAPGraph_Structure-aware_Extractive_Summarization_for_Scientific``). The stems are deliberately
truncated and are the single source of truth for naming — never re-slugify from titles.

The **join key is the integer serial** = the digits before the first underscore in the stem, which
equals the corpus ``paper_id``. ``anthology_id`` lives only inside JSON records (it still derives the
PDF URL and any venue/holdout partition), never in a filename.

All path construction routes through ``stem_for`` / the ``*_path`` helpers so the convention lives in
exactly one place.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_CONFIG_PATH, Config

SERIAL_RE = re.compile(r"^(\d+)_")


@dataclass(frozen=True)
class ManifestRow:
    paper_id: int
    anthology_id: str
    stem: str
    title: str
    url: str


def serial_of_stem(stem: str) -> int | None:
    """Integer serial = digits before the first underscore of a stem (``38_Foo`` → 38)."""
    match = SERIAL_RE.match(stem)
    return int(match.group(1)) if match else None


def stem_from_title(paper_id: int, title: str, *, max_words: int = 8) -> str:
    """Derive a filesystem-safe stem ``{serial}_{TitleWords}`` from a corpus row.

    This is the **bootstrap** used to name a *fresh* corpus that has no gold yet (a new user brings
    their own paper list). Where gold already exists it stays the naming authority — see
    :func:`build_manifest`; the module invariant "never re-slugify from titles" holds for any corpus
    that already has annotations. ASCII letters/digits are kept, hyphens preserved, everything else
    becomes a single ``_``, and the title is capped to ``max_words`` words to keep filenames short.
    """
    cleaned = re.sub(r"[^A-Za-z0-9\s-]", " ", title)
    words = cleaned.split()
    slug = "_".join(words[:max_words]) if words else "paper"
    return f"{paper_id:02d}_{slug}"


# Cache parsed manifests by resolved path so repeated lookups don't re-read the CSV.
_MANIFEST_CACHE: dict[Path, list[ManifestRow]] = {}


def load_manifest(config: Config) -> list[ManifestRow]:
    """Read ``data/manifest.csv`` into ``ManifestRow``s (cached by path)."""
    path = Path(config.paths.manifest).resolve()
    if path not in _MANIFEST_CACHE:
        if not path.is_file():
            raise FileNotFoundError(
                f"Manifest not found: {path}. Build it with `python scripts/build_manifest.py`."
            )
        rows: list[ManifestRow] = []
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                rows.append(
                    ManifestRow(
                        paper_id=int(row["paper_id"]),
                        anthology_id=row["anthology_id"],
                        stem=row["stem"],
                        title=row["title"],
                        url=row["url"],
                    )
                )
        _MANIFEST_CACHE[path] = rows
    return _MANIFEST_CACHE[path]


def clear_manifest_cache() -> None:
    """Drop the manifest cache (used by tests that rebuild manifests between cases)."""
    _MANIFEST_CACHE.clear()


# Two views over the same manifest: look a row up by its integer serial, or by its filename stem.
def _by_paper_id(config: Config) -> dict[int, ManifestRow]:
    return {r.paper_id: r for r in load_manifest(config)}


def _by_stem(config: Config) -> dict[str, ManifestRow]:
    return {r.stem: r for r in load_manifest(config)}


def stem_for(paper_id: int, *, config: Config) -> str:
    """Canonical stem for a corpus serial / ``paper_id``."""
    rows = _by_paper_id(config)
    if paper_id not in rows:
        raise KeyError(f"paper_id {paper_id} not in manifest {config.paths.manifest}")
    return rows[paper_id].stem


def row_for_stem(stem: str, *, config: Config) -> ManifestRow:
    """Manifest row for a filename stem. KeyError here means an artifact whose stem the manifest
    doesn't know — generate/probe treat that as "skip", never guess the paper it belongs to.
    """
    rows = _by_stem(config)
    if stem not in rows:
        raise KeyError(f"stem {stem!r} not in manifest {config.paths.manifest}")
    return rows[stem]


def row_for_paper_id(paper_id: int, *, config: Config) -> ManifestRow:
    return _by_paper_id(config)[paper_id]


# --------------------------------------------------------------------------- path builders
def pdf_path(config: Config, stem: str) -> Path:
    return config.paths.papers / f"{stem}.pdf"


def sections_path(config: Config, stem: str) -> Path:
    return config.paths.sections / f"{stem}.json"


def annotation_path(config: Config, stem: str) -> Path:
    return config.paths.annotations / f"{stem}.json"


def brief_path(config: Config, stem: str, *, setup: int = 1) -> Path:
    return config.inputs_dir(setup) / f"{stem}.txt"


def draft_path(config: Config, stem: str, *, setup: int = 1) -> Path:
    return config.inputs_dir(setup) / f"{stem}.draft.txt"


def removed_path(config: Config, stem: str, *, setup: int = 1) -> Path:
    return config.inputs_dir(setup) / f"{stem}.removed.json"


def generation_path(config: Config, stem: str, *, setup: int = 1) -> Path:
    return config.generations_dir(setup) / f"{stem}.json"


def reports_slug(config: Config) -> str | None:
    """Report subfolder for this config, or ``None`` for the project's own ``config.yaml``.

    Derived from the config *filename*, not from the ``project:`` field, so a user who copies
    ``config.yaml`` and edits only the paths still gets their own reports folder — forgetting to
    rename the project cannot silently point their run at the scored record.
    """
    name = Path(config.source).name
    if name == DEFAULT_CONFIG_PATH.name:
        return None
    stem = Path(name).stem
    stem = stem[len("config.") :] if stem.startswith("config.") else stem
    slug = re.sub(r"[^A-Za-z0-9-]+", "-", stem).strip("-").lower()
    return slug or "custom"


def reports_dir(config: Config) -> Path:
    """Where every report for this config is written.

    The scored corpus (``config.yaml``) keeps ``results/reports/``; any other config gets
    ``results/<slug>/reports/``. This is the *only* place the reports location is decided, so no
    writer can reach the scored record by accident.
    """
    slug = reports_slug(config)
    base = config.root / "results"
    return (base / "reports") if slug is None else (base / slug / "reports")


def metrics_report_path(config: Config, *, setup: int = 1) -> Path:
    """The per-setup automatic-evaluation report written by ``exdeval eval``."""
    return reports_dir(config) / f"setup{setup}_metrics.json"
