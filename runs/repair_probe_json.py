"""Import one closed-book probe response after a syntax-only JSON repair.

This is intentionally conservative: it repairs exactly one missing object closer where a line
containing only a comma is followed by the next object in the same JSON array. It refuses every
other malformed response. The raw and repaired SHA-256 digests are recorded beside the response.
No names or descriptive content are added, removed or changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from exdeval.config import load_config
from exdeval.contamination.probe import (
    PROBE_PROMPT_VERSION,
    build_probe_input,
    probe_dir,
)
from exdeval.generate.client import DiskCache, content_hash
from exdeval.generate.run import _parse_design, load_papers, load_prompt
from exdeval.paths import row_for_stem
from exdeval.schemas import GenerationRecord


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def repair_missing_object_closer(raw: str) -> str:
    lines = raw.splitlines()
    candidates: list[int] = []
    for index in range(1, len(lines) - 1):
        stripped = lines[index].strip()
        indent = lines[index][: len(lines[index]) - len(lines[index].lstrip())]
        if stripped == "," and lines[index + 1].strip() == "{":
            next_indent = lines[index + 1][: len(lines[index + 1]) - len(lines[index + 1].lstrip())]
            if indent == next_indent:
                candidates.append(index)
    if len(candidates) != 1:
        raise ValueError(f"expected exactly one safe repair candidate, found {len(candidates)}")
    lines[candidates[0]] = lines[candidates[0]].replace(",", "},", 1)
    return "\n".join(lines) + ("\n" if raw.endswith("\n") else "")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="runs/phase2/config.yaml")
    parser.add_argument("--stem", required=True)
    parser.add_argument("--raw", type=Path, required=True)
    args = parser.parse_args()

    config = load_config(args.config)
    raw = args.raw.read_text(encoding="utf-8")
    repaired = repair_missing_object_closer(raw)
    design = _parse_design(repaired)

    papers = load_papers(config)
    row = row_for_stem(args.stem, config=config)
    paper = papers[row.anthology_id]
    generator_model = config.models.generator
    cache_key = content_hash(
        build_probe_input(paper),
        PROBE_PROMPT_VERSION,
        load_prompt(PROBE_PROMPT_VERSION),
        generator_model,
    )

    raw_hash = _sha256(raw)
    repaired_hash = _sha256(repaired)
    record = GenerationRecord(
        **paper.model_dump(),
        experimental_design=design,
        provenance={
            "mode": "contamination probe (closed-book: title+venue+year only)",
            "generator_model": generator_model,
            "prompt_version": PROBE_PROMPT_VERSION,
            "input_hash": cache_key,
            "generated_at": datetime.now(UTC).isoformat(),
            "syntax_repair": "inserted one missing object closer; content unchanged",
            "raw_sha256": raw_hash,
            "repaired_sha256": repaired_hash,
        },
    )

    out_path = probe_dir(config) / f"{args.stem}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    DiskCache(config.paths.cache).set(cache_key, {"response": repaired})

    repaired_path = args.raw.with_suffix(".repaired.json")
    repaired_path.write_text(repaired, encoding="utf-8")
    audit_path = args.raw.with_suffix(".repair_audit.json")
    audit_path.write_text(
        json.dumps(
            {
                "stem": args.stem,
                "repair": "inserted one missing object closer; content unchanged",
                "raw_sha256": raw_hash,
                "repaired_sha256": repaired_hash,
                "generation_record": str(out_path),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"wrote {out_path}")
    print(f"wrote {audit_path}")


if __name__ == "__main__":
    main()
