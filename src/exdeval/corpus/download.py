"""Parse a paper list (``corpus_papers_list.md`` or a ``.csv``) → ``PaperRecord``s → fetch PDFs.

A **new user brings their own list** — this is the onboarding entry point. Two formats are accepted,
dispatched on file extension: a GitHub-flavoured markdown table (the shipped example) or a CSV with the
same column names. We tolerate dotted anthology IDs (e.g. ``2022.aacl-main.44``) and derive the
canonical PDF URL + landing link from the ID when columns are absent. A **"Direct PDF" column** (an
explicit URL) makes the loader work for *any* source, not just ACL Anthology. Downloads are idempotent:
an already-present PDF is skipped, never re-fetched.
"""

from __future__ import annotations

import csv
import logging
import re
from pathlib import Path

import httpx

from ..paths import row_for_paper_id
from ..schemas import PaperRecord

logger = logging.getLogger(__name__)

# Anthology IDs contain dots, hyphens and word chars: 2022.aacl-main.44, W04-1013, 2022.acl-long.5.
ANTHOLOGY_ID_RE = re.compile(r"[\w.\-]+")
# IDs are usually embedded in an anthology URL: https://aclanthology.org/2022.acl-long.207/ (or .pdf).
ACL_URL_RE = re.compile(r"aclanthology\.org/([\w.\-]+)")
# A URL sitting in a markdown link ``[label](url)`` or bare in a cell.
_MD_LINK_RE = re.compile(r"\]\((https?://[^)\s]+)\)")
_BARE_URL_RE = re.compile(r"https?://[^\s)|]+")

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
    "directpdf": "pdf_url",  # cell holds an explicit PDF URL (markdown link or bare)
    "directpdfurl": "pdf_url",
    "pdf": "pdf_url",
    "pdfurl": "pdf_url",
    "pdflink": "pdf_url",
}


def pdf_url(anthology_id: str) -> str:
    """Canonical ACL Anthology PDF URL for an anthology ID."""
    return f"https://aclanthology.org/{anthology_id}.pdf"


def landing_url(anthology_id: str) -> str:
    """Canonical ACL Anthology landing page for an anthology ID."""
    return f"https://aclanthology.org/{anthology_id}/"


def _norm_header(cell: str) -> str:
    """Normalise a header cell for alias lookup: lowercase, strip, drop spaces/underscores."""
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


def _clean_pdf_url(cell: str) -> str:
    """Extract an explicit PDF URL from a cell that may hold a markdown link or a bare URL."""
    link = _MD_LINK_RE.search(cell)
    if link:
        return link.group(1).strip()
    bare = _BARE_URL_RE.search(cell)
    return bare.group(0).strip() if bare else ""


def _is_header_row(cells: list[str]) -> bool:
    """A repeated section header (``| # | Title | Authors | ... |``) — skip it, don't parse as data."""
    normalised = {_norm_header(c) for c in cells}
    return "title" in normalised and "authors" in normalised


def _parse_authors(cell: str) -> list[str]:
    """Split an authors cell on ``;``, ``,`` or `` and `` into a clean list of names."""
    if not cell:
        return []
    parts = re.split(r";|,| and ", cell)
    return [p.strip() for p in parts if p.strip()]


def _record_from_fields(fields: dict[str, str], fallback_id: int) -> PaperRecord | None:
    """Build one ``PaperRecord`` from already-mapped ``field → cell`` values.

    A row is usable if it has an anthology id *or* an explicit PDF URL; otherwise it is skipped (there
    is nothing to fetch). ``paper_id``/``year``/``link`` fall back to row order / the anthology id.
    """
    anthology_id = _clean_anthology_id(fields.get("anthology_id", ""))
    explicit_pdf = _clean_pdf_url(fields.get("pdf_url", ""))
    if not anthology_id and not explicit_pdf:
        logger.warning("Skipping row with no anthology id and no PDF URL: %s", fields)
        return None

    paper_id = fields.get("paper_id", "").strip()
    link = fields.get("link", "").strip()
    return PaperRecord(
        paper_id=(int(re.sub(r"\D", "", paper_id)) if re.search(r"\d", paper_id) else fallback_id),
        title=fields.get("title", "").strip(),
        authors=_parse_authors(fields.get("authors", "")),
        year=fields.get("year", "").strip() or _year_from_id(anthology_id),
        anthology_id=anthology_id,
        link=link or (landing_url(anthology_id) if anthology_id else explicit_pdf),
        pdf_url=explicit_pdf,
    )


def parse_paper_list(list_path: Path) -> list[PaperRecord]:
    """Parse a paper list (``.md`` table or ``.csv``) into ``PaperRecord``s, dispatched on extension.

    Robust to column order and to missing ``paper_id``/``link`` columns (derived from row order /
    anthology ID respectively). Each row needs either an anthology-id column or a Direct-PDF column.
    """
    list_path = Path(list_path)
    if list_path.suffix.lower() == ".csv":
        records = _parse_csv_list(list_path)
    else:
        records = _parse_markdown_list(list_path)
    if not records:
        raise ValueError(f"Parsed zero papers from {list_path}")
    logger.info("Parsed %d papers from %s", len(records), list_path)
    return records


def _require_fetchable_column(fields_present: set[str], source: Path, header: object) -> None:
    if "anthology_id" not in fields_present and "pdf_url" not in fields_present:
        raise ValueError(
            f"Could not find an anthology-id or Direct-PDF column in {source}. Header was: {header}"
        )


def _table_blocks(lines: list[str]) -> list[list[list[str]]]:
    """Group the file's markdown rows into contiguous tables (blank lines separate them)."""
    blocks: list[list[list[str]]] = []
    current: list[list[str]] = []
    for line in lines:
        if line.strip().startswith("|"):
            current.append(_split_row(line))
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _corpus_blocks(blocks: list[list[list[str]]]) -> list[list[list[str]]]:
    """Keep only the tables that are corpus listings.

    A paper list may carry other tables — a summary count, a log of papers swapped in and
    out. Those have unrelated columns, and parsing their rows against the corpus header
    produced spurious "skipping row" warnings (and, for a table that happens to own an
    anthology-id column, would silently admit wrong records). A block counts as corpus data
    if it opens with a recognisable corpus header; the first block is always accepted so a
    single-table list with unusual column names still parses.
    """
    keep = []
    for index, block in enumerate(blocks):
        if index == 0 or _is_header_row(block[0]):
            keep.append(block)
    return keep


def _parse_markdown_list(md_path: Path) -> list[PaperRecord]:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    blocks = _corpus_blocks(_table_blocks(lines))
    table_rows = [row for block in blocks for row in block]
    if not table_rows:
        raise ValueError(f"No markdown table rows found in {md_path}")

    header = [_norm_header(c) for c in table_rows[0]]
    field_for_col = {
        idx: _COLUMN_ALIASES[name] for idx, name in enumerate(header) if name in _COLUMN_ALIASES
    }
    _require_fetchable_column(set(field_for_col.values()), md_path, table_rows[0])

    records: list[PaperRecord] = []
    for cells in table_rows[1:]:
        if _is_separator_row(cells) or _is_header_row(cells) or not any(cells):
            continue
        fields = {
            field_for_col[idx]: value for idx, value in enumerate(cells) if idx in field_for_col
        }
        record = _record_from_fields(fields, fallback_id=len(records) + 1)
        if record is not None:
            records.append(record)
    return records


def _parse_csv_list(csv_path: Path) -> list[PaperRecord]:
    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise ValueError(f"No rows found in {csv_path}")

    header = [_norm_header(c) for c in rows[0]]
    field_for_col = {
        idx: _COLUMN_ALIASES[name] for idx, name in enumerate(header) if name in _COLUMN_ALIASES
    }
    _require_fetchable_column(set(field_for_col.values()), csv_path, rows[0])

    records: list[PaperRecord] = []
    for cells in rows[1:]:
        fields = {
            field_for_col[idx]: value for idx, value in enumerate(cells) if idx in field_for_col
        }
        record = _record_from_fields(fields, fallback_id=len(records) + 1)
        if record is not None:
            records.append(record)
    return records


def _year_from_id(anthology_id: str) -> str:
    """Best-effort year from a modern anthology ID like ``2022.aacl-main.44``."""
    match = re.match(r"(\d{4})\.", anthology_id)
    return match.group(1) if match else ""


def _verified_stem(paper: PaperRecord, *, config) -> str:
    """The manifest stem for ``paper``, proven to name *this* paper and not a different one.

    Stems are looked up by ``paper_id``, which is a positional serial within one list. Point the
    downloader at a list whose serials collide with a manifest built from a *different* list and
    every PDF is written under another paper's name, with no error and a cheerful ``ok`` per file.
    Cross-checking ``anthology_id`` turns that silent mislabelling into a refusal.
    """
    try:
        row = row_for_paper_id(paper.paper_id, config=config)
    except KeyError:
        raise KeyError(
            f"paper_id {paper.paper_id} not in manifest {config.paths.manifest}"
        ) from None
    if paper.anthology_id and row.anthology_id and paper.anthology_id != row.anthology_id:
        raise ValueError(
            f"manifest mismatch at paper_id {paper.paper_id}: the paper list says "
            f"{paper.anthology_id!r} but {config.paths.manifest} says {row.anthology_id!r}. "
            "The manifest was built from a different paper list; rebuild it for this one with "
            "`python scripts/build_manifest.py --list <your list>` "
            "(or `scripts/load_corpus.py --list <your list>`, which now does both)."
        )
    return row.stem


def download_all(
    papers: list[PaperRecord], out_dir: Path, *, config, timeout: float = 30.0
) -> None:
    """Fetch every paper's PDF into ``out_dir`` as ``{stem}.pdf``; skip if already present.

    The filename is the canonical stem (resolved via the manifest and verified to belong to this
    paper); the URL is the paper's explicit ``pdf_url`` when set, else derived from its
    ``anthology_id``. Logs one line per paper per outcome and never drops a paper silently — a failed
    download is logged as an error and the loop continues. A manifest that describes a *different*
    corpus is not a per-paper failure but a configuration error, so it raises instead: writing real
    bytes under the wrong paper's name is worse than writing nothing.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for paper in papers:
            stem = _verified_stem(paper, config=config)
            dest = out_dir / f"{stem}.pdf"
            if dest.exists():
                logger.info("skip   %s (already downloaded)", stem)
                continue
            url = paper.pdf_url or pdf_url(paper.anthology_id)
            try:
                response = client.get(url)
                response.raise_for_status()
                dest.write_bytes(response.content)
                logger.info("ok     %s (%d bytes)", stem, len(response.content))
            except Exception as exc:  # noqa: BLE001 - log and continue, never drop silently
                logger.error("FAIL   %s: %s", stem, exc)
