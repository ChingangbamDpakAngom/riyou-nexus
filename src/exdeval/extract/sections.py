"""Extract a paper PDF into four model-facing sections + the sealed experimental section.

ACL/AACL/NAACL papers are two-column. pdfplumber's default ``extract_text`` reads both columns
interleaved (gluing a left-column heading onto right-column body), which destroys section structure,
so we **split every page at the gutter** and read left column then right column. ``x_tolerance=1``
recovers the inter-word spaces the embedded fonts otherwise drop. A ``pytesseract`` OCR fallback
covers pages that yield (almost) no text (scanned PDFs).

Segmentation walks headings top to bottom: numbered headings (``3 Experiments``, ``3.1 Model``) and a
small whitelist of named headings (``Abstract``, ``Related Work`` …). Hitting References /
Acknowledgments / Limitations **stops** accumulation so reference lists never leak into a section.

IMPORTANT: ``Sections.experimental`` is extracted only so the gold annotation can be produced from
it elsewhere. It is **never** read, summarised, or passed to any model under any setup.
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

# Section sentinel meaning "stop accumulating" (references / acknowledgments / appendix tail).
_STOP = "__stop__"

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


def _classify_heading(line: str) -> str | None:
    """Return the canonical section (or ``_STOP``) a heading names, else None for body text."""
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
    return None


def segment_text(full_text: str) -> Sections:
    """Split a paper's full text into sections by walking headings top to bottom.

    Text before the first recognised heading (title / authors) is dropped; text under a ``_STOP``
    heading (references etc.) is also dropped.
    """
    buffer: dict[str, list[str]] = {
        "abstract": [],
        "introduction": [],
        "methodology": [],
        "related_work": [],
        "experimental": [],
    }
    current: str | None = None

    for raw_line in full_text.splitlines():
        line = raw_line.rstrip()
        heading = _classify_heading(line)
        if heading is not None:
            current = None if heading == _STOP else heading
            continue
        if current is not None and line.strip():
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
