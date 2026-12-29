"""Select intact policy passages from already admitted evidence, without a provider call."""

import re

from ..retrieval.service import Evidence
from ..policy import policy_clauses, policy_topic


def _terms(text: str) -> set[str]:
    return {word.removesuffix("s") for word in re.findall(r"[a-z]{4,}", text.lower())} - {
        "what", "when", "where", "which", "that", "with", "from", "have", "will",
        "does", "many", "there", "this", "should", "would", "course", "student",
    }


def select_passages(query: str, admitted: dict[str, Evidence], passages: dict[str, str]) -> dict[str, str]:
    """Prefer direct matches. Keep whole notices and comparable tables together."""
    if policy_topic(query):
        candidates = [(sid, item.document.document_id, item.embedding_text) for sid, item in admitted.items()]
        clauses = {f"{sid}:{n}": text for n, (sid, text) in enumerate(policy_clauses(query, candidates), 1)}
        if clauses:
            return clauses
    terms = _terms(query)
    if re.search(r"\batt\w*ance\b", query, re.I):
        terms.add("attendance")
    # Explicit requests for a specific FAQ must not mix in unrelated circulars.
    if re.search(r"\bFAQ\b", query, re.I):
        years = set(re.findall(r"\b20\d{2}\b", query))
        faq = {key: text for key, text in passages.items()
               if (doc := admitted[key.split(":")[0]].document).document_id.startswith("faq-")
               and (not years or str(doc.curriculum_year) in years)}
        if faq:
            direct = {key: text for key, text in faq.items() if len(terms & _terms(text)) >= 2}
            return direct or faq
    schemes = set(re.findall(r"\b(?:NPTEL|MOOC|SWAYAM|NCC|NSS)\b", query.upper()))
    selected = {}
    scheme_refs = {}
    focused_source = False
    for sid, item in admitted.items():
        doc = item.document
        group = {key: text for key, text in passages.items() if key.startswith(sid + ":")}
        if doc.document_type == "circular" and terms & _terms(doc.title):
            # A threshold, its exception and its approval process can span sentences.
            focused_source = True
            if group and all(len(piece) < 1600 for piece in group.values()):
                # Combine neighbouring sentences without breaking their exact source spans.
                start = 0
                for key, piece in group.items():
                    end = item.embedding_text.index(piece, start) + len(piece)
                    if end - start >= 750:
                        selected[key] = item.embedding_text[start:end].strip()
                        start = end
                if item.embedding_text[start:].strip():
                    selected[f"{sid}:{len(group)}"] = item.embedding_text[start:].strip()
            else:
                selected.update(group)
            continue
        for key, text in group.items():
            overlap = terms & _terms(text)
            if schemes.intersection(re.findall(r"\b[A-Z]{3,}\b", text.upper())):
                scheme_refs[key] = text
            if doc.document_type == "curriculum" and re.search(r"(?im)^\s*\|?\s*total\s*\|", text) and "total" in overlap:
                selected[key] = text
                focused_source = True
            elif "short" in terms and "shortage" in text.lower():
                selected[key] = text
            elif len(overlap) >= 2 and doc.document_type not in {"curriculum", "ordinance"}:
                selected[key] = text
    if scheme_refs:
        # Keep unrelated subquestions when they have their own subject.
        if not re.search(r"\b(?:attendance|hostel|fees|scholarship|registration)\b", query, re.I):
            return scheme_refs
        selected.update(scheme_refs)
    if focused_source and not re.search(r"\b(?:ordinance|historical)\b", query, re.I):
        return selected
    return passages


def curriculum_totals(query: str, admitted: dict[str, Evidence], passages: dict[str, str]) -> dict[str, str]:
    """Read the total column of semester credit tables ending in a 100% column."""
    if not re.search(r"\bcredits?\b", query, re.I) or not re.search(r"graduat|degree|total", query, re.I):
        return {}
    totals = {}
    for ref, text in passages.items():
        doc = admitted[ref.split(":")[0]].document
        if doc.document_type != "curriculum" or not doc.curriculum_year:
            continue
        for line in text.splitlines():
            cells = [part.strip() for part in line.split("|") if part.strip()]
            if len(cells) != 11 or cells[0].lower() != "total":
                continue
            if not all(re.fullmatch(r"\d+(?:\.0+)?", value) for value in cells[1:]):
                continue
            numbers = [int(value.split(".")[0]) for value in cells[1:]]
            if numbers[-1] == 100 and sum(numbers[:-2]) == numbers[-2]:
                totals[ref] = str(numbers[-2])
    return totals


def dated_rule(query: str, admitted: dict[str, Evidence], passages: dict[str, str]):
    """A dated change window can be shown without claiming current applicability."""
    if not re.search(r"\b(?:drop|withdraw\w*)\b", query, re.I):
        return None
    for key, text in passages.items():
        sid = key.split(":")[0]
        doc = admitted[sid].document
        if doc.document_type != "circular" or not doc.academic_term:
            continue
        if re.search(r"\badd\s*/\s*drop\b", text, re.I) and re.search(r"\b\d{2}\.\d{2}\.\d{4}\b", text):
            return sid, doc.academic_term, text
    return None
