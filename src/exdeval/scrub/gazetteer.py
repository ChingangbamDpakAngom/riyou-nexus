"""Loads the leakage name-lists (``data/lexicons/*``).

These lists are **data, not code** — kept editable outside ``src/`` so the guard (and later the
matcher) load them rather than hardcode them. A gazetteer holds dataset, metric and baseline names
plus an alias map (canonical ↔ variant) so a brief mentioning either spelling is still caught.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Gazetteer:
    datasets: set[str] = field(default_factory=set)
    metrics: set[str] = field(default_factory=set)
    baselines: set[str] = field(default_factory=set)
    aliases: dict[str, str] = field(default_factory=dict)  # variant (lower) → canonical

    @property
    def all_names(self) -> set[str]:
        """Every surface form to strip: the three lists plus all alias variants and canonicals."""
        names = set(self.datasets) | set(self.metrics) | set(self.baselines)
        for variant, canonical in self.aliases.items():
            names.add(variant)
            names.add(canonical)
        return {n for n in names if n.strip()}

    @classmethod
    def load(cls, lexicon_dir: Path) -> Gazetteer:
        """Load ``datasets.txt``, ``metrics.txt``, ``baselines.txt`` and ``aliases.csv``.

        Missing files are tolerated (logged) so the guard still runs from a partial gazetteer.
        """
        lexicon_dir = Path(lexicon_dir)
        gz = cls(
            datasets=_read_list(lexicon_dir / "datasets.txt"),
            metrics=_read_list(lexicon_dir / "metrics.txt"),
            baselines=_read_list(lexicon_dir / "baselines.txt"),
            aliases=_read_aliases(lexicon_dir / "aliases.csv"),
        )
        logger.info(
            "gazetteer: %d datasets, %d metrics, %d baselines, %d aliases",
            len(gz.datasets),
            len(gz.metrics),
            len(gz.baselines),
            len(gz.aliases),
        )
        return gz


def _read_list(path: Path) -> set[str]:
    """Read one name per line; skip blanks and ``#`` comment lines. Missing file → empty set (logged).

    A set, not a list: order never matters downstream (the guard re-sorts by length), and dedup is free.
    """
    if not path.is_file():
        logger.warning("lexicon missing: %s", path)
        return set()
    names: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            names.add(stripped)
    return names


def _read_aliases(path: Path) -> dict[str, str]:
    """Read a ``canonical,variant`` CSV into a ``variant(lower) → canonical`` map. Missing file → {}.

    The variant is lowercased because lookups are always case-insensitive; the canonical keeps its
    original casing so classification/reporting can echo the preferred spelling. A leading ``#`` row
    or a literal ``canonical`` header cell is skipped so a human-friendly header line is harmless.
    """
    if not path.is_file():
        logger.warning("aliases missing: %s", path)
        return {}
    aliases: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        for row in reader:
            if len(row) < 2 or row[0].strip().startswith("#"):
                continue
            canonical, variant = row[0].strip(), row[1].strip()
            if canonical and variant and canonical.lower() != "canonical":
                aliases[variant.lower()] = canonical
    return aliases
