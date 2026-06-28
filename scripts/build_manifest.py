"""Build ``data/manifest.csv`` — the join table tying corpus rows to gold annotation filenames.

Columns: ``paper_id, anthology_id, stem, title, url``.
- ``paper_id``, ``title``, ``url`` come from ``corpus_papers_list.md``.
- ``stem`` is the gold annotation filename minus ``.json`` (the naming authority).
- ``anthology_id`` is parsed from the URL (dotted IDs survive).

The join key is the **integer serial** (corpus ``paper_id`` == digits before the first underscore in
the gold stem). If any serial is unmatched in either direction, this fails loudly and prints the list
— it does not guess a mapping.

Usage:
    python scripts/build_manifest.py [--config config.yaml] [--gold annotated_json] [--out data/manifest.csv]
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from exdeval.config import load_config
from exdeval.corpus.download import parse_paper_list
from exdeval.paths import serial_of_stem


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build data/manifest.csv from corpus + gold filenames."
    )
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument(
        "--gold",
        default=None,
        help="folder of gold *.json files whose names define the canonical stems "
        "(default: paths.annotations from config)",
    )
    parser.add_argument(
        "--out", default=None, help="output CSV (default: paths.manifest from config)"
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    out = Path(args.out) if args.out else config.paths.manifest
    gold_dir = Path(args.gold) if args.gold else config.paths.annotations

    papers = parse_paper_list(config.paths.corpus_list)
    corpus_by_serial: dict[int, object] = {}
    for paper in papers:
        if paper.paper_id in corpus_by_serial:
            sys.exit(f"ABORT: duplicate serial {paper.paper_id} in corpus list")
        corpus_by_serial[paper.paper_id] = paper

    if not gold_dir.is_dir():
        sys.exit(f"ABORT: gold folder not found: {gold_dir}")
    stem_by_serial: dict[int, str] = {}
    for gold_file in sorted(gold_dir.glob("*.json")):
        stem = gold_file.stem
        serial = serial_of_stem(stem)
        if serial is None:
            sys.exit(f"ABORT: gold file without a serial prefix: {gold_file.name}")
        if serial in stem_by_serial:
            sys.exit(
                f"ABORT: duplicate serial {serial} in gold ({stem_by_serial[serial]} / {stem})"
            )
        stem_by_serial[serial] = stem

    corpus_serials, gold_serials = set(corpus_by_serial), set(stem_by_serial)
    missing_gold = sorted(corpus_serials - gold_serials)
    missing_corpus = sorted(gold_serials - corpus_serials)
    if missing_gold or missing_corpus:
        print(
            "ABORT: serial mismatch between corpus and gold — not writing manifest.",
            file=sys.stderr,
        )
        if missing_gold:
            print(f"  in corpus but missing gold: {missing_gold}", file=sys.stderr)
        if missing_corpus:
            print(f"  in gold but missing corpus: {missing_corpus}", file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["paper_id", "anthology_id", "stem", "title", "url"])
        for serial in sorted(corpus_serials):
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

    print(f"OK: wrote {out} with {len(corpus_serials)} rows (all serials matched corpus <-> gold).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
