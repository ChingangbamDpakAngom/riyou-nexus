"""Build ``data/manifest.csv`` — the join table tying corpus rows to artifact filename stems.

Columns: ``paper_id, anthology_id, stem, title, url``.
- ``paper_id``, ``title``, ``url`` come from the paper list (``corpus_papers_list.md`` or a ``.csv``).
- ``anthology_id`` is parsed from the URL (dotted IDs survive).
- ``stem`` is the naming authority for every artifact. It has two sources:

**Gold-authority mode (default when gold exists).** ``stem`` is the gold annotation filename minus
``.json``. The join key is the **integer serial** (corpus ``paper_id`` == digits before the first
underscore in the gold stem). If any serial is unmatched in either direction, this fails loudly and
prints the list — it does not guess a mapping.

**Bootstrap mode (a fresh corpus with no gold yet — a new user's own list).** With no gold to name
from, the stem is derived from the row's title (``{serial}_{TitleWords}``) so PDFs can be downloaded
and sections extracted before any annotation exists. Once you add gold named ``{stem}.json`` for those
same stems, rebuild and the gold becomes the authority again. Pass ``--bootstrap`` to force this even
if a partial gold folder exists; otherwise it is chosen automatically when the gold folder is
absent/empty.

Usage:
    python scripts/build_manifest.py [--config config.yaml] [--gold DIR] [--out CSV] [--bootstrap]
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from exdeval.config import load_config
from exdeval.corpus.download import parse_paper_list
from exdeval.paths import serial_of_stem, stem_from_title


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build data/manifest.csv from a paper list + (optional) gold filenames."
    )
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument(
        "--list",
        default=None,
        help="paper list .md/.csv whose papers define the manifest "
        "(default: paths.corpus_list from config). Pass the same list you intend to download, "
        "or the manifest will name a different corpus than the one you fetch.",
    )
    parser.add_argument(
        "--gold",
        default=None,
        help="folder of gold *.json files whose names define the canonical stems "
        "(default: paths.annotations from config)",
    )
    parser.add_argument(
        "--out", default=None, help="output CSV (default: paths.manifest from config)"
    )
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="derive stems from titles even if a gold folder exists (fresh corpus, no gold yet)",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    if args.list:
        config.paths.corpus_list = Path(args.list).resolve()
    out = Path(args.out) if args.out else config.paths.manifest
    gold_dir = Path(args.gold) if args.gold else config.paths.annotations

    papers = parse_paper_list(config.paths.corpus_list)
    corpus_by_serial: dict[int, object] = {}
    for paper in papers:
        if paper.paper_id in corpus_by_serial:
            sys.exit(f"ABORT: duplicate serial {paper.paper_id} in corpus list")
        corpus_by_serial[paper.paper_id] = paper

    gold_files = sorted(gold_dir.glob("*.json")) if gold_dir.is_dir() else []
    bootstrap = args.bootstrap or not gold_files

    if bootstrap:
        stem_by_serial = {
            serial: stem_from_title(serial, corpus_by_serial[serial].title)
            for serial in corpus_by_serial
        }
        mode = "bootstrap (stems from titles — no gold yet)"
    else:
        stem_by_serial = _stems_from_gold(gold_files)
        if _report_mismatch(set(corpus_by_serial), set(stem_by_serial)):
            return 1
        mode = "gold-authority (stems from gold filenames)"

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["paper_id", "anthology_id", "stem", "title", "url"])
        for serial in sorted(corpus_by_serial):
            paper = corpus_by_serial[serial]
            writer.writerow(
                [
                    paper.paper_id,
                    paper.anthology_id,
                    stem_by_serial[serial],
                    paper.title,
                    paper.link,
                ]
            )

    print(f"OK: wrote {out} with {len(corpus_by_serial)} rows — {mode}.")
    return 0


def _stems_from_gold(gold_files: list[Path]) -> dict[int, str]:
    """Map each gold file's integer serial (digits before the first ``_``) to its stem.

    Aborts on a gold file with no serial prefix or on two golds sharing a serial — the join key
    must be unique, or the manifest would silently name artifacts after the wrong paper.
    """
    stem_by_serial: dict[int, str] = {}
    for gold_file in gold_files:
        stem = gold_file.stem
        serial = serial_of_stem(stem)
        if serial is None:
            sys.exit(f"ABORT: gold file without a serial prefix: {gold_file.name}")
        if serial in stem_by_serial:
            sys.exit(
                f"ABORT: duplicate serial {serial} in gold ({stem_by_serial[serial]} / {stem})"
            )
        stem_by_serial[serial] = stem
    return stem_by_serial


def _report_mismatch(corpus_serials: set[int], gold_serials: set[int]) -> bool:
    """Return True (and print) if the corpus and gold serials do not match exactly."""
    missing_gold = sorted(corpus_serials - gold_serials)
    missing_corpus = sorted(gold_serials - corpus_serials)
    if missing_gold or missing_corpus:
        print(
            "ABORT: serial mismatch between corpus and gold — not writing manifest.\n"
            "  (annotate the missing papers, or run with --bootstrap to name from titles instead)",
            file=sys.stderr,
        )
        if missing_gold:
            print(f"  in corpus but missing gold: {missing_gold}", file=sys.stderr)
        if missing_corpus:
            print(f"  in gold but missing corpus: {missing_corpus}", file=sys.stderr)
        return True
    return False


if __name__ == "__main__":
    raise SystemExit(main())
