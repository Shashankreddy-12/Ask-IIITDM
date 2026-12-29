"""Offline routing tests for academic calendars, marks and split curriculum tables."""
from types import SimpleNamespace as NS

import pytest

from apps.api.app.answering.structured import structured_answer
from apps.api.app.retrieval.course_tables import course_scope, verified_rows
from apps.api.app.structured import route_for, structured_hits

RULE = ("25% weightage each in Continuous Evaluation (CED) and Mid-Semester Examination (MSE), "
        "and 50% weightage for End-Semester Examination. Students should secure a minimum of "
        "20% marks in mid-semester and end-semester examinations put together.")
DATES = ("2026-04-24 | Fri | Last Instructional Day\n"
         "2026-04-27 | Mon | End Semester Examination (A)\n"
         "2026-05-07 | Thu | End Semester Examination (H)")


def item(doc_id, text, term="Jan-May 2026"):
    doc = NS(document_id=doc_id, academic_term=term, document_type=doc_id.split("-")[0],
             applicable_batches=None)
    return NS(document=doc, embedding_text=text, sha256="abc",
              sources=[NS(page=1, segment=0, start=0, end=len(text))])


def page(text):
    return NS(status="ready", sha256="abc", segments=[NS(text=text, kind="table", ready=True)])


@pytest.mark.parametrize("scores, expected", [
    ("mid-sem 5/25 and end-sem 10/50", "meets"),
    ("5/25 in mid sem, 9/50 in end sem", "falls below"),
    ("MSE: 5.5/25, ESE: 9.49/50", "falls below"),
    ("MSE: 5.5/25, ESE: 9.5/50", "meets"),
    ("MSE: 27/25, ESE: 2/50", "clarification"),
    ("MSE: 7/30, ESE: 5/50", "clarification"),
    ("MSE: 7/2500, ESE: 5/50", "clarification"),
    ("MSE: 4/25, MSE: 6/25, ESE: 6/50", "clarification"),
    ("mid-sem 5/25", "clarification"),
])
def test_exam_minimum(scores, expected):
    q = "Jan-May 2026 theory, 25/25 in CE, " + scores
    answer, refs = structured_answer(q, route_for(q), {"S1": item("grading-one", RULE)}, {})
    if expected == "clarification":
        assert answer.status == "needs_clarification" and not refs
    else:
        assert expected in answer.answer and refs == {"S1": [RULE]}


@pytest.mark.parametrize("scores,missing,known", [
    ("I got 11/25 in the mid-sem", "end-sem", "mid-sem"),
    ("end-sem 23/50", "mid-sem", "end-sem"),
    ("MSE 28/25, ESE 17/50", "mid-sem", "end-sem"),
])
def test_only_ask_for_unusable_score(scores, missing, known):
    answer, quotes = structured_answer(scores, route_for(scores), {}, {})
    assert answer.status == "needs_clarification" and not quotes
    assert missing in answer.answer and known not in answer.answer


def test_rules_do_not_cross_terms():
    q = "MSE 6/25 ESE 7/50"
    evidence = {"S1": item("grading-one", RULE), "S2": item("grading-two", RULE.replace("20%", "30%"), "Jul-Nov 2025")}
    assert structured_answer(q, route_for(q), evidence, {})[0].status == "needs_clarification"
    assert structured_answer(q, route_for("Jan-May 2027 " + q), evidence, {})[0].status == "insufficient_evidence"
    evidence["S2"].document.academic_term = "Jan-May 2026"
    assert structured_answer(q, route_for(q), evidence, {})[0].status == "needs_clarification"


def test_calendar_bounds_require_full_page_and_admitted_rows():
    q = "When do end sems start in Jan-May 2026?"
    route = route_for(q)
    doc = "calendar-one"
    pages = {(doc, 1): page(DATES)}
    parts = DATES.splitlines()
    evidence = {"S1": item(doc, parts[-1])}
    assert structured_answer(q, route, evidence, pages)[0].status == "insufficient_evidence"
    evidence["S2"] = item(doc, parts[1])
    answer, refs = structured_answer(q, route, evidence, pages)
    assert "27 April 2026 to 7 May 2026" in answer.answer
    assert refs == {"S2": [parts[1]], "S1": [parts[2]]}
    pages[doc, 1].sha256 = "old"
    assert not structured_answer(q, route, evidence, pages)[1]


def test_calendar_filter_and_overlap():
    q = "When do classes begin in Aug-Dec 2026 for UG/DD 2026 batch?"
    rows = {k: dict(chunk_id=k, metadata=dict(document_id="calendar-"+k, academic_term="Aug-Dec 2026",
            applicable_batches=[label]), embedding_text="2026-08-12 | Wed | Commencement of Classes")
            for k, label in [("a", "UG/DD 2026"), ("b", "All except UG/DD 2026"), ("c", "UG/DD 2026")]}
    assert [r["chunk_id"] for r in structured_hits(route_for(q), ["a","b"], rows)] == ["a"]


@pytest.mark.parametrize("slot", ["C", "D", "C/D"])
def test_midterm_slot_and_results_are_separate_rows(slot):
    exam = "2026-02-12 | Thu | Mid Semester Examination (C/D)/ Festival"
    mid = "2026-03-06 | Fri | Declaration of Mid Semester Exam Results"
    final = "2026-05-19 | Tue | Declaration of Results"
    route = route_for(f"Jan-May 2026: what day is my midsem slot {slot} and when are results?")
    pages = {("calendar-a", 1): page("\n".join([exam, mid, final]))}
    evidence = {"S1": item("calendar-a", exam), "S2": item("calendar-a", final)}
    partial, _ = structured_answer("", route, evidence, pages)
    assert "12 February" in partial.answer and "couldn't verify" in partial.answer and "19 May" not in partial.answer
    evidence["S3"] = item("calendar-a", mid)
    answer, refs = structured_answer("", route, evidence, pages)
    assert "6 March" in answer.answer and refs == {"S1": [exam], "S3": [mid]}


def test_midterm_result_lookup_respects_calendar_batches():
    rows = {key: dict(chunk_id=key, metadata=dict(document_id="calendar-"+key, academic_term="Aug-Dec 2027",
            applicable_batches=[label]), embedding_text="2027-10-05 | Tue | Declaration of Mid Semester Exam Results")
            for key,label in [("new", "UG/DD 2027"), ("other", "All except UG/DD 2027")]}
    for cohort, expected in [("returning", "other"), ("UG/DD 2027 batch", "new")]:
        route = route_for(f"When are the Aug-Dec 2027 mid-sem results for {cohort} students?")
        assert [r["chunk_id"] for r in structured_hits(route, rows, rows)] == [expected]


def test_calendar_results_need_separate_boundary_and_exact_term():
    query = "When are end semester exams and results in Jan-May 2026?"
    result_row = "2026-05-29 | Fri | Declaration of Results"
    full = DATES + "\n2026-03-20 | Fri | Declaration of Mid Semester Exam Results\n" + result_row
    pages = {("calendar-a", 1): page(full)}
    evidence = {"S1": item("calendar-a", DATES)}
    answer, _ = structured_answer(query, route_for(query), evidence, pages)
    assert "27 April" in answer.answer and "couldn't verify Results" in answer.answer
    evidence["S2"] = item("calendar-a", result_row)
    answer, refs = structured_answer(query, route_for(query), evidence, pages)
    assert "29 May" in answer.answer and refs["S2"] == [result_row]
    assert route_for("When are end semester exam results?") is None
    assert route_for("Jan-May 2026 end semester exams and placement results dates?") is None


@pytest.mark.parametrize("q", ["When is my make-up end semester exam?", "What is the end sem attendance rule?",
                               "When are mid-sem results?", "SIDI mid-sem 5/25 end-sem 9/50",
                               "What is the penalty for a late course registration fee?"])
def test_policy_questions_use_grounded_path(q):
    assert route_for(q) is None


def test_split_table_needs_exact_span():
    q = "ECE 2025 semester for Analog Systems?"
    row = "1 | EC2000 | Analog Systems | PCC | 2 | 1 | 0 | 3"
    table = "Semester 3\nNo | Code | Name | Category | L | T | P | C\n" + row
    evidence = item("bt-ece-2025", row)
    pages = {("bt-ece-2025", 1): page(table)}
    assert not list(verified_rows(q, evidence, course_scope(q), pages))
    evidence.sources[0].start = table.index(row)
    evidence.sources[0].end = len(table)
    assert list(verified_rows(q, evidence, course_scope(q), pages)) == [
        ("Semester 3", "EC2000", "Analog Systems", "3", row)]

