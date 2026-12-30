"""Expand hybrid hits within the already filtered snapshot, retaining real chunk IDs."""
import re
from ..structured import MID_RESULTS, academic_terms, route_for, structured_hits
from .course_tables import PROGRAMMES

# An admission year does not establish which edition of a syllabus applies.
ADMISSION_YEAR = re.compile(
    r"\b(?:20\d\d[\s-]+(?:batch|cohort|intake)|(?:batch|cohort|intake)[\s:-]+(?:of\s+)?20\d\d)\b",
    re.I,
)


def branch_text(query):
    text = re.sub(r"\bcomputer science and engineering\b", "CSE", query, flags=re.I)
    text = re.sub(r"\bCSE\s*(?:\(AI\)|with (?:a )?(?:major|speciali[sz]ation) in "
                  r"(?:artificial intelligence|AI)\b)", "CSE-AI", text, flags=re.I)
    text = re.sub(r"\belectronics and communication engineering\b", "ECE", text, flags=re.I)
    return text


def curriculum_scope(query):
    """Use the catalogue's branch codes, retaining all explicitly compared versions."""
    text = branch_text(query)
    branches = {p for p, pat in PROGRAMMES.items() if re.search(pat, text, 0 if p == "me" else re.I)}
    branches.update(code.lower() for code in re.findall(r"\b(?:SM|DE)\b", text))
    # A timetable year, admission batch or policy date is not a curriculum edition.
    years = set()
    if branches or re.search(r"\bcurricul(?:um|a)\b", text, re.I):
        dated = re.sub(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+20\d\d\b"
                       r"|\b20\d\d\s+(?:notice|circular|calendar|faq)\b",
                       " ", ADMISSION_YEAR.sub(" ", text), flags=re.I)
        years = set(re.findall(r"\b20\d\d\b", dated))
    return branches, years


def _position(row):
    start = row["provenance"]["sources"][0]
    return start["page"], start["segment"], start["start"], row["chunk_id"]


def _words(s):
    return " ".join(re.findall(r"[a-z0-9]+", s.casefold()))


def table_entries(text):
    """Return (code, title, credits, exact excerpt, section) for complete LTPC rows."""
    semester = re.search(r"(?im)^Semester\s+(\d+)\s*$", text)
    if semester and re.search(r"L\s*\|\s*T\s*\|\s*P\s*\|\s*C\b", text):
        for line in text.splitlines():
            cells = [s.strip() for s in line.split("|")]
            if len(cells) == 8 and re.fullmatch(r"\d*[A-Z]{2,4}\d{4}", cells[1]) and cells[-1].isdigit():
                yield cells[1], cells[2], int(cells[-1]), line, "Semester " + semester[1]
    header = re.search(r"Course Code\s*\|\s*(\w+)\s*\|\s*Course Title\s*\|\s*([^|\n]+)[^\n]*\n"
                       r"[^|]{0,120}\|[^\n]*Structure \(LTPC\)\s*\|\s*L\s*\|\s*T\s*\|\s*P\s*\|\s*C"
                       r"\s*\n[\s|]*\d+\s*\|\s*\d+\s*\|\s*\d+\s*\|\s*(\d+)\b", text)
    if header:
        yield header[1], header[2].strip(), int(header[3]), header[0], "Course description"


def mentioned(query, code, title):
    q = " " + _words(query) + " "
    return f" {code.lower()} " in q or (len(_words(title)) >= 5 and f" {_words(title)} " in q)


def _complement(query, hits):
    """Reserve one hybrid hit for a later question before expanding neighbors."""
    clauses = re.split(r"(?:\?|;|\b(?:and|or)\b)\s*(?=(?:what|which|how|when|where|"
                       r"will|do|does|can|is|are|who)\b)", query, flags=re.I)
    if len(clauses) < 2:
        return None
    words = _words(clauses[-1]).split()
    common = set("what which when where will does have that this from with there many should".split())
    terms = {w for w in words if len(w) >= 4 and w not in common}
    if len(terms) < 2:
        return None
    phrases = {f"{a} {b}" for a, b in zip(words, words[1:]) if a in terms and b in terms}
    for hit in hits:
        body = _words(hit["embedding_text"])
        title_terms = terms.intersection(_words(hit["metadata"].get("title") or "").split())
        if (any(f" {phrase} " in f" {body} " for phrase in phrases)
                or (title_terms and (terms - title_terms).intersection(body.split()))):
            return hit
    return None


def expand_sections(query, hits, eligible, corpus):
    """Retain primary hits, then attach adjacent steps, rows and related FAQ sections."""
    if not hits:
        return hits
    docs = {}
    for cid in sorted(eligible):
        row = corpus[cid]
        docs.setdefault(row["metadata"]["document_id"], []).append(row)
    branches, years = curriculum_scope(query)
    terms = set(academic_terms(query))
    # Filter the hybrid tail too, before top-k. A shared course code alone
    # doesn't establish which programme or curriculum edition the student means.
    for doc in list(docs):
        # Filter before neighbors and top-k so a near-identical older notice
        # can't displace all the passages from the requested term.
        doc_terms = academic_terms(docs[doc][0]["metadata"].get("academic_term") or "")
        if len(terms) == 1 and doc_terms and terms.isdisjoint(doc_terms):
            del docs[doc]
            continue
        match = re.fullmatch(r"bt-([a-z-]+)-(20\d\d)", doc)
        if match and ((branches and match[1] not in branches) or (years and match[2] not in years)):
            del docs[doc]
    hits = [hit for hit in hits if hit["metadata"]["document_id"] in docs]
    chosen = {}
    def add(row):
        chosen.setdefault(row["chunk_id"], row)

    route = route_for(query)
    if route and MID_RESULTS in route.events:
        for row in structured_hits(route, eligible, corpus):
            add(row)

    # A course title may match a syllabus but not the semester summary, or vice versa.
    if re.search(r"\b(?:credit\w*|ltpc|semester|course code\w*)\b", query, re.I):
        for doc, rows in docs.items():
            if not doc.startswith("bt-"):
                continue
            for row in rows:
                for code, title, _, _, _ in table_entries(row["embedding_text"]):
                    if mentioned(query, code, title):
                        add(row)
                        break

    for hit in hits[:3]:
        add(hit)
    complementary = _complement(query, hits)
    if complementary:
        add(complementary)
    for hit in hits[:3]:
        meta = hit["metadata"]
        if meta["document_type"] not in {"calendar", "faq", "circular", "ordinance"}:
            continue
        rows = sorted(docs[meta["document_id"]], key=_position)
        idx = next(i for i, r in enumerate(rows) if r["chunk_id"] == hit["chunk_id"])
        prov = hit["provenance"]
        for offset in (1, -1, 2, -2):
            if not 0 <= idx + offset < len(rows):
                continue
            other = rows[idx + offset]
            neighbor = other["provenance"]
            same_section = prov["section_path"] and prov["section_path"] == neighbor["section_path"]
            same_page = set(prov["pages"]).intersection(neighbor["pages"])
            if (same_page and same_section) or (abs(offset) == 1 and (
                meta["document_type"] == "faq" or same_page and meta["document_type"] in {"calendar", "circular"}
            )):
                add(other)
        if len(chosen) >= 8:
            break
    for hit in hits:
        add(hit)
    rows = list(chosen.values())
    # Respect an explicit single source request; keep cross-source comparisons intact.
    families = re.findall(r"\b(faq|ordinance|handbook|calendar|circular|curriculum)\b", query.lower())
    if len(set(families)) == 1 and re.search(r"\b(?:according to|under|from|as per|in the)\b", query, re.I):
        family = families[0]
        scoped = [r for r in rows if r["metadata"]["document_type"] == family]
        if family == "ordinance" and re.search(r"\bdual degree\b", query, re.I) and not re.search(r"b\.?tech", query, re.I):
            scoped = [r for r in scoped if "dual" in (r["metadata"].get("programme") or "").lower()]
        if scoped:
            rows = scoped
    return rows
