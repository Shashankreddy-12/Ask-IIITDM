"""Shared routing for dated academic tables and labelled exam scores."""
import re
from dataclasses import dataclass
from datetime import date

TERM = re.compile(
    r"\b(jan(?:uary)?|jul(?:y)?|aug(?:ust)?)\s*[-–—/]\s*(may|nov(?:ember)?|dec(?:ember)?)\s+(20\d{2})\b",
    re.I,
)


def academic_terms(text):
    return [(m[1][:3].lower(), m[2][:3].lower(), m[3]) for m in TERM.finditer(text)]


MID_RESULTS = "Mid-semester results"
EVENTS = {
    MID_RESULTS: r"Declaration of Mid Semester Exam Results",
    "End-semester exams": r"End Semester Examination(?: \([^)]+\))?",
    "Classes begin": r"(?:Semester Enrollment and )?Commencement of Classes(?:/ Orientation Program)?",
    "Last instructional day": r"Last Instructional Day",
    "Course registration week": r"Semester Course Registration Week",
    "Results": r"Declaration of Results",
}
EXAMS = "End-semester exams"


@dataclass(frozen=True)
class Route:
    kind: str
    term: str = ""
    events: tuple[str, ...] = ()
    cohort: str = ""


def route_for(query):
    q = re.sub(r"[‑–—]", "-", query.casefold())
    terms = re.findall(r"\b(jan(?:uary)?|aug(?:ust)?|jul(?:y)?)\s*(?:-|to)\s*(may|dec(?:ember)?|nov(?:ember)?)\s*(20\d\d)\b", q)
    if len(terms) > 1:
        return None
    term = ""
    if terms:
        a, b, year = terms[0]
        term = f"{a[:3].title()}-{b[:3].title()} {year}"
    if re.search(r"\b(?:fees?|attendance|leave|supplementary|make[ -]?up|reschedul\w*|revised|postpon\w*|scholarship|backlog|cgpa|sgpa|appeal|revaluation|regrade|retest)\b", q):
        return None
    if re.search(r"\d\s*/\s*\d", q) and re.search(r"\b(?:(?:mid|end)[ -]?sem\w*|mse|ese)\b", q):
        if re.search(r"\b(?:sidi|lab|practical|design studio)\b", q):
            return None
        return Route("grading", term)
    # A midterm results row is distinct from the generic end-of-term declaration.
    if (term and re.search(r"\bmid[ -]?sem(?:ester)?s?\b", q) and re.search(r"\bresults?\b", q)
            and re.search(r"\b(?:when|dates?|day|announced?|declared?)\b", q)
            and not re.search(r"\b(?:end[ -]?sem\w*|placement|selection|admission|project|venue|room|quiz)\b", q)):
        slot = re.search(r"\bslot\s+([a-z](?:/[a-z])?)\b|\b([a-z](?:/[a-z])?)\s+slot\b", q)
        events = [MID_RESULTS]
        if slot:
            events.insert(0, "Mid-semester exam slot " + (slot[1] or slot[2]).upper())
        cohort = re.search(r"\b(?:ug|dd|ug/dd)\s+(20\d\d)\s+batch\b", q)
        returning = re.search(r"\breturning\b|\b(?:joined|admitted|enrolled)\b.{0,20}\bbefore " + year + r"\b", q)
        return Route("calendar", term, tuple(events), cohort[1] if cohort else "returning" if returning else "")
    if not re.search(r"\b(?:when|dates?|scheduled|start\w*|begin\w*|end(?:ed|ing)?|last|finish\w*)\b", q):
        return None
    events = []
    if re.search(r"\bend[ -]?sem(?:ester)?s?\b", q) and re.search(r"\b(?:exam\w*|when|dates?|endsems)\b", q):
        events.append(EXAMS)
    if re.search(r"\bclasses\b.*\b(?:start\w*|commenc\w*|begin\w*)|\b(?:commencement of|start of) classes\b", q):
        events.append("Classes begin")
    if re.search(r"\blast instructional day\b", q):
        events.append("Last instructional day")
    if re.search(r"\bcourse reg(?:istration)?\b", q) and not re.search(r"\b(?:fine|deadline|portal|late|close\w*)\b", q):
        events.append("Course registration week")
    if re.search(r"\bresults?\b", q):
        if not term or EXAMS not in events or re.search(
            r"\b(?:admission|placement|entrance|selection|interview|election|recruitment|nptel|gate)\b", q
        ):
            return None
        events.append("Results")
    if not events or re.search(r"\b(?:mid[ -]?sem\w*|credits?|syllabus|venue|room|holiday|timetable|grade\w*|quiz\w*|hall|slot|subject|timings?)\b", q):
        return None
    cohort = re.search(r"\b(?:ug|dd|ug/dd)\s+(20\d\d)\s+batch\b", q)
    return Route("calendar", term, tuple(events), cohort[1] if cohort else "")


def matches(route, term, batches):
    if route.term and route.term != term:
        return False
    label = " ".join(batches or [])
    if route.cohort and "UG/DD" in label:
        if route.cohort == "returning":
            return "except" in label.lower()
        same = "UG/DD " + route.cohort in label
        return not same if "except" in label.lower() else same
    return True


def event_rows(text, event):
    pattern = EVENTS.get(event)
    if pattern is None:
        slot = event.removeprefix("Mid-semester exam slot ")
        if not re.fullmatch(r"[A-Z](?:/[A-Z])?", slot):
            return
        pattern = rf"Mid Semester Examination \((?:[A-Z]/)?{re.escape(slot)}(?:/[A-Z])?\)(?:/.*)?"
    for line in text.splitlines():
        if re.fullmatch(r"\d{4}-\d\d-\d\d \| [A-Za-z]{3} \| " + pattern, line):
            yield date.fromisoformat(line[:10]), line


def structured_hits(route, eligible, corpus):
    """Find boundary rows across the filtered index, including calendar overlaps."""
    selected = {}
    for cid in sorted(eligible):
        row = corpus[cid]
        doc = row["metadata"]
        key = doc["document_id"]
        if not key.startswith(route.kind + "-") or not matches(
            route, doc.get("academic_term"), doc.get("applicable_batches")
        ):
            continue
        if route.kind == "grading":
            selected[key] = cid
            continue
        for event in route.events:
            for day, _ in event_rows(row["embedding_text"], event):
                for pick in (min, max):
                    k = key, event, pick
                    selected[k] = pick(selected.get(k, (day, cid)), (day, cid))
    ids = dict.fromkeys(v if isinstance(v, str) else v[1] for v in selected.values())
    return [corpus[cid] | {"lexical_score": None, "rrf": None} for cid in ids]

