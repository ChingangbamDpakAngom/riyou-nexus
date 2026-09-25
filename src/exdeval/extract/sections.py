"""Extract a paper PDF into four model-facing sections + the sealed experimental section.

ACL/AACL/NAACL papers are two-column. pdfplumber's default ``extract_text`` reads both columns
interleaved (gluing a left-column heading onto right-column body), which destroys section structure,
so we **split every page at the gutter** and read left column then right column. ``x_tolerance=1``
recovers the inter-word spaces the embedded fonts otherwise drop. A ``pytesseract`` OCR fallback
covers pages that yield (almost) no text (scanned PDFs).

Segmentation walks headings top to bottom: numbered headings (``3 Experiments``, ``3.1 Model``) and a
small whitelist of named headings (``Abstract``, ``Related Work`` …). Any numbered heading ends the
current section even if we cannot classify it, so prose never bleeds across a heading; References /
Acknowledgments / Limitations stop accumulation entirely. Running headers/footers, page numbers,
captions and results-table rows are dropped as noise.

IMPORTANT: the experimental section is located only to bound the sections above. It is **never**
persisted by ``exdeval extract`` (only ``Sections.model_facing()`` is written) and **never** read,
summarised, or passed to any model. The answer lives sealed in ``data/annotations/``.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

logger = logging.getLogger(__name__)

# Minimum characters a page must yield (after column split) before we fall back to OCR.
_MIN_CHARS_PER_PAGE = 100

# Recovering inter-word spaces: smaller tolerance splits at narrower gaps (these fonts drop spaces).
_X_TOLERANCE = 1

# Section sentinels. _STOP = references/acknowledgments tail (discard rest). _OTHER = a numbered
# heading we cannot classify (e.g. a method section named after the task) — it still *ends* the
# current section so prose never bleeds across a heading, but its body is dropped.
_STOP = "__stop__"
_OTHER = "__other__"

# Lines to drop as noise before/while segmenting: running headers/footers, page numbers, table rows,
# figure/table captions, and unmapped-glyph (equation/table) artifacts.
_NOISE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"proceedings of the", re.I),
    re.compile(r"association for computational linguistics", re.I),
    re.compile(r"^\s*volume\s+\d", re.I),
    re.compile(r"^\s*\d{1,4}\s*$"),  # a standalone page number
    re.compile(r"^\s*\d+\s*[-–]\s*\d+\s*$"),  # a page range, e.g. "2890 - 2903"
    re.compile(r"\(cid:\d+\)"),  # glyphs pdfplumber could not map (equations / tables)
    re.compile(r"^\s*(table|figure)\s+\d", re.I),  # a caption line
    re.compile(
        r"^\s*(january|february|march|april|may|june|july|august|september|october|"
        r"november|december)\s+\d",
        re.I,
    ),
]
# A line with several numbers is almost certainly a results-table row, not prose.
_NUMBER_TOKEN = re.compile(r"\d+(?:\.\d+)?")


def _is_noise(line: str) -> bool:
    """True for running headers/footers, page numbers, captions, and results-table rows."""
    if any(p.search(line) for p in _NOISE_PATTERNS):
        return True
    return len(_NUMBER_TOKEN.findall(line)) >= 3  # table-row-like density of numbers


# Keyword → canonical section, tested in order against a heading's title text.
_SECTION_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\babstract\b", re.I), "abstract"),
    (re.compile(r"\bintroduction\b", re.I), "introduction"),
    (re.compile(r"related\s+work|background|prior\s+work", re.I), "related_work"),
    (re.compile(r"experiment|evaluation|results?|empirical|ablation", re.I), "experimental"),
    (
        re.compile(r"method|approach|model|proposed|architecture|framework|our\s+\w+", re.I),
        "methodology",
    ),
    (re.compile(r"references|acknowledge?ments?|limitations?|conclusions?|appendix", re.I), _STOP),
]

# A numbered heading: "1 Introduction", "3.2 Model Architecture" (title must start with a capital).
_NUM_HEAD = re.compile(r"^\s*(\d+(?:\.\d+)*)\s+([A-Z][A-Za-z].{0,48})$")
# A bare named heading on its own line (unnumbered, as ACL renders Abstract / References).
_NAMED_HEAD = re.compile(
    r"^\s*(abstract|introduction|related\s+work|background|prior\s+work|methodology|"
    r"experiments?|evaluation|results?|conclusions?|references|acknowledge?ments?|"
    r"limitations?)\s*$",
    re.I,
)


@dataclass
class Sections:
    abstract: str = ""
    introduction: str = ""
    methodology: str = ""
    related_work: str = ""
    # Found only to bound the sections above; NEVER a model input and NEVER persisted to disk.
    # The answer lives sealed in data/annotations/; no second copy belongs in the inputs tree.
    experimental: str = ""

    def model_facing(self) -> dict[str, str]:
        """The sections a model may ever see — and the only ones persisted by ``exdeval extract``."""
        return {
            "abstract": self.abstract,
            "introduction": self.introduction,
            "methodology": self.methodology,
            "related_work": self.related_work,
        }


def _ocr_page(page: pdfplumber.page.Page) -> str:
    """OCR a single rendered page. Returns "" if pytesseract / Tesseract is unavailable."""
    try:
        import pytesseract  # imported lazily so the dep is optional at runtime
    except ImportError:
        logger.warning("pytesseract not installed; cannot OCR scanned page")
        return ""
    try:
        image = page.to_image(resolution=300).original
        return pytesseract.image_to_string(image)
    except Exception as exc:  # noqa: BLE001 - OCR is best-effort
        logger.warning("OCR failed on a page: %s", exc)
        return ""


def _columns_text(page: pdfplumber.page.Page) -> str:
    """Read a two-column page in correct order: left column, then right column."""
    width = page.width
    halves = []
    # Assume the gutter sits at the page midpoint (true for ACL's two-column template); crop the
    # full-height left half, then the right half, and read each independently so columns never mix.
    for x0, x1 in ((0, width / 2.0), (width / 2.0, width)):
        crop = page.crop((x0, 0, x1, page.height))
        halves.append(crop.extract_text(x_tolerance=_X_TOLERANCE) or "")
    return "\n".join(halves)


def _page_text(page: pdfplumber.page.Page) -> str:
    """Column-split text for one page, falling back to OCR when the text layer is empty/sparse."""
    text = _columns_text(page)
    if len(text.strip()) < _MIN_CHARS_PER_PAGE:
        ocr = _ocr_page(page)
        if len(ocr.strip()) > len(text.strip()):
            logger.info("used OCR fallback for a sparse page")
            return ocr
    return text


def _is_subsection(line: str) -> bool:
    """True for a numbered *sub*section heading like ``2.1 …`` / ``3.4.2 …`` (a dotted number)."""
    match = _NUM_HEAD.match(line)
    return bool(match and "." in match.group(1))


def _classify_heading(line: str) -> str | None:
    """Return the canonical section (or ``_STOP`` / ``_OTHER``) a heading names, else None for body.

    A *numbered* heading we cannot map to a section returns ``_OTHER`` so it still terminates the
    current section (preventing cross-section bleed); a non-heading line returns None.
    """
    num = _NUM_HEAD.match(line)
    if num:
        title = num.group(2)
    elif _NAMED_HEAD.match(line):
        title = line.strip()
    else:
        return None
    for pattern, section in _SECTION_RULES:
        if pattern.search(title):
            return section
    return _OTHER if num else None


def segment_text(full_text: str) -> Sections:
    """Split a paper's full text into sections by walking headings top to bottom.

    Text before the first recognised heading (title / authors) is dropped; text under a ``_STOP``
    heading (references etc.) is also dropped. A ``_OTHER`` heading (numbered but unkeyworded) that
    sits *between* the introduction and the experimental/References boundary is treated as
    methodology — many method sections are named after the model/task and match no keyword — while
    ``_OTHER`` headings before the intro or after the experiments are still discarded.
    """
    buffer: dict[str, list[str]] = {
        "abstract": [],
        "introduction": [],
        "methodology": [],
        "related_work": [],
        "experimental": [],
    }
    current: str | None = None
    seen_intro = False
    seen_experimental = False

    for raw_line in full_text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        heading = _classify_heading(line)
        if heading is not None:
            if _is_subsection(line):
                # A subsection (X.Y) belongs to its parent top-level section — never re-route
                # (e.g. "2.1" under "2 Related Work" must stay related_work, not jump to methodology).
                continue
            if heading == _STOP:
                current = None
            elif heading == _OTHER:
                # An unclassified *top-level* section in the body is most likely the method.
                current = "methodology" if (seen_intro and not seen_experimental) else None
            else:
                current = heading
                if heading in ("introduction", "related_work"):
                    seen_intro = True
                elif heading == "experimental":
                    seen_experimental = True
            continue
        if current is not None and not _is_noise(line):
            buffer[current].append(line)

    return Sections(**{key: "\n".join(lines).strip() for key, lines in buffer.items()})


def extract_sections(pdf_path: Path) -> Sections:
    """Extract the five sections from a PDF (column-aware pdfplumber, with per-page OCR fallback)."""
    pdf_path = Path(pdf_path)
    pages_text: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            pages_text.append(_page_text(page))
    full_text = "\n".join(pages_text)
    if not full_text.strip():
        logger.error("No text extracted from %s (even after OCR)", pdf_path)
    return segment_text(full_text)
