"""One-command onboarding: paper list → manifest → downloaded PDFs.

This is the entry point for **bringing your own corpus**. Point it at a paper list (the shipped
``corpus_papers_list.md`` or your own ``.md``/``.csv`` with the same columns) and it will, in order:

1. parse the list (markdown table or CSV, dispatched on extension);
2. build ``data/manifest.csv`` — the join table naming every artifact. With no gold yet it derives
   stems from titles (bootstrap); once you add gold named ``{stem}.json`` it uses those names;
3. download each paper's PDF to ``data/papers/{stem}.pdf`` (idempotent — present files are skipped).

Gold annotations are **yours to add** (see ``docs/annotation_guide.md``); they are never downloaded.
After this, run ``exdeval extract`` and the rest of the pipeline.

Usage:
    python scripts/load_corpus.py [--config config.yaml] [--list PATH]
                                  [--bootstrap] [--no-download] [--timeout 30]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import build_manifest  # sibling script (scripts/ is on sys.path when run directly)

from exdeval.config import load_config
from exdeval.corpus.download import download_all, parse_paper_list
from exdeval.paths import clear_manifest_cache


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Load a paper list: build manifest + download PDFs."
    )
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument(
        "--list", default=None, help="paper list .md/.csv (default: paths.corpus_list from config)"
    )
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="force title-derived stems even if a gold folder exists (fresh corpus)",
    )
    parser.add_argument("--no-download", action="store_true", help="build the manifest only")
    parser.add_argument("--timeout", type=float, default=30.0, help="per-PDF download timeout (s)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    config = load_config(args.config)

    # If the user supplied a list, use it in place of the configured corpus_list.
    if args.list:
        config.paths.corpus_list = Path(args.list).resolve()
    if not config.paths.corpus_list.is_file():
        sys.exit(f"ABORT: paper list not found: {config.paths.corpus_list}")

    # 1-2. Build the manifest (delegates to build_manifest, which picks gold vs bootstrap mode).
    # The list override must travel with it: build_manifest re-reads the config from disk, so
    # without this it would name the *configured* corpus while step 3 below downloads the
    # supplied one — every PDF saved under a different paper's name.
    manifest_argv = ["--config", args.config, "--out", str(config.paths.manifest)]
    if args.list:
        manifest_argv += ["--list", str(config.paths.corpus_list)]
    if args.bootstrap:
        manifest_argv.append("--bootstrap")
    rc = build_manifest.main(manifest_argv)
    if rc != 0:
        return rc
    clear_manifest_cache()  # the manifest we just wrote supersedes any cached read

    if args.no_download:
        print("Manifest built; skipping download (--no-download).")
        return 0

    # 3. Download the PDFs named by the manifest.
    papers = parse_paper_list(config.paths.corpus_list)
    download_all(papers, config.paths.papers, config=config, timeout=args.timeout)
    print(
        f"\nDone. PDFs in {config.paths.papers}. "
        "Next: `exdeval extract`, then add gold to data/annotations/ and run the pipeline."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
