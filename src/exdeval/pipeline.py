"""One-command, end-to-end pipeline runner.

Chains the same stage functions the ``exdeval`` CLI exposes as separate verbs —
``download → extract → distil → freeze → generate → eval`` — so a user runs the whole Setup pipeline
at once instead of typing six commands in the right order. There is no new pipeline logic here; each
stage is exactly the CLI's ``cmd_*`` function.

Network/keys: ``download`` fetches PDFs (internet); ``distil`` and ``generate`` call the configured
model provider and need its API key. The ``freeze`` stage is ``verify --freeze`` — it honours the leak-gate and aborts
the whole run if any brief still contains a gold answer name.

    exdeval run                              # full Setup 1 run: download → … → eval
    exdeval run --setup 2
    exdeval run --start generate --allow-generate   # reuse frozen briefs: generate + eval only

The gated stages (freeze, generate) require ``--allow-generate``. For multi-setup runs and the
three-way comparison, use ``run_all_setups.py`` (a thin orchestrator over this module).
"""

from __future__ import annotations

import argparse
import logging
import os

from .config import Config, load_config

logger = logging.getLogger("exdeval.run")

# The pipeline, in order. ``freeze`` is ``verify --freeze`` (the leak-gate that commits the inputs).
STAGES: tuple[str, ...] = ("download", "extract", "distil", "freeze", "generate", "eval")

# Stages that call a model and therefore need the configured provider key.
_KEYED_STAGES = frozenset({"distil", "generate"})
# Stages that mutate frozen inputs or spend real API calls — manually gated, off by default.
GATED_STAGES = frozenset({"freeze", "generate"})


def required_api_key_names(config: Config, stages: list[str]) -> set[str]:
    """Provider keys required by this exact stage slice."""
    names: set[str] = set()
    if "distil" in stages:
        names.add(config.api_key_name_for_model(config.models.distiller))
    if "generate" in stages:
        names.add(config.api_key_name_for_model(config.models.generator))
    return names


def stage_slice(start: str, stop: str) -> list[str]:
    """The inclusive list of stages from ``start`` to ``stop``, validated and kept in pipeline order."""
    for name in (start, stop):
        if name not in STAGES:
            raise ValueError(f"unknown stage {name!r}; choose from {', '.join(STAGES)}")
    i, j = STAGES.index(start), STAGES.index(stop)
    if i > j:
        raise ValueError(f"--start {start!r} comes after --stop {stop!r} in the pipeline")
    return list(STAGES[i : j + 1])


def _run_stage(stage: str, config: Config, setup: int) -> None:
    """Dispatch one stage to its CLI command (imported lazily to avoid a cli ↔ pipeline cycle)."""
    from . import cli

    if stage == "download":
        cli.cmd_download(config, argparse.Namespace())
    elif stage == "extract":
        cli.cmd_extract(config, argparse.Namespace())
    elif stage == "distil":
        cli.cmd_distil(config, argparse.Namespace(setup=setup))
    elif stage == "freeze":
        # allow_generate=True: run_pipeline's own gate has already been passed by this point.
        cli.cmd_verify(
            config,
            argparse.Namespace(setup=setup, freeze=True, show_briefs=False, allow_generate=True),
        )
    elif stage == "generate":
        cli.cmd_generate(config, argparse.Namespace(setup=setup, allow_generate=True))
    elif stage == "eval":
        cli.cmd_eval(config, argparse.Namespace(setup=setup))
    else:  # pragma: no cover - stage_slice already rejects unknown names
        raise ValueError(f"unknown stage {stage!r}")


def run_pipeline(
    config: Config,
    *,
    setup: int = 1,
    start: str = "download",
    stop: str = "eval",
    allow_generate: bool = False,
) -> list[str]:
    """Run the stages ``start``..``stop`` (inclusive) for one setup, in order; return the stages run.

    Refuses the gated stages (``freeze``, ``generate``) unless ``allow_generate`` is set: freeze
    mutates frozen inputs, generation spends real API calls, and Setups 2/3 require an explicit opt-in.
    Also fails fast if a selected model stage is missing its provider API key.
    """
    stages = stage_slice(start, stop)

    gated = sorted(GATED_STAGES.intersection(stages))
    if gated and not allow_generate:
        raise SystemExit(
            f"REFUSING to run gated stage(s): {', '.join(gated)}.\n"
            "Freeze mutates frozen inputs and generation calls the LLM (real cost); Setups 2/3 "
            "are gated on "
            "an explicit opt-in. Pass --allow-generate to proceed once you intend to, or run an "
            "offline slice (e.g. `--start eval` to just re-score, or `exdeval verify --setup N`)."
        )

    keyed_stages = sorted(_KEYED_STAGES.intersection(stages))
    missing_keys = sorted(
        name for name in required_api_key_names(config, stages) if not os.environ.get(name)
    )
    if missing_keys:
        raise SystemExit(
            f"{', '.join(missing_keys)} is not set, but this run includes model stage(s): "
            f"{', '.join(keyed_stages)}.\n"
            "Copy .env.example to .env and fill it in, or run an offline slice "
            "(e.g. `--start eval` to re-score existing generations)."
        )

    logger.info("pipeline: %s   (setup %d)", " -> ".join(stages), setup)
    for stage in stages:
        logger.info("===== %s =====", stage)
        _run_stage(stage, config, setup)
    logger.info("pipeline complete: %s", " -> ".join(stages))
    return stages


def build_parser() -> argparse.ArgumentParser:
    """Argument parser for the standalone ``exdeval-run`` entry point (mirrors ``exdeval run``)."""
    parser = argparse.ArgumentParser(
        prog="exdeval-run",
        description="Run the whole leakage-guarded pipeline end to end (download -> ... -> eval).",
    )
    parser.add_argument("--config", default="config.yaml", help="path to config.yaml")
    parser.add_argument("--setup", type=int, default=1, help="which setup to run (default: 1)")
    parser.add_argument(
        "--start", choices=STAGES, default="download", help="first stage to run (default: download)"
    )
    parser.add_argument(
        "--stop", choices=STAGES, default="eval", help="last stage to run (default: eval)"
    )
    parser.add_argument(
        "--allow-generate",
        action="store_true",
        help="REQUIRED to run gated stages (freeze, generate) — freeze mutates frozen inputs and "
        "generation spends real API calls. Without it, a range including either is refused.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: load config, then run the requested stage slice for one setup."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    config = load_config(args.config)
    run_pipeline(
        config,
        setup=args.setup,
        start=args.start,
        stop=args.stop,
        allow_generate=args.allow_generate,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
