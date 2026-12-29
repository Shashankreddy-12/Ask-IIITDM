"""Local answers with exact excerpts from admitted academic sources."""
from decimal import Decimal
import re

from ..structured import EXAMS, event_rows, matches
from .coverage import Decision


def _clarify(question):
    return Decision("needs_clarification", question), {}


def _calendar(route, admitted, pages):
    lines, quotes = [], {}
    groups = {}
    for sid, item in admitted.items():
        doc = item.document
        if doc.document_type == "calendar" and matches(route, doc.academic_term, doc.applicable_batches):
            groups.setdefault(doc.document_id, []).append((sid, item))
    for key, items in groups.items():
        item = items[0][1]
        # The current academic calendars are single-page tables. Verify extrema
        # on the entire receipt-matched page, never on a truncated chunk.
        page = (pages or {}).get((key, 1))
        if not page or page.status != "ready" or page.sha256 != item.sha256 or (key, 2) in pages:
            continue
        if not all(s.ready for s in page.segments):
            continue
        full = "\n".join(s.text for s in page.segments)
        facts = []
        for event in route.events:
            rows = sorted(set(event_rows(full, event)))
            if not rows or (event != EXAMS and len(rows) != 1):
                continue
            endpoints = [rows[0]] if len(rows) == 1 else [rows[0], rows[-1]]
            refs = {}
            for day, row in endpoints:
                sid = next((sid for sid, e in items if row in e.embedding_text.splitlines()), None)
                if not sid:
                    break
                refs.setdefault(sid, []).append(row)
            else:
                for sid, excerpts in refs.items():
                    quotes.setdefault(sid, []).extend(excerpts)
                dates = " to ".join(f"{day.day} {day:%B %Y}" for day, _ in endpoints)
                facts.append(f"{event}: {dates} " + " ".join(f"[{sid}]" for sid in refs))
        if facts:
            missing = [event for event in route.events if not any(f.startswith(event + ":") for f in facts)]
            if missing:
                facts.append("I couldn't verify " + ", ".join(missing) + " in this calendar.")
            doc = item.document
            scope = ", ".join([doc.academic_term, *(doc.applicable_batches or [])])
            lines.append(scope + "\n" + "\n".join(facts))
    if not lines:
        return Decision("insufficient_evidence", "I couldn't verify that event in the requested academic calendar."), {}
    if len(lines) > 1:
        lines.append("Which batch are you in?")
    return Decision("answered", "\n\n".join(lines), tuple(quotes)), quotes


_SCORE = r"(?<![\d.+-])(\d{1,3}(?:\.\d{1,3})?)\s*/\s*(\d{1,3})(?!\d|\.\d)"


def _score(query, label):
    # Bind the numerator to a labelled exam. CE marks and overall totals
    # cannot become exam marks just because their maximum is the same.
    before = rf"{_SCORE}\s+(?:in|on|for)\s+(?:the\s+)?{label}\b"
    after = rf"\b{label}\b(?:\s+exam(?:ination)?)?\s*(?:marks?|score)?\s*(?:is|was|=|:)?\s*{_SCORE}"
    scores = re.findall(before, query) + re.findall(after, query)
    if len(scores) == 1:
        value, maximum = map(Decimal, scores[0])
        if 0 <= value <= maximum and maximum > 0:
            return value, maximum


def _grading(query, route, admitted):
    mid = _score(query, r"(?:mid[ -]?sem(?:ester)?|mse)")
    end = _score(query, r"(?:end[ -]?sem(?:ester)?|ese)")
    if not mid and not end:
        return _clarify("What were your mid-sem and end-sem marks, including the maximum for each exam?")
    if not mid or not end:
        exam = "mid-sem" if not mid else "end-sem"
        return _clarify(f"What was your {exam} score and the maximum for that exam?")
    rules = []
    for sid, item in admitted.items():
        doc = item.document
        if not doc.document_id.startswith("grading-") or not matches(route, doc.academic_term, None):
            continue
        text = re.sub(r"-\s+", "-", " ".join(item.embedding_text.lower().split()))
        weights = re.search(r"(\d+)% weightage each in continuous evaluation .*?mid-semester examination .*?and (\d+)% weightage for end-semester", text)
        threshold = re.search(r"minimum of (\d+)% marks in mid-semester and end-semester examinations put together", text)
        if weights and threshold:
            rules.append((doc.academic_term, sid, tuple(map(Decimal, (*weights.groups(), threshold[1])))))
    if not rules:
        return Decision("insufficient_evidence", "I couldn't verify a combined exam minimum for that term."), {}
    if len({v for _, _, v in rules}) > 1:
        return _clarify("Which academic term applies? The grading notices give different rules.")
    mw, ew, cutoff = rules[0][2]
    if (mid[1], end[1]) != (mw, ew):
        return _clarify(f"The notice uses weighted marks out of {mw} for mid-sem and {ew} for end-sem. What are your scores on those scales?")
    earned, maximum = mid[0] + end[0], mw + ew
    minimum = maximum * cutoff / 100
    conclusion = "meets" if earned >= minimum else "falls below"
    citations = {sid: [admitted[sid].embedding_text] for _, sid, _ in rules}
    sources = ", ".join(f"{term} [{sid}]" for term, sid, _ in rules)
    answer = (f"Your combined exam score is {mid[0]} + {end[0]} = {earned}/{maximum} "
              f"({earned * 100 / maximum:.2f}%). This {conclusion} the {cutoff}% minimum "
              f"({minimum}/{maximum}) for the standard assessment scheme in {sources}. "
              "Continuous evaluation does not count toward this minimum. This check alone does not determine your final grade.")
    if not route.term:
        answer += " Which term applies to you?"
    return Decision("answered", answer, tuple(citations)), citations


def structured_answer(query, route, admitted, pages):
    if route.kind == "calendar":
        if not route.term:
            return _clarify("Which academic term and batch should I check in the calendar?")
        return _calendar(route, admitted, pages)
    if not route.term and re.search(r"\b20\d\d\b", query):
        return _clarify("Which academic term and grading notice apply to those marks?")
    return _grading(query.casefold().replace("‑", "-"), route, admitted)

