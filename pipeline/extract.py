"""Step 1: read a datasheet PDF -> title, summary and raw spec rows (with page numbers).

Deterministic: pdfplumber reads the ruled table cell by cell, so values that
wrap onto two lines come back as one cell. No LLM is involved.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

HEADER = ("spec type", "attribute", "value")


@dataclass
class RawRow:
    spec_type: str
    attribute: str
    value: str
    page: int


@dataclass
class RawDatasheet:
    source_file: str
    title: str
    summary: str
    page_count: int
    rows: list[RawRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _clean(cell: str | None) -> str:
    """Collapse wrapped lines and repeated whitespace inside a table cell."""
    if cell is None:
        return ""
    return re.sub(r"\s+", " ", cell.replace("\n", " ")).strip()


def _title_and_summary(page, table_top: float) -> tuple[str, str]:
    """Title = the largest-font words above the table; summary = body text
    between the title and the 'Specifications' heading."""
    region = page.crop((0, 0, page.width, table_top))
    words = region.extract_words(extra_attrs=["size"], keep_blank_chars=False)
    if not words:
        return "", ""
    title_size = max(w["size"] for w in words)
    title = " ".join(w["text"] for w in words if abs(w["size"] - title_size) < 0.5)

    body_size = None
    # Body text is the most common font size among the remaining words, excluding the
    # page-number footer and the 'Specifications' heading.
    rest = [w for w in words if abs(w["size"] - title_size) >= 0.5]
    sizes = [round(w["size"], 1) for w in rest if w["text"] != "Specifications"]
    if sizes:
        body_size = max(set(sizes), key=sizes.count)
    summary_words = [
        w["text"] for w in rest
        if body_size is not None and abs(w["size"] - body_size) < 0.5
    ]
    return title, " ".join(summary_words)


def extract_datasheet(pdf_path: Path) -> RawDatasheet:
    with pdfplumber.open(pdf_path) as pdf:
        ds = RawDatasheet(source_file=pdf_path.name, title="", summary="",
                          page_count=len(pdf.pages))
        for page_no, page in enumerate(pdf.pages, start=1):
            tables = page.find_tables()
            if not tables:
                continue
            if page_no == 1:
                ds.title, ds.summary = _title_and_summary(page, tables[0].bbox[1])
            for table in tables:
                for cells in table.extract():
                    cells = [_clean(c) for c in cells]
                    if len(cells) != 3:
                        ds.warnings.append(
                            f"p{page_no}: row with {len(cells)} cells skipped: {cells}")
                        continue
                    if tuple(c.lower() for c in cells) == HEADER:
                        continue  # header (repeats on every page)
                    spec_type, attribute, value = cells
                    if not attribute:
                        ds.warnings.append(f"p{page_no}: row without attribute skipped: {cells}")
                        continue
                    ds.rows.append(RawRow(spec_type, attribute, value, page_no))

        if not ds.title:
            ds.warnings.append("No title found on page 1")
        if not ds.rows:
            ds.warnings.append("No specification table found")
        return ds
