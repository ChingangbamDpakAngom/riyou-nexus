"""``exdeval`` command-line interface.

    exdeval download                 # md -> data/papers/
    exdeval extract                  # PDFs -> data/sections/
    exdeval distil   --setup 1       # sections -> draft briefs (DeepSeek) + guard strip
    exdeval verify   --setup 1       # show strip-diff per paper; freeze on sign-off (--freeze)
    exdeval generate --setup 1       # frozen briefs -> data/generations/setup1/ (Gemini)

Each verb loads + validates ``config.yaml`` once and logs one line per paper per stage.
"""

from __future__ import annotations

import argparse
import json
import logging

from .config import Config, load_config
from .corpus.download import download_all, parse_paper_list
from .extract.sections import Sections, extract_sections
from .generate.run import load_papers, run_setup1
from .paths import (
    brief_path,
    draft_path,
    removed_path,
    row_for_stem,
    sections_path,
)
from .scrub.distil import distil_idea
from .scrub.gazetteer import Gazetteer
from .scrub.guard import strip_leakage

logger = logging.getLogger("exdeval")


# --------------------------------------------------------------------------- commands
def cmd_download(config: Config, _args: argparse.Namespace) -> None:
    papers = parse_paper_list(config.paths.corpus_list)
    download_all(papers, config.paths.papers, config=config)


def cmd_extract(config: Config, _args: argparse.Namespace) -> None:
    pdfs = sorted(config.paths.papers.glob("*.pdf"))
    if not pdfs:
        logger.warning("no PDFs in %s — run `exdeval download` first", config.paths.papers)
    config.paths.sections.mkdir(parents=True, exist_ok=True)
    for pdf in pdfs:
        stem = pdf.stem  # PDFs are named by canonical stem
        sections = extract_sections(pdf)
        # Persist ONLY the model-facing sections. The experimental section is the answer region —
        # it is found during extraction (to bound the other sections) but never written to disk, so
        # no copy of the answer ever sits in the inputs tree. The gold lives sealed in annotations/.
        sections_path(config, stem).write_text(
            json.dumps(sections.model_facing(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("extracted %s", stem)


def cmd_distil(config: Config, args: argparse.Namespace) -> None:
    if args.setup != 1:
        raise SystemExit(f"distil is only implemented for setup 1 (got {args.setup})")
    from .generate.client import build_distiller

    gz = Gazetteer.load(config.paths.lexicons)
    client = build_distiller(config)
    inputs_dir = config.inputs_dir(1)
    inputs_dir.mkdir(parents=True, exist_ok=True)

    for sec_path in sorted(config.paths.sections.glob("*.json")):
        stem = sec_path.stem
        data = json.loads(sec_path.read_text(encoding="utf-8"))
        sections = Sections(**data)
        draft = distil_idea(sections.abstract, sections.introduction, client=client)
        clean, removed = strip_leakage(draft, gz)
        draft_path(config, stem).write_text(clean, encoding="utf-8")
        removed_path(config, stem).write_text(
            json.dumps(removed, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("distilled %s (guard removed %d terms)", stem, len(removed))


def cmd_verify(config: Config, args: argparse.Namespace) -> None:
    if args.setup != 1:
        raise SystemExit(f"verify is only implemented for setup 1 (got {args.setup})")
    inputs_dir = config.inputs_dir(1)
    drafts = sorted(inputs_dir.glob("*.draft.txt"))
    if not drafts:
        logger.warning("no draft briefs in %s — run `exdeval distil --setup 1` first", inputs_dir)

    for draft_file in drafts:
        stem = draft_file.name.removesuffix(".draft.txt")
        removed_file = removed_path(config, stem)
        removed = (
            json.loads(removed_file.read_text(encoding="utf-8")) if removed_file.is_file() else []
        )
        print(f"\n=== {stem} ===")
        print(f"removed ({len(removed)}): {removed}")
        print("--- brief ---")
        print(draft_file.read_text(encoding="utf-8"))
        if args.freeze:
            frozen = brief_path(config, stem)
            frozen.write_text(draft_file.read_text(encoding="utf-8"), encoding="utf-8")
            logger.info("FROZEN %s -> %s", stem, frozen.name)

    if not args.freeze and drafts:
        print("\nReview the briefs above, then re-run with --freeze to commit the frozen inputs.")


def cmd_generate(config: Config, args: argparse.Namespace) -> None:
    if args.setup != 1:
        raise SystemExit(f"generate is only implemented for setup 1 (got {args.setup})")
    papers = load_papers(config)
    frozen = sorted(config.inputs_dir(1).glob("*.txt"))
    frozen = [p for p in frozen if not p.name.endswith(".draft.txt")]
    if not frozen:
        logger.warning("no frozen briefs — run `exdeval verify --setup 1 --freeze` first")
    for brief_file in frozen:
        stem = brief_file.stem
        try:
            row_for_stem(stem, config=config)
        except KeyError:
            logger.error("skip %s: stem not in manifest", stem)
            continue
        run_setup1(stem, config=config, papers=papers)


# --------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exdeval", description="Leakage-guarded design generation."
    )
    parser.add_argument("--config", default="config.yaml", help="path to config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("download", help="fetch PDFs from the corpus list").set_defaults(
        func=cmd_download
    )
    sub.add_parser("extract", help="PDFs -> section JSON").set_defaults(func=cmd_extract)

    p_distil = sub.add_parser("distil", help="sections -> draft briefs (DeepSeek) + guard")
    p_distil.add_argument("--setup", type=int, default=1)
    p_distil.set_defaults(func=cmd_distil)

    p_verify = sub.add_parser("verify", help="show strip-diff; freeze briefs with --freeze")
    p_verify.add_argument("--setup", type=int, default=1)
    p_verify.add_argument("--freeze", action="store_true", help="commit drafts as frozen inputs")
    p_verify.set_defaults(func=cmd_verify)

    p_generate = sub.add_parser("generate", help="frozen briefs -> generations (Gemini)")
    p_generate.add_argument("--setup", type=int, default=1)
    p_generate.set_defaults(func=cmd_generate)

    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config(args.config)
    args.func(config, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
