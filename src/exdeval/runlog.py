"""Append-only personal record of what was actually run, and what it produced.

Every live notebook run writes one entry to ``runs/<slug>/run_log.md``. The log is **gitignored**:
it is the operator's own record — useful when a reviewer asks "when did you run Setup 2, over how
many papers, and did it fail?" — not part of the published repository.

The log is deliberately dumb: it records *observed* facts (stage range, corpus counts before and
after, wall time, outcome) and never re-derives a claim from anything but the filesystem. A failed
run is logged as a failure, with the error, so the record cannot quietly become a record of only
the successes.

    from exdeval.runlog import logged_run
    with logged_run(config, setup=1, start="download", stop="eval") as entry:
        run_pipeline(config, setup=1, start="download", stop="eval")
"""

from __future__ import annotations

import getpass
import platform
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .config import Config
from .paths import reports_slug


def run_log_path(config: Config) -> Path:
    """``runs/<slug>/run_log.md`` for this config (``default`` for the project's config.yaml)."""
    return config.root / "runs" / (reports_slug(config) or "default") / "run_log.md"


def corpus_counts(config: Config, *, setup: int) -> dict[str, int]:
    """Count what exists on disk right now for this config + setup."""

    def n(path: Path, pattern: str) -> int:
        return len(list(path.glob(pattern))) if path.is_dir() else 0

    # `distil` writes {stem}.draft.txt and `freeze` writes {stem}.txt into the same directory, and
    # both match *.txt — so the frozen count has to exclude drafts or a distil-only run looks frozen.
    inputs = config.inputs_dir(setup)
    drafts = n(inputs, "*.draft.txt")
    return {
        "pdfs": n(config.paths.papers, "*.pdf"),
        "sections": n(config.paths.sections, "*.json"),
        "gold": n(config.paths.annotations, "*.json"),
        "draft_briefs": drafts,
        "frozen_briefs": n(inputs, "*.txt") - drafts,
        "generations": n(config.generations_dir(setup), "*.json"),
    }


def _counts_line(before: dict[str, int], after: dict[str, int]) -> str:
    """Render ``after`` with a ``(+n)`` marker wherever it moved from ``before``."""
    parts = []
    for key, now in after.items():
        was = before.get(key, 0)
        parts.append(f"{key} {now}" + (f" (+{now - was})" if now != was else ""))
    return ", ".join(parts)


def record_run(config: Config, *, entry: dict) -> Path:
    """Append one entry to the run log, creating the file (with its header) on first use."""
    path = run_log_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(
            f"# Run log — {config.project}\n\n"
            f"Personal record of live runs against `{Path(config.source).name}`. "
            "Gitignored; not part of the published repo.\n",
            encoding="utf-8",
        )

    lines = [
        "",
        f"## {entry['finished_at']} — setup {entry['setup']} — {entry['status'].upper()}",
        "",
        f"- stages     : `{entry['start']} -> {entry['stop']}`"
        + ("  (gated stages unlocked)" if entry.get("allow_generate") else ""),
        f"- config     : `{Path(config.source).name}`  corpus `{config.paths.corpus_list.name}`",
        f"- models     : distiller `{config.models.distiller}`, "
        f"generator `{config.models.generator}`",
        f"- elapsed    : {entry['seconds']:.1f}s",
        # "before" passes before twice on purpose: plain counts, no (+n) deltas; "after" shows the moves.
        f"- before     : {_counts_line(entry['before'], entry['before'])}",
        f"- after      : {_counts_line(entry['before'], entry['after'])}",
        f"- machine    : {entry['who']} on {entry['machine']}",
    ]
    if entry.get("note"):
        lines.append(f"- note       : {entry['note']}")
    if entry.get("error"):
        lines.append(f"- error      : `{entry['error']}`")
    lines.append("")

    with path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


@contextmanager
def logged_run(
    config: Config,
    *,
    setup: int,
    start: str,
    stop: str,
    allow_generate: bool = False,
    note: str = "",
) -> Iterator[dict]:
    """Time a run, then append it to the log whether it succeeded or raised.

    Yields a mutable dict the caller may add to (e.g. ``entry["note"] = ...``). Any exception is
    re-raised after logging, so a failure is both recorded and visible in the notebook.
    """
    before = corpus_counts(config, setup=setup)
    entry: dict = {
        "setup": setup,
        "start": start,
        "stop": stop,
        "allow_generate": allow_generate,
        "before": before,
        "note": note,
        "who": getpass.getuser(),
        "machine": platform.node(),
    }
    t0 = time.perf_counter()
    try:
        yield entry
    except BaseException as exc:
        entry["status"] = "failed"
        entry["error"] = f"{type(exc).__name__}: {exc}".splitlines()[0][:300]
        raise
    else:
        entry["status"] = "ok"
    finally:
        entry["seconds"] = time.perf_counter() - t0
        entry["after"] = corpus_counts(config, setup=setup)
        entry["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        entry.setdefault("status", "interrupted")
        record_run(config, entry=entry)
