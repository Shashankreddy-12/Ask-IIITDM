"""Exact course lookups in complete, scoped L/T/P/C tables."""
import re

PROGRAMMES = {
    "cse-ai": r"\bcse[\s-]*ai\b",
    "cse": r"\bcse\b(?![\s-]*ai\b)",
    "ece": r"\bece\b",
    "me": r"(?i:\bmechanical(?: engineering)?\b)|\bME\b",
    "de": r"\bdesign engineering\b",
    "sm": r"\bsmart manufacturing\b",
    "ep": r"\b(?:ep|engineering physics)\b",
}


def course_scope(query):
    """Decline broad policy questions and cross-programme comparisons."""
    if not re.search(r"\b(?:sem(?:ester)?s?|credits?)\b", query, re.I):
        return None
    if re.search(r"\b(?:eligib\w*|graduate|prerequisites?|backlogs?|instead|electives?|transfer|total|failed|register|attendance|fees?)\b", query, re.I):
        return None
    matches = [p for p, pattern in PROGRAMMES.items() if re.search(pattern, query, re.I if p != "me" else 0)]
    if len(matches) != 1:
        return None
    return "bt-" + matches[0] + "-", set(re.findall(r"\b20\d\d\b", query))


def candidate_rows(query, doc_id, text, scope):
    """Match complete rows for retrieval even when the header was split off."""
    prefix, years = scope
    year = doc_id.removeprefix(prefix)
    if not doc_id.startswith(prefix) or not re.fullmatch(r"20\d\d", year) or (years and year not in years):
        return
    for line in text.splitlines():
        cells = [s.strip() for s in line.split("|") if s.strip()]
        if len(cells) != 8 or not cells[0].isdigit() or not re.fullmatch(r"(?:\d\d)?[A-Z]{2,5}\d{4}", cells[1]):
            continue
        if not all(re.fullmatch(r"\d+(?:\.\d+)?", v) for v in cells[-4:]):
            continue
        name = re.sub(r"^BT-[A-Z]+-|\s*\([^()]*\)$", "", cells[2]).strip()
        if len(name) >= 5 and re.search(r"\b" + re.escape(name) + r"\b(?!\s+(?:practice|lab)\b)", query, re.I):
            yield line, cells[1], name, cells[-1]


def course_rows(query, doc_id, text, scope):
    """Only assign credits and semesters using an intact table."""
    for block in re.split(r"(?m)(?=^Semester \d+\s*$)", text):
        lines = block.splitlines()
        if len(lines) < 3 or not re.fullmatch(r"Semester \d+", lines[0]):
            continue
        header = [s.strip() for s in lines[1].split("|") if s.strip()]
        if header[-4:] != ["L", "T", "P", "C"]:
            continue
        for line, code, name, credits in candidate_rows(query, doc_id, block, scope):
            yield lines[0], code, name, credits, block[:block.index(line)+len(line)]


def verified_rows(query, item, scope, pages):
    doc_id = item.document.document_id
    if not pages:
        yield from course_rows(query, doc_id, item.embedding_text, scope)
        return
    for span in item.sources:
        page = pages.get((doc_id, span.page))
        if not page or page.status != "ready" or page.sha256 != item.sha256:
            continue
        segment = page.segments[span.segment]
        if not segment.ready or segment.kind != "table":
            continue
        for sem, code, name, credits, block in course_rows(query, doc_id, segment.text, scope):
            row = block.splitlines()[-1]
            if row in segment.text[span.start:span.end] and row in item.embedding_text.splitlines():
                yield sem, code, name, credits, block if block in item.embedding_text else row

