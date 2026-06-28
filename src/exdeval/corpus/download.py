"""Parse ``corpus_papers_list.md`` (the single source of truth) → ``PaperRecord``s → fetch PDFs.

The markdown list is a GitHub-flavoured table. We tolerate dotted anthology IDs (e.g.
``2022.aacl-main.44``) and derive the canonical PDF URL + landing link from the ID when columns are
absent. Downloads are idempotent: an already-present PDF is skipped, never re-fetched.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import httpx

from ..paths import stem_for
from ..schemas import PaperRecord

logger = logging.getLogger(__name__)

# Anthology IDs contain dots, hyphens and word chars: 2022.aacl-main.44, W04-1013, 2022.acl-long.5.
ANTHOLOGY_ID_RE = re.compile(r"[\w.\-]+")
# IDs are usually embedded in an anthology URL: https://aclanthology.org/2022.acl-long.207/ (or .pdf).
ACL_URL_RE = re.compile(r"aclanthology\.org/([\w.\-]+)")

# Header aliases → canonical PaperRecord field. Matching is case-insensitive and ignores spaces/_.
_COLUMN_ALIASES = {
    "paperid": "paper_id",
    "id": "paper_id",
    "no": "paper_id",
    "#": "paper_id",
    "title": "title",
    "paper": "title",
    "authors": "authors",
    "author": "authors",
    "year": "year",
    "anthologyid": "anthology_id",
    "anthology": "anthology_id",
    "anthologypage": "anthology_id",  # cell holds the landing-page URL we extract the id from
    "acl": "anthology_id",
    "link": "link",
    "url": "link",
}


def pdf_url(anthology_id: str) -> str:
    """Canonical ACL Anthology PDF URL for an anthology ID."""
    return f"https://aclanthology.org/{anthology_id}.pdf"


def landing_url(anthology_id: str) -> str:
    """Canonical ACL Anthology landing page for an anthology ID."""
    return f"https://aclanthology.org/{anthology_id}/"


def _norm_header(cell: str) -> str:
    return re.sub(r"[\s_]+", "", cell.strip().lower())


def _split_row(line: str) -> list[str]:
    """Split a markdown table row into trimmed cells, dropping the leading/trailing pipe borders."""
    cells = line.split("|")
    if cells and cells[0].strip() == "":
        cells = cells[1:]
    if cells and cells[-1].strip() == "":
        cells = cells[:-1]
    return [c.strip() for c in cells]


def _is_separator_row(cells: list[str]) -> bool:
    """A markdown header separator row looks like ``---|:--:|---``."""
    return bool(cells) and all(set(c) <= set("-: ") and "-" in c for c in cells)


def _clean_anthology_id(cell: str) -> str:
    """Extract a bare anthology id from a cell that may hold a URL, a markdown link, or a bare id."""
    url_match = ACL_URL_RE.search(cell)
    if url_match:
        aid = url_match.group(1)
        if aid.endswith(".pdf"):
            aid = aid[:-4]
        return aid.rstrip("/")
    # Fallback: a bare token that looks like an id (has a digit and a dot/hyphen, not a URL fragment).
    for token in ANTHOLOGY_ID_RE.findall(cell):
        if re.search(r"\d", token) and re.search(r"[.\-]", token) and "aclanthology" not in token:
            return token
    return ""


def _is_header_row(cells: list[str]) -> bool:
    """A repeated section header (``| # | Title | Authors | ... |``) — skip it, don't parse as data."""
    normalised = {_norm_header(c) for c in cells}
    return "title" in normalised and "authors" in normalised


def _parse_authors(cell: str) -> list[str]:
    if not cell:
        return []
    parts = re.split(r";|,| and ", cell)
    return [p.strip() for p in parts if p.strip()]


def parse_paper_list(md_path: Path) -> list[PaperRecord]:
    """Parse the markdown paper-list table into ``PaperRecord``s.

    Robust to column order and to missing ``paper_id``/``link`` columns (derived from row order /
    anthology ID respectively). Raises if no anthology ID can be found for a row.
    """
    lines = Path(md_path).read_text(encoding="utf-8").splitlines()
    table_rows = [_split_row(ln) for ln in lines if ln.strip().startswith("|")]
    if not table_rows:
        raise ValueError(f"No markdown table rows found in {md_path}")

    header = [_norm_header(c) for c in table_rows[0]]
    field_for_col = {
        idx: _COLUMN_ALIASES[name] for idx, name in enumerate(header) if name in _COLUMN_ALIASES
    }
    if "anthology_id" not in field_for_col.values():
        raise ValueError(
            f"Could not find an anthology-id column in {md_path}. Header was: {table_rows[0]}"
        )

    records: list[PaperRecord] = []
    for cells in table_rows[1:]:
        if _is_separator_row(cells) or _is_header_row(cells) or not any(cells):
            continue

        fields: dict[str, str] = {}
        for idx, value in enumerate(cells):
            field = field_for_col.get(idx)
            if field:
                fields[field] = value

        anthology_id = _clean_anthology_id(fields.get("anthology_id", ""))
        if not anthology_id:
            logger.warning("Skipping row with empty anthology id: %s", cells)
            continue

        paper_id = fields.get("paper_id", "").strip()
        record = PaperRecord(
            paper_id=(
                int(re.sub(r"\D", "", paper_id)) if re.search(r"\d", paper_id) else len(records) + 1
            ),
            title=fields.get("title", "").strip(),
            authors=_parse_authors(fields.get("authors", "")),
            year=fields.get("year", "").strip() or _year_from_id(anthology_id),
            anthology_id=anthology_id,
            link=fields.get("link", "").strip() or landing_url(anthology_id),
        )
        records.append(record)

    if not records:
        raise ValueError(f"Parsed zero papers from {md_path}")
    logger.info("Parsed %d papers from %s", len(records), md_path)
    return records


def _year_from_id(anthology_id: str) -> str:
    """Best-effort year from a modern anthology ID like ``2022.aacl-main.44``."""
    match = re.match(r"(\d{4})\.", anthology_id)
    return match.group(1) if match else ""


def download_all(
    papers: list[PaperRecord], out_dir: Path, *, config, timeout: float = 30.0
) -> None:
    """Fetch every paper's PDF into ``out_dir`` as ``{stem}.pdf``; skip if already present.

    The filename is the canonical stem (resolved via the manifest); the URL is still derived from the
    paper's ``anthology_id``. Logs one line per paper per outcome and never drops a paper silently —
    a failed download is logged as an error and the loop continues.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for paper in papers:
            stem = stem_for(paper.paper_id, config=config)
            dest = out_dir / f"{stem}.pdf"
            if dest.exists():
                logger.info("skip   %s (already downloaded)", stem)
                continue
            url = pdf_url(paper.anthology_id)
            try:
                response = client.get(url)
                response.raise_for_status()
                dest.write_bytes(response.content)
                logger.info("ok     %s (%d bytes)", stem, len(response.content))
            except Exception as exc:  # noqa: BLE001 - log and continue, never drop silently
                logger.error("FAIL   %s: %s", stem, exc)
