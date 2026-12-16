"""Conservative, explicit guards for gaps in the frozen coverage registry."""

from dataclasses import dataclass
import re

from ..retrieval.service import Evidence, RetrievalResult
from .contracts import AnswerRequest, AnswerStatus, Qualification

BRANCH = "btech_branch_transfer_eligibility_timing"
NSS = "btech_nss_makeup_rate"
HISTORICAL = "historical_regulation_applicability"
HANDBOOK = "handbook_club_coverage"
HINDI = "hindi_ordinance_coverage"
CURRICULUM = "curriculum_coverage"

EMPTY = "I could not find enough verified evidence in the indexed IIITDM sources to answer this question."
CLARIFY = "Which IIITDM programme, curriculum version, or admission batch does your question concern?"
CURRENT_UNKNOWN = "The retrieved historical ordinance does not establish the current rule for this cohort."


@dataclass(frozen=True)
class Decision:
    status: AnswerStatus
    answer: str
    citations: tuple[str, ...] = ()


@dataclass(frozen=True)
class Coverage:
    qualifications: list[Qualification]
    decision: Decision | None
    historical_documents: frozenset[str]
    current_applicability_requested: bool


def _programme(text: str) -> set[str]:
    if re.search(r"\b(?:dual[\s-]+degree|dd)\b", text):
        dual = {"Dual Degree"}
    else:
        dual = set()
    if re.search(r"\bb[.\s-]*tech\b", text):
        dual.add("B.Tech")
    return dual


def assess_coverage(request: AnswerRequest, retrieval: RetrievalResult, admitted: dict[str, Evidence]) -> Coverage:
    entries = {entry["id"]: entry for entry in retrieval.limitations["limitations"]}
    question = request.query.casefold()
    historical = frozenset(s["document_id"] for s in entries.get(HISTORICAL, {}).get("sources", []))
    sources = {item.document.document_id for item in admitted.values()}
    scoped = _programme((request.filters.programme or "").casefold())
    if request.filters.document_id in historical:
        scoped.add("B.Tech" if request.filters.document_id == "btech-ordinance" else "Dual Degree")
    stated = _programme(question)
    programmes = scoped | stated
    wants_current = bool(request.filters.cohort or re.search(
        r"\b(current(?:ly)?|latest|today|this year|still appl\w*|my (?:batch|cohort)|"
        r"20\d\d (?:batch|cohort)|(?:batch|cohort) of 20\d\d)\b", question))

    switches = re.search(r"\b(?:chang\w*|switch\w*|transfer\w*|mov\w*)\b", question)
    branch_terms = re.search(r"\b(?:branch(?:es)?|departments?|disciplines?)\b", question)
    acronyms = set(re.findall(r"\b(?:cse|ece|me|mechanical|csai)\b", question))
    branch_question = bool(switches and (branch_terms or len(acronyms) >= 2) and not re.search(
        r"\b(?:credit|course)\s+transfers?\b|\btransfer\w*\s+(?:credits?|courses?)\b", question))
    nss_question = bool(re.search(r"\b(?:nss|national service scheme)\b", question) and re.search(
        r"\b(?:make[\s-]*up|miss\w*|absen\w*|compensat\w*|replac\w*|repeat\w*)\b", question))
    # Mixed and unspecified scopes can still include B.Tech.
    btech_scope_possible = programmes != {"Dual Degree"}
    branch_guard = branch_question and btech_scope_possible and BRANCH in entries
    nss_guard = nss_question and btech_scope_possible and NSS in entries
    club_question = bool((request.filters.document_id == "freshers-handbook-2024" or "handbook" in question)
                         and re.search(r"\bclubs?\b", question)
                         and re.search(r"\b(?:technical|description|list|mapping|page\s+14)\b", question))
    hindi_question = bool(re.search(r"\bhindi\b", question) and re.search(
        r"\b(?:ordinance|translat\w*|equivalen\w*|wording|meaning)\b", question))
    relevant = {ref for item in admitted.values() for ref in item.limitation_ids}
    if sources & historical:
        relevant.add(HISTORICAL)
    if branch_guard:
        relevant.add(BRANCH)
    if nss_guard:
        relevant.add(NSS)
    if club_question:
        relevant.add(HANDBOOK)
    if hindi_question:
        relevant.add(HINDI)
    if re.search(r"\b(?:syllabus|prerequisites?|reading list)\b", question) or request.filters.document_id:
        if any(s["document_id"] in (sources | {request.filters.document_id})
               for s in entries.get(CURRICULUM, {}).get("sources", [])):
            relevant.add(CURRICULUM)

    qualifications = [Qualification(id=key, detail=entry["limitation"])
                      for key, entry in entries.items() if key in relevant]
    calendar_notes = {item.document.document_id: item.document.verification_notes for item in admitted.values()
                      if item.document.document_type == "calendar" and item.document.verification_notes}
    qualifications.extend(Qualification(id=f"calendar_metadata:{key}", detail=detail)
                          for key, detail in calendar_notes.items())

    decision = None
    if not admitted:
        decision = Decision("insufficient_evidence", EMPTY)
    elif stated and scoped and stated.isdisjoint(scoped):
        decision = Decision("needs_clarification", CLARIFY)
    elif branch_guard:
        decision = (Decision("insufficient_evidence", "The reviewed B.Tech ordinance leaves branch-transfer "
                             "eligibility and timing unresolved. Please confirm the rule with Institute Academic Affairs.")
                    if "B.Tech" in programmes else Decision("needs_clarification", CLARIFY))
    elif nss_guard:
        decision = _nss_conflict(entries[NSS], admitted)
    elif (club_question and HANDBOOK in entries) or (hindi_question and HINDI in entries):
        decision = Decision("insufficient_evidence", EMPTY)
    elif wants_current and sources <= historical:
        decision = Decision("insufficient_evidence", CURRENT_UNKNOWN)
    elif not programmes and historical and historical <= {
        item.document.document_id for item in retrieval.results
    } and re.search(r"\b(?:ordinance|regulation|rule|eligible|eligibility|attendance|grade appeal)\b", question):
        decision = Decision("needs_clarification", CLARIFY)
    return Coverage(qualifications, decision, historical, wants_current)


def _nss_conflict(entry: dict, admitted: dict[str, Evidence]) -> Decision:
    for key, item in admitted.items():
        text = " ".join(item.embedding_text.split())
        four = re.search(r"\bfour NSO classes\b", text, re.IGNORECASE)
        two = re.search(r"\btwo classes for each class missed\b", text, re.IGNORECASE)
        if (any(source["document_id"] == item.document.document_id and set(source["pages"]) <= set(item.pages)
                for source in entry["sources"]) and NSS in item.limitation_ids
                and four and two):
            return Decision("conflicting_evidence", "The historical B.Tech ordinance includes NSS in both makeup "
                            f"statements. One describes {four.group(0)} and the other describes {two.group(0)} "
                            f"[{key}]. Ask Institute Academic Affairs to confirm the NSS-specific rate.", (key,))
    return Decision("conflicting_evidence", "The coverage review flags inconsistent NSS makeup rules in the "
                    "historical B.Tech ordinance. Ask Institute Academic Affairs to confirm the applicable rate.")
