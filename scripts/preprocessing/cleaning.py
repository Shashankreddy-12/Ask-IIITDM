import re
import unicodedata
from collections import Counter

from .models import CleanedPage, ExtractedPage


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"(?<=[a-z])\u00ad[ \t]*\n[ \t]*(?=[a-z])", "", text)
    return "\n".join(re.sub(r"[^\S\n]+", " ", line).strip() for line in text.splitlines()).strip()


def margin_key(s, height):
    if s.kind != "prose" or len(s.text) > 95:
        return None
    zone = "top" if s.bbox[3] < height * .09 else "bottom" if s.bbox[1] > height * .9 else None
    if zone:
        text = normalize(s.text)
        if re.fullmatch(r"(?:Page\s+)?\d+", text, re.I):
            text = "#page"
        elif re.search(r"\d|[%≤≥]|\b(?:not|must|shall)\b", text, re.I):
            return None
        return zone, text
    return None


def clean_document(pages: list[ExtractedPage]) -> list[CleanedPage]:
    counts = Counter()
    for page in pages:
        counts.update({margin_key(s, page.height) for s in page.segments} - {None})
    cleaned = []
    carried_section = carried_header = None
    for p in pages:
        segments = []
        if p.status != "ready":
            carried_section = carried_header = None
        for s in p.segments:
            key = margin_key(s, p.height)
            if key and counts[key] >= max(3, len(pages)*.45):
                continue
            text = normalize(s.text)
            if p.document.document_type == "ordinance" and s.kind != "table":
                # The ordinance typesets each letter and its points on the same baseline.
                grade = re.fullmatch(r"([A-Z])\n(\d{1,2})(?:\s+grade points|\s+[“\"])?(?:\n(.+))?", text, re.S)
                if grade:
                    letter, points, meaning = grade.groups()
                    text = f"{letter} | {points} | " + " ".join((meaning or "").split())
                    s = s.model_copy(update={"kind":"table", "section":"Letter Grades",
                                             "header":"Letter grade | Grade points | Description"})
            if s.section:
                carried_section, carried_header = s.section, s.header
            elif s.kind == "table" and carried_section and not s.header and (
                carried_section.startswith(("Course Name ", "Course Title "))
                or (carried_section.startswith("Semester ") and bool(
                    re.match(r"^\d+\s*\|", text)))
            ):
                # A continued semester grid sometimes has fewer phantom merged columns.
                header = carried_header
                if header and text.splitlines():
                    width = len(text.splitlines()[0].split("|"))
                    cells = [c.strip() for c in header.split("|") if c.strip()]
                    if len(cells) == width:
                        header = " | ".join(cells)
                    elif len(header.split("|")) != width:
                        header = None
                s = s.model_copy(update={"section": carried_section, "header": s.header or header})
            if s.kind == "table" and s.header and not s.review_units:
                text = s.header + "\n" + text
            if s.kind == "table" and s.section and not s.review_units:
                text = s.section + "\n" + text
            if text:
                segments.append(s.model_copy(update={"text": text}))
        status, warnings = p.status, list(p.warnings)
        if status == "ready" and not segments:
            status = "excluded"
            warnings.append("Only repeated margin text on this page")
        cleaned.append(CleanedPage(document_id=p.document.document_id, sha256=p.sha256,
                                  page=p.page, status=status, warnings=warnings, segments=segments))
    return cleaned
