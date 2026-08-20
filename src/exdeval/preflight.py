"""Answer "will this run actually work?" before it spends anything.

Every failure this module reports is one that would otherwise surface halfway through a stage —
after PDFs were fetched, or after the distiller had already billed. The expensive one is the
manifest check: a manifest built from a *different* paper list makes ``download`` refuse on the
first paper, and the message arrives only once you have started.

Used by the live notebooks, which print :func:`report` before offering to run.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .corpus.download import parse_paper_list
from .paths import load_manifest, reports_slug


@dataclass(frozen=True)
class Check:
    ok: bool
    name: str
    detail: str
    fatal: bool = True  # a warning (fatal=False) is worth seeing but does not block the run


def _manifest_check(config: Config) -> Check:
    """Does the manifest describe the corpus list this config points at?"""
    if not Path(config.paths.manifest).is_file():
        return Check(
            False,
            "manifest",
            f"missing: {config.paths.manifest.name} — build it in the setup cell above",
        )
    try:
        papers = parse_paper_list(config.paths.corpus_list)
        rows = {r.paper_id: r for r in load_manifest(config)}
    except Exception as exc:  # noqa: BLE001 - any parse failure is a failed check, not a crash
        return Check(False, "manifest", f"unreadable: {type(exc).__name__}: {exc}")

    missing = [p.paper_id for p in papers if p.paper_id not in rows]
    if missing:
        return Check(
            False,
            "manifest",
            f"{len(missing)} paper(s) from the list are absent (first: id {missing[0]}) "
            "— rebuild it for THIS list",
        )
    mismatched = [
        p.paper_id
        for p in papers
        if p.anthology_id and rows[p.paper_id].anthology_id != p.anthology_id
    ]
    if mismatched:
        return Check(
            False,
            "manifest",
            f"built from a DIFFERENT list — {len(mismatched)} id(s) disagree "
            f"(first: paper {mismatched[0]}). Rebuild it, or every file gets the wrong name.",
        )
    return Check(True, "manifest", f"{len(papers)} papers, consistent with the list")


def _key_checks(config: Config, needs_api_key: bool) -> list[Check]:
    """Presence-only checks for every provider named by the config."""
    names = {
        config.api_key_name_for_model(config.models.distiller),
        config.api_key_name_for_model(config.models.generator),
    }
    results = []
    for name in sorted(names):
        present = bool(os.environ.get(name))
        if present:
            detail = "set"
        elif needs_api_key:
            detail = "needed by this stage range — copy .env.example to .env and fill it in"
        else:
            detail = "not needed for this stage range"
        results.append(Check(present or not needs_api_key, name, detail))
    return results


def checks(config: Config, *, needs_api_key: bool) -> list[Check]:
    """Everything worth knowing before a run, in the order it would bite."""

    def count(path: Path, pattern: str) -> int:
        return len(list(path.glob(pattern))) if path.is_dir() else 0

    have_list = config.paths.corpus_list.is_file()
    slug = reports_slug(config)
    n_gold = count(config.paths.annotations, "*.json")
    tesseract = shutil.which("tesseract")

    return [
        Check(
            have_list,
            "corpus list",
            (
                config.paths.corpus_list.name
                if have_list
                else f"not found: {config.paths.corpus_list}"
            ),
        ),
        _manifest_check(config),
        *_key_checks(config, needs_api_key),
        Check(
            tesseract is not None,
            "tesseract (OCR)",
            (
                "found"
                if tesseract
                else "not on PATH — only matters for scanned PDFs, which extract empty"
            ),
            fatal=False,
        ),
        Check(
            True,
            "reports go to",
            f"results/{'reports' if slug is None else slug + '/reports'}/"
            f"   (config: {Path(config.source).name})",
            fatal=False,
        ),
        Check(
            n_gold > 0,
            "gold annotations",
            (
                f"{n_gold} found — eval scores these papers only"
                if n_gold
                else "none yet: every stage but `eval` still runs "
                "(write gold per docs/annotation_guide.md)"
            ),
            fatal=False,
        ),
    ]


def report(config: Config, *, needs_api_key: bool) -> bool:
    """Print the checks as a table; return True when nothing fatal is broken."""
    results = checks(config, needs_api_key=needs_api_key)
    print("preflight\n" + "-" * 76)
    for c in results:
        mark = "ok  " if c.ok else ("WARN" if not c.fatal else "FAIL")
        print(f"  [{mark}] {c.name:16s} {c.detail}")
    blocking = [c for c in results if not c.ok and c.fatal]
    print("-" * 76)
    if blocking:
        print(f"{len(blocking)} blocking problem(s) — fix these before running.")
        return False
    print("ready.")
    return True
