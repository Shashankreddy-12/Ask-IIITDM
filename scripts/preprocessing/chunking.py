"""Two strategies over character slices of quality-approved cleaned segments."""
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass

from .models import Chunk, Config, Span
from .tokenization import REVISION, count, offsets

CLAUSE = re.compile(r"^(?:[OR]\s*\.?\s*\d+(?:\.\d+)*|\d+(?:\.\d+)*[.)])\s+", re.I)
COURSE = re.compile(r"^Course Code\s*\|\s*([^|\n]+)\|\s*Course Title\s*\|\s*([^|\n]+)", re.I)
SYLLABUS_ROW = re.compile(r"^Contents of the course\s*\([^)]*\)\s*\|", re.I)


@dataclass
class Piece:
    page: int
    index: int
    text: str
    method: str
    warnings: list[str]
    start: int = 0


def make_chunk(doc, digest, strategy, config, pieces, section, prefix):
    body = "\n\n".join(p.text for p in pieces)
    if any(p.text == prefix for p in pieces):
        prefix = ""
    text = (prefix + "\n" if prefix else "") + body
    spans = [Span(page=p.page, segment=p.index, start=p.start, end=p.start + len(p.text)) for p in pieces]
    pages = sorted({p.page for p in pieces})
    identity = [doc.document_id, digest, strategy, REVISION, config.model_dump(),
                [s.model_dump() for s in spans], text]
    key = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
    return Chunk(chunk_id=key, document=doc, sha256=digest, page_start=pages[0], page_end=pages[-1],
                 pages=pages, section_path=[section] if section else [], sources=spans,
                 embedding_text=text, token_count=count(text), config=config, strategy=strategy,
                 methods=sorted({p.method for p in pieces}),
                 warnings=sorted({w for p in pieces for w in p.warnings}))


def eligible_runs(pages):
    run = []
    for p in pages:
        if p.status != "ready":
            if run:
                yield run
                run = []
            continue
        for i, s in enumerate(p.segments):
            if s.ready and s.text.strip() and not s.review_units:
                run.append((Piece(p.page, i, s.text, s.method, p.warnings), s))
            elif run:
                yield run
                run = []
    if run:
        yield run


def reviewed_chunks(doc, digest, pages, cfg, strategy, issues=None):
    """Keep verified continued rows and their governing notes in one chunk."""
    units = defaultdict(list)
    for page in pages:
        if page.status != "ready" or page.sha256 != digest:
            continue
        for index, segment in enumerate(page.segments):
            if segment.ready and segment.method == "visual_review":
                for unit in segment.review_units:
                    units[unit].append((Piece(page.page, index, segment.text, segment.method,
                                              page.warnings), segment))
    for unit, entries in units.items():
        seen = {piece.page for piece, _ in entries}
        first = entries[0][1]
        pieces = [piece for piece, _ in entries]
        prefix = "\n".join(filter(None, (first.section, first.header)))
        full_text = prefix + "\n" + "\n\n".join(p.text for p in pieces)
        reason = None
        if any(set(s.required_pages) != seen for _, s in entries):
            reason = "A required physical page is missing or remains quarantined"
        elif count(full_text) > cfg.size:
            reason = "Verified policy unit exceeds configured budget"
        if reason:
            if issues is not None:
                issues.append(dict(document_id=doc.document_id, unit=unit, reason=reason,
                                   pages=sorted(seen), strategy=strategy))
        else:
            yield make_chunk(doc, digest, strategy, cfg, pieces, first.section, prefix)


def slice_piece(p, start, end):
    return Piece(p.page, p.index, p.text[start:end], p.method, p.warnings, p.start + start)


def fixed_chunks(doc, digest, pages, cfg, issues=None):
    yield from reviewed_chunks(doc, digest, pages, cfg, "fixed", issues)
    for run in eligible_runs(pages):
        sequence = "\n\n".join(p.text for p, _ in run)
        tokens = offsets(sequence)
        boundaries = []
        cursor = 0
        for p, _ in run:
            boundaries.append((cursor, cursor + len(p.text), p))
            cursor += len(p.text) + 2
        i = block = 0
        while i < len(tokens):
            end = min(i + cfg.size - 2, len(tokens))
            while True:
                left, right = tokens[i][0], tokens[end-1][1]
                while boundaries[block][1] <= left:
                    block += 1
                pieces = []
                for a,b,p in boundaries[block:]:
                    if a >= right:
                        break
                    pieces.append(slice_piece(p, max(0,left-a), min(b,right)-a))
                if count("\n\n".join(p.text for p in pieces)) <= cfg.size:
                    break
                end -= 1
            yield make_chunk(doc, digest, "fixed", cfg, pieces, None, "")
            if end == len(tokens):
                break
            i = max(i + 1, end - cfg.overlap)


def split_prose(piece, budget, prefix, preferred_boundary=None):
    """Prefer paragraphs, then sentences, then original character offsets."""
    current = piece
    while count(prefix + current.text) > budget:
        tokens = offsets(current.text)
        end = tokens[min(len(tokens), max(1, budget-count(prefix)))-1][1]
        while end and count(prefix + current.text[:end]) > budget:
            end -= 1
        if not end:
            raise ValueError("Context leaves no room for source text")
        patterns = [r"\n\s*\n", r"(?<=[.!?])\s+"]
        if preferred_boundary:
            patterns.insert(0, preferred_boundary)
        for pattern in patterns:
            cuts = [m.end() for m in re.finditer(pattern, current.text[:end])]
            if cuts and cuts[-1] >= end // 3:
                end = cuts[-1]
                break
        yield slice_piece(current, 0, end)
        current = slice_piece(current, end, len(current.text))
    if current.text.strip():
        yield current


def split_syllabus_row(piece, table, prefix, budget):
    """Split the long syllabus cell while carrying the course and row label."""
    label = SYLLABUS_ROW.match(piece.text)
    course = COURSE.search(table.text, 0)
    if not label or not course or count(prefix) >= budget - 10:
        return []
    return list(split_prose(piece, budget, prefix + "\n",
                            r"(?:\[[LTP]\s*\d+\]|\([LTP]\s*\d+\))\s+"))


def structured_chunks(doc, digest, pages, cfg, issues):
    yield from reviewed_chunks(doc, digest, pages, cfg, "structured", issues)
    for run in eligible_runs(pages):
        group = []
        pending_headings = []
        section = None
        prefix = ""

        def flush():
            if group:
                yield make_chunk(doc, digest, "structured", cfg, group, section, prefix)
                group.clear()

        for index, (p, s) in enumerate(run):
            clause = CLAUSE.match(p.text)
            next_clause = CLAUSE.match(run[index+1][0].text) if index+1 < len(run) else None
            chapter_heading = (clause and clause[0].strip().endswith(".0") and next_clause
                               and next_clause[0].strip().startswith(clause[0].strip()[:-1])
                               and count(p.text) < 20)
            if s.kind == "heading" or chapter_heading:
                compact = re.sub(r"[^A-Z]", "", p.text.upper())
                if compact in {"INDIANINSTITUTEOFINFORMATIONTECHNOLOGY",
                               "DESIGNANDMANUFACTURINGIIITDMKANCHEEPURAM",
                               "COURSEFORMAT", "COURSEFORM"}:
                    continue
                yield from flush()
                pending_headings.append(p)
                section = s.section or p.text
                continue
            heading = s.section or (clause.group().strip() if clause else None)
            if heading or s.kind == "table":
                yield from flush()
                section = heading or section
            context = "\n".join(filter(None, (section, s.header if s.kind == "table" else None)))
            if count(context) >= cfg.size-2:
                # The full heading remains in its source segment / section_path.
                context = ""
            if context != prefix:
                yield from flush()
            prefix = context
            if s.kind == "table":
                pos = 0
                parts = []
                for row in p.text.splitlines(keepends=True):
                    value = row.rstrip("\r\n")
                    if value.strip() and value not in (s.header, s.section):
                        parts.append(slice_piece(p, pos, pos+len(value)))
                    pos += len(row)
            else:
                parts = split_prose(p, cfg.size, prefix + "\n" if prefix else "")
            for part in parts:
                if not part.text.strip():
                    continue
                if count((prefix + "\n" if prefix else "") + part.text) > 512:
                    yield from flush()
                    course = COURSE.match(p.text)
                    label = SYLLABUS_ROW.match(part.text)
                    if s.kind == "table" and course and label:
                        syllabus = " | ".join((course[1].strip(), course[2].strip()))
                        row_prefix = "\n".join(filter(None, (syllabus, s.header, label[0].rstrip(" |"))))
                        splits = split_syllabus_row(part, p, row_prefix, cfg.size)
                        if splits:
                            for split in splits:
                                yield make_chunk(doc, digest, "structured", cfg, [split], syllabus, row_prefix)
                            issues.append(dict(document_id=doc.document_id, page=p.page, segment=p.index,
                                               start=part.start, end=part.start+len(part.text),
                                               status="recovered", chunks=len(splits),
                                               reason="Split long syllabus cell with repeated course and row label"))
                            continue
                    issues.append(dict(document_id=doc.document_id, page=p.page, segment=p.index,
                                       start=part.start, status="withheld",
                                       reason="Complete table row exceeds model limit"))
                    continue
                combined = "\n\n".join(x.text for x in group + [part])
                if group and count((prefix + "\n" if prefix else "") + combined) > cfg.size:
                    yield from flush()
                if pending_headings:
                    headings = pending_headings
                    joined = "\n\n".join(h.text for h in headings + [part])
                    if count((prefix + "\n" if prefix else "") + joined) <= cfg.size:
                        group.extend(headings)
                    pending_headings.clear()
                group.append(part)
            if s.kind == "table":
                yield from flush()
        yield from flush()
