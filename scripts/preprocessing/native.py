import hashlib
from collections.abc import Callable

import pymupdf

from .models import ExtractedPage, Segment
from .ocr import recognize
from .tables import extract_tables, reviewed_regions


def native_blocks(page: pymupdf.Page, table_boxes: list) -> list[Segment]:
    segments = []
    # Skip spans by their centre so prose sharing a block with a table survives.
    for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        lines, bounds = [], pymupdf.Rect()
        for line in block.get("lines", []):
            texts = []
            for span in line["spans"]:
                rect = pymupdf.Rect(span["bbox"])
                centre = (rect.tl + rect.br) / 2
                if not any(centre in box for box in table_boxes):
                    texts.append(span["text"])
                    bounds |= rect
            if value := "".join(texts).strip():
                lines.append(value)
        if lines:
            text = "\n".join(lines)
            kind = "heading" if len(text) < 95 and text.isupper() else "prose"
            segments.append(Segment(text=text, bbox=tuple(bounds), kind=kind))
    return segments


def extract_page(page, doc, digest, audit, note, dpi, version, fallback: Callable, reviews: dict):
    raw = page.get_text()
    result = ExtractedPage(document=doc, sha256=digest, page=page.number+1,
                           height=page.rect.height, native_text=raw, segments=[])
    number = result.page
    approved = reviews.get(f"{doc.document_id}/{number}", {})
    if approved.get("verified_regions") and approved.get("sha256") != digest:
        result.status = "review"
        result.warnings.append("PDF hash differs from the visually reviewed regions")
        return result
    if number in note.get("photograph_pages", []):
        result.status = "photo"
        return result
    if audit.get("blank_candidate") and not raw.strip():
        result.status = "blank"
        return result
    if doc.document_type == "ordinance" and any("\u0900" <= c <= "\u097f" for c in raw):
        result.status = "review"
        result.warnings.append("Mixed-script ordinance requires Hindi verification; equivalence unknown")
        result.segments = [s.model_copy(update={"ready": False}) for s in native_blocks(page, [])]
        try:
            _, info = recognize(page, dpi, version, lang="hin+eng")
            result.ocr.append(info)
        except RuntimeError as exc:
            result.ocr.append(dict(word_count=0, error=type(exc).__name__, language="hin+eng"))
        return result
    if approved.get("reviewed_only") and approved.get("verified_regions"):
        # For a visual replacement page the original text remains audit evidence.
        # A reviewed transcription can still contain explicitly held regions.
        result.segments = reviewed_regions(page, approved)
        result.warnings.extend(approved.get("warnings", []))
        if not any(segment.ready for segment in result.segments):
            result.status = "review"
        return result
    reviewed = audit.get("ocr_candidate", False) or number in note.get("check_text_pages", [])
    fragmented = doc.curriculum_year == 2025 and audit.get("image_count", 0) >= 8 and len(raw.strip()) < 220
    if reviewed or fragmented or (not raw.strip() and page.get_image_info()):
        clip = None
        if fragmented and not audit.get("ocr_candidate"):
            # Crop to the union of image fragments, retaining native prose outside it.
            rect = pymupdf.Rect()
            for im in page.get_image_info():
                rect |= pymupdf.Rect(im["bbox"])
            if rect and rect.get_area() < .95 * page.rect.get_area():
                clip = (rect + (-3,-3,3,3)) & page.rect
        segment, info = recognize(page, dpi, version, clip)
        result.ocr.append(info)
        result.segments = native_blocks(page, [clip]) if clip else []
        if approved.get("sha256") == digest:
            # Only reviewed body text between unambiguous OCR anchors may enter chunks.
            if hashlib.sha256(segment.text.encode()).hexdigest() == approved.get("ocr_sha256"):
                body = segment.text[approved["start"]:approved["end"]]
                for old, new in approved.get("corrections", {}).items():
                    body = body.replace(old, new)
                segment = segment.model_copy(update={"text": body.strip(), "ready": True})
                result.warnings.append("Only the visually reviewed OCR range is eligible")
                result.warnings.extend(approved.get("warnings", []))
        if approved.get("verified_regions") and approved.get("sha256") == digest:
            result.segments = ([segment] if segment.ready else []) + reviewed_regions(page, approved)
            result.warnings.extend(w for w in approved.get("warnings", []) if w not in result.warnings)
            return result
        result.segments.append(segment)
        if not segment.ready:
            result.status = "review"
            result.warnings.append("OCR transcription or cell alignment awaits verification")
        return result
    review = reviews.get(f"{doc.document_id}/{number}", {})
    events = review.get("events") if review.get("sha256") == digest else None
    tables, boxes = extract_tables(page, doc.document_type == "calendar", fallback, result.warnings, events)
    verified = reviewed_regions(page, approved) if approved.get("verified_regions") else []
    reviewed_boxes = [pymupdf.Rect(s.bbox) for s in verified]
    if reviewed_boxes:
        tables = [s for s in tables if not any(pymupdf.Rect(s.bbox).intersects(box) for box in reviewed_boxes)]
        result.warnings.extend(approved.get("warnings", []))
    blocks = native_blocks(page, boxes + reviewed_boxes)
    if doc.document_type == "calendar" and not any(s.method == "calendar_grid" for s in tables):
        raise ValueError("Unrecognized calendar structure")
    result.segments = sorted(tables + blocks + verified, key=lambda s: (round(s.bbox[1], 1), s.bbox[0]))
    # Unruled, side-by-side text blocks can require explicit column order.
    if any(a.bbox[2] < b.bbox[0]-8 and min(a.bbox[3], b.bbox[3])-max(a.bbox[1], b.bbox[1]) > 28
           for a in blocks for b in blocks):
        result.status = "review"
        result.warnings.append("Overlapping column heights; verify reading order")
    if "\ufffd" in raw:
        result.status = "review"
        result.warnings.append("Replacement glyphs in native text")
    if not result.segments:
        result.status = "review"
        result.warnings.append("No usable text or structured grid")
    return result
