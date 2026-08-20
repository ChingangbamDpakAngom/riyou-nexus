"""Dry-run by default; execute up to nine DeepSeek pilot calls only with ``--execute``."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from exdeval.config import load_config
from exdeval.generate.client import build_generator
from exdeval.generate.run import load_papers, run_setup

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.yaml"
PILOT_STEMS = (
    "11_FewNLU_Benchmarking_State-of-the-Art_Methods_for_Few-Shot",
    "13_TableFormer_Robust_Transformer_Modeling_for_Table-Text",
    "36_SummVD_An_efficient_approach_for_unsupervised",
)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="perform up to nine paid API calls")
    parser.add_argument(
        "--max-calls",
        type=int,
        default=9,
        choices=range(1, 10),
        metavar="1..9",
        help="cap this run at the first N pilot records (default: 9)",
    )
    args = parser.parse_args()
    config = load_config(CONFIG)

    expected_inputs = []
    for setup in (1, 2, 3):
        for stem in PILOT_STEMS:
            path = config.inputs_dir(setup) / f"{stem}.txt"
            if not path.is_file():
                raise SystemExit(f"missing frozen input: {path}")
            expected_inputs.append((setup, stem, path, _digest(path)))

    print(f"model: {config.models.generator}")
    print(f"outputs: {config.paths.generations}")
    print("frozen pilot inputs:")
    for setup, stem, _, digest in expected_inputs:
        print(f"  S{setup} {stem} sha256:{digest}")

    if not args.execute:
        print("\nDRY RUN ONLY: nine records are ready. Add DEEPSEEK_API_KEY, then rerun --execute.")
        return 0

    selected_inputs = expected_inputs[: args.max_calls]
    print(f"\nEXECUTE: processing {len(selected_inputs)} of nine pilot records.")
    client = build_generator(config)
    papers = load_papers(config)
    for setup, stem, _, _ in selected_inputs:
        record = run_setup(setup, stem, config=config, client=client, papers=papers)
        metadata = record.provenance.get("provider_metadata", {})
        print(
            f"ok S{setup} {stem}: model={record.provenance['generator_model']} "
            f"response_model={metadata.get('response_model', 'unreported')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
