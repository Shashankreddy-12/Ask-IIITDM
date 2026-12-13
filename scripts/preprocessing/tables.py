"""Reconstruct native cell grids and keep calendar events with their printed dates."""
import re
from datetime import datetime

import pymupdf

from .models import Segment


def cell(value: str | None) -> str:
    return " ".join((value or "").split())


def reviewed_regions(page: pymupdf.Page, approval: dict) -> list[Segment]:
    """Translate reviewed page-local cells into segments, preserving blank columns."""
    result = []
    for region in approval["verified_regions"]:
        x0, y0, x1, y1 = region["region"]
        cells = region["cells"]
        columns = region.get("columns", [])
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError("Invalid reviewed PDF region")
        if (columns and len(cells) != len(columns)) or (not columns and len(cells) != 1):
            raise ValueError("Reviewed cells disagree with their column count")
        units = [region["unit"], *region.get("also_units", [])] if "unit" in region else []
        pages = region.get("pages", [])
        if units and (page.number + 1 not in pages or sorted(set(pages)) != pages):
            raise ValueError("Invalid reviewed row provenance")
        box = (x0 * page.rect.width, y0 * page.rect.height, x1 * page.rect.width, y1 * page.rect.height)
        result.append(Segment(text=" | ".join(cells), bbox=box, section=region["section"],
                              header=" | ".join(columns) or None, kind="table" if columns else "prose",
                              method="visual_review", ready=region.get("ready", True),
                              review_units=units, required_pages=pages))
    return result


def calendar_rows(rows: list[list], bbox: tuple, warnings: list[str], reviewed_events=None) -> list[Segment]:
    months = [(i, cell(v)) for i, v in enumerate(rows[0]) if re.fullmatch(r"[A-Z][a-z]{2}-\d\d", cell(v))]
    if len(months) != 6:
        raise ValueError("Unrecognized calendar month layout")
    result = []
    for group, (col, month) in enumerate(months):
        end = months[group+1][0] if group + 1 < len(months) else len(rows[0])
        if cell(rows[1][col]) != "Date" or cell(rows[1][end-1]) != "Days":
            raise ValueError("Unrecognized calendar date/day columns")
        events = []
        for row in rows[2:]:
            day = cell(row[col])
            label = " ".join(filter(None, map(cell, row[col+1:end-1])))
            if not label.strip("* "):
                continue
            if not day.isdecimal() or not re.fullmatch(r"[A-Z][a-z]{2}", cell(row[0])):
                warnings.append(f"Review unpaired event in {month}")
                continue
            date = datetime.strptime(day + "-" + month, "%d-%b-%y")
            if date.strftime("%a") != cell(row[0]):
                warnings.append(f"Review weekday disagreement on {date.date()}")
                continue
            # The January calendar overlays two E-Summit labels on weekend asterisks.
            if "*" in label:
                replacement = (reviewed_events or {}).get(str(date.date()))
                if replacement is None:
                    warnings.append(f"Review overprinted event on {date.date()}")
                    continue
                label = replacement
            events.append(f"{date.date()} | {cell(row[0])} | {label}")
        if events:
            result.append(Segment(text="\n".join(events), bbox=bbox, kind="table",
                                  method="calendar_grid", section=month, header="Date | Day | Event"))
    return result


def table_segments(rows: list[list], bbox: tuple, method: str) -> list[Segment]:
    """Keep a stable column index even when a cell is empty or merged."""
    result = []
    header = section = None
    pending = []

    def flush():
        if pending:
            result.append(Segment(text="\n".join(pending), bbox=bbox, method=method,
                                  kind="table", section=section, header=header))
            pending.clear()

    for raw in rows:
        cols = list(map(cell, raw))
        values = [v for v in cols if v]
        if not values:
            continue
        first = values[0]
        if len(values) == 1 and re.match(r"Semester\b", first, re.I):
            flush()
            section, header = first, None
        elif (first.replace(" ", "").lower() in {"s.no", "s.no.", "sl.no", "month", "grade", "grades", "coursecode"}
              and len(values) >= 2 and not re.search(r"\d{3}", " ".join(values))):
            flush()
            header = " | ".join(cols)
        else:
            if first in {"Course Name", "Course Title"} and len(values) > 1:
                flush()
                section = " ".join(values[:4])
                header = None
            pending.append(" | ".join(cols))
    if not pending and section and header:
        result.append(Segment(text=section, bbox=bbox, kind="heading", method=method,
                              section=section, header=header))
    flush()
    return result


def extract_tables(page: pymupdf.Page, is_calendar: bool, fallback, warnings: list[str], reviewed_events=None):
    drawings = page.get_drawings()
    if len(drawings) < 2 and not is_calendar:
        return [], []
    native = page.find_tables(paths=drawings).tables
    grids = [(t.extract(), t.bbox, "pymupdf_table") for t in native]
    if not grids and (is_calendar or len(drawings) >= 12):
        grids = [(t.extract(), t.bbox, "pdfplumber_table") for t in fallback()]
    if is_calendar and not grids:
        raise ValueError("Calendar grid unavailable")
    segments, boxes = [], []
    for rows, bbox, method in grids:
        if len(rows) < 2 or max(map(len, rows)) < 2:
            continue
        parts = (calendar_rows(rows, bbox, warnings, reviewed_events) if is_calendar and len(rows[0]) >= 12
                 else table_segments(rows, bbox, method))
        if parts:
            segments.extend(parts)
            boxes.append(pymupdf.Rect(bbox))
    return segments, boxes
