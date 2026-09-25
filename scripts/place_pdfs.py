"""Place already-downloaded PDFs into ``data/papers/{stem}.pdf`` without re-downloading.

Matches each source PDF to a manifest row by its **leading integer serial** (e.g. ``38_...pdf`` → 38).
If a file has no serial prefix, falls back to a high-threshold fuzzy match on the title. Refuses to
overwrite existing files unless ``--force``, and is **dry-run by default** — pass ``--apply`` to copy.

Usage:
    python scripts/place_pdfs.py --src <folder> [--apply] [--force] [--threshold 0.8] [--recursive]
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from difflib import SequenceMatcher
from pathlib import Path

from exdeval.config import load_config
from exdeval.paths import ManifestRow, load_manifest, pdf_path

LEADING_SERIAL_RE = re.compile(r"^\s*(\d+)")


def _norm(text: str) -> str:
    """Lowercase and collapse non-alphanumerics to single spaces, for fuzzy title comparison."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _fuzzy_match(
    stem: str, rows: list[ManifestRow], threshold: float
) -> tuple[ManifestRow | None, bool]:
    """Best fuzzy title match for a filename stem. Returns (row|None, ambiguous)."""
    target = _norm(stem)
    scored = sorted(
        ((SequenceMatcher(None, target, _norm(r.title)).ratio(), r) for r in rows),
        key=lambda x: x[0],
        reverse=True,
    )
    if not scored or scored[0][0] < threshold:
        return None, False
    # Ambiguous if the runner-up is within 0.05 of the best.
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.05:
        return None, True
    return scored[0][1], False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Place existing PDFs as data/papers/{stem}.pdf.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument(
        "--src", default=None, help="folder of PDFs to copy in (omit with --in-place)"
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="canonicalise PDFs already sitting in data/papers/ by renaming them to {stem}.pdf",
    )
    parser.add_argument(
        "--apply", action="store_true", help="actually copy/rename (default: dry-run)"
    )
    parser.add_argument("--dry-run", action="store_true", help="explicit dry-run (the default)")
    parser.add_argument("--force", action="store_true", help="overwrite existing data/papers PDFs")
    parser.add_argument("--threshold", type=float, default=0.8, help="fuzzy title match cutoff")
    parser.add_argument("--recursive", action="store_true", help="search --src recursively")
    args = parser.parse_args(argv)

    dry_run = not args.apply
    config = load_config(args.config)
    rows = load_manifest(config)
    by_serial = {r.paper_id: r for r in rows}

    # In-place mode renames files already in data/papers/; copy mode pulls from an external --src.
    if args.in_place:
        src = config.paths.papers
        verb = "RENAME"
    else:
        if not args.src:
            sys.exit("ABORT: provide --src <folder>, or use --in-place for data/papers/")
        src = Path(args.src)
        verb = "COPY"
    if not src.is_dir():
        sys.exit(f"ABORT: source folder not found: {src}")
    pdfs = sorted(src.rglob("*.pdf") if args.recursive else src.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"ABORT: no PDFs found in {src}")

    matched: list[tuple[Path, ManifestRow]] = []
    unmatched: list[Path] = []
    ambiguous: list[Path] = []
    claimed: dict[str, Path] = {}  # stem -> source (to detect two sources hitting one stem)

    for pdf in pdfs:
        serial_match = LEADING_SERIAL_RE.match(pdf.stem)
        row: ManifestRow | None = None
        if serial_match and int(serial_match.group(1)) in by_serial:
            row = by_serial[int(serial_match.group(1))]
        else:
            row, is_ambiguous = _fuzzy_match(pdf.stem, rows, args.threshold)
            if is_ambiguous:
                ambiguous.append(pdf)
                continue
        if row is None:
            unmatched.append(pdf)
            continue
        if row.stem in claimed:
            ambiguous.append(pdf)  # collision: another source already maps to this stem
            continue
        claimed[row.stem] = pdf
        matched.append((pdf, row))

    print(
        f"source PDFs: {len(pdfs)}  |  matched: {len(matched)}  unmatched: {len(unmatched)}  ambiguous: {len(ambiguous)}"
    )
    for pdf in unmatched:
        print(f"  UNMATCHED  {pdf.name}")
    for pdf in ambiguous:
        print(f"  AMBIGUOUS  {pdf.name}")

    done = skipped = 0
    for pdf, row in matched:
        dest = pdf_path(config, row.stem)
        if dest.resolve() == pdf.resolve():
            print(f"  OK (already canonical)  {dest.name}")
            skipped += 1
            continue
        if dest.exists() and not args.force:
            print(f"  EXISTS (skip, use --force)  {dest.name}")
            skipped += 1
            continue
        if dry_run:
            print(f"  WOULD {verb}  {pdf.name}  ->  {dest.name}")
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if args.in_place:
                pdf.replace(dest)  # rename within data/papers
            else:
                shutil.copy2(pdf, dest)
            print(f"  {verb}D  {pdf.name}  ->  {dest.name}")
            done += 1

    if dry_run:
        print(f"\nDRY RUN — no files written. {len(matched)} would be placed. Re-run with --apply.")
    else:
        print(f"\nDONE — {verb.lower()}d {done}, skipped {skipped}.")

    # Non-zero exit when anything couldn't be placed cleanly, so a CI/pipeline step notices.
    return 1 if (unmatched or ambiguous) else 0


if __name__ == "__main__":
    raise SystemExit(main())
