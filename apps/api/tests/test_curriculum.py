"""Curriculum routes use the filtered structured snapshot, never a model completion."""
import json
from pathlib import Path

import pytest

from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.sections import curriculum_answer
from apps.api.app.retrieval.curriculum import curriculum_lookup, semester_tables
from apps.api.app.retrieval.sections import curriculum_scope
from apps.api.tests.test_grounded_answer import _doc, _ev
from apps.api.tests.test_sections import service

HEADER = "S.No | Course Code | Course Name | Category | L | T | P | C\n"
FIRST = "1 | 25AS1234 | Stellar Structure | PCC | 3 | 0 | 2 | 4"
SECOND = "2 | | Program Elective 1 | PEC | 3 | 0 | 0 | 3"


def row(i, text=HEADER + FIRST, doc="bt-ep-2025", sem=3):
    return dict(chunk_id=str(i) * 64, embedding_text=f"Semester {sem}\n{text}",
                metadata=dict(document_id=doc, document_type="curriculum"),
                provenance=dict(sources=[dict(page=i, segment=0, start=0)]))


def test_split_semester_is_cited_in_order_and_never_partially_rendered():
    rows = [row(2, SECOND), row(1)]
    query = "Show me third semester subjects for Engineering Physics 2025"
    lookup = curriculum_lookup(query, rows)
    doc = _doc("bt-ep-2025", "Physics", "curriculum")
    items = [_ev(i, r["chunk_id"], r["embedding_text"], doc, [i])
             for i, r in enumerate(reversed(rows), 1)]
    svc = service(items, [])
    svc.retriever.result.curriculum = lookup
    result = svc.answer(AnswerRequest(query=query))
    assert result.status == "answered" and result.generation_attempts == 0
    assert "1. Stellar Structure (25AS1234)\n2. Program Elective 1" in result.answer
    assert [c.pages for c in result.citations] == [[1], [2]]
    assert [c.quotes for c in result.citations] == [[item.embedding_text] for item in items]
    assert curriculum_answer(lookup, {"S1": items[0]})[0].status == "insufficient_evidence"


@pytest.mark.parametrize("query", [
    "Which semester covers the prerequisites for Stellar Structure?",
    "Can I transfer credits for Stellar Structure in semester 3?",
    "How many credits do I need to register for third semester courses?",
    "List subjects for sem 3 and sem 4 in EP",
    "Which semester is Stellar Structure and what are its credits?",
    "What are the courses in the 3rd semester for M.Tech EP?",
    "What are the latest courses in EP sem 3?",
    "What is the timetable for EP sem 3 courses?",
    "What semester is Stellar Structure Practice in?",
    "When are semester 3 exams for EP?",
    "Which semester is 25AS1234 in for CSE?",
    "List EP subjects for semester 3 in the 2020 curriculum",
])
def test_do_not_answer_with_an_unrelated_or_incomplete_table(query):
    assert curriculum_lookup(query, [row(1)]) is None


def test_version_ambiguity_and_exact_course_matching():
    rows = [row(1), row(2, doc="bt-ep-2020", sem=4), row(3, doc="bt-ep-2020",
            text=HEADER + FIRST.replace("Stellar Structure", "Stellar Structure Practice"))]
    assert curriculum_lookup("EP sem 3 courses", rows).clarification
    assert curriculum_lookup("Stellar Structure is in which semester?", rows).clarification
    assert curriculum_lookup("Which sem is Stellar Structure Practice in?", rows).chunks == ["3"*64]
    assert curriculum_lookup("Which sem is 25as1234 in for EP 2025?", rows).chunks == ["1"*64]
    assert curriculum_lookup("List semester 3 courses in EP", rows[:1]).chunks == ["1"*64]


@pytest.mark.parametrize("title", ["Mechanical Workshop", "Community Service Semester 1",
                                   "B.Tech. Research Project", "BT-SM-Fieldwork"])
def test_exact_title_takes_precedence_over_scope_keywords(title):
    rows = [row(1, HEADER + FIRST.replace("Stellar Structure", title))]
    lookup = curriculum_lookup(f"Which semester is {title} in for EP 2025?", rows)
    assert lookup.tables[0].courses[0].title == title


def test_merged_slots_overlap_and_summer_heading():
    options = "\n2 | AS1000 | Music | Any One | NC | 0 | 0 | 2 | 0\n| AS1002 | Art |"
    rows = [row(1, HEADER + FIRST + options), row(2, HEADER + FIRST),
            row(3, "Summer | | |"), row(4, HEADER + FIRST.replace("Structure", "Internship"))]
    table, = semester_tables(rows)
    assert [(c.slot, c.title) for c in table.courses] == [(1, "Stellar Structure"), (2, "Music"), (2, "Art")]
    assert table.chunks == ("1"*64,)


def test_missing_rows_or_header_do_not_form_a_semester():
    assert not list(semester_tables([row(1, FIRST)]))
    assert not list(semester_tables([row(1, HEADER + SECOND)]))


@pytest.mark.parametrize("cohort", ["2025 batch", "batch of 2024", "2021-cohort", "intake: 2023"])
def test_admission_year_never_selects_a_curriculum_or_calls_the_model(cohort):
    rows = [row(1), row(2, doc="bt-ep-2020")]
    for query in (f"List third semester courses for EP {cohort}",
                  f"Which sem is Stellar Structure in for Engineering Physics {cohort}?"):
        assert curriculum_scope(query) == ({"ep"}, set())
        lookup = curriculum_lookup(query, iter(rows))
        assert not lookup.chunks
        assert "2020 or 2025" in lookup.clarification
        svc = service([], [])
        svc.retriever.result.curriculum = lookup
        result = svc.answer(AnswerRequest(query=query))
        assert result.status == "needs_clarification"
        assert result.generation_attempts == 0 and not result.citations


def test_batch_and_explicit_curriculum_have_different_meanings():
    rows = [row(1), row(2, doc="bt-ep-2020")]
    query = "List semester 3 courses for EP 2024 batch under the 2020 curriculum"
    assert curriculum_scope(query) == ({"ep"}, {"2020"})
    assert curriculum_lookup(query, rows).tables[0].year == "2020"
    result = curriculum_lookup("EP sem 3 subjects for batch of 2020", rows[:1])
    assert "2025" in result.clarification and "2020" not in result.clarification
    assert curriculum_lookup("Which sem 3 courses can the 2025 batch drop for EP?", rows) is None
    assert curriculum_lookup("EP sem 3 courses for 2020 batch and 2025 batch", rows) is None


def test_all_indexed_semesters_when_local_snapshot_is_available():
    source = Path(__file__).resolve().parents[3] / "data/processed/chunks_structured.jsonl"
    if not source.exists():
        pytest.skip("Local structured index unavailable")
    rows = [dict(x, metadata=x["document"], provenance=x) for x in
            map(json.loads, source.read_text(encoding="utf8").splitlines())
            if x["document"]["document_type"] == "curriculum"]
    docs = {r["metadata"]["document_id"] for r in rows}
    tables = list(semester_tables(rows))
    assert {(f"bt-{t.branch}-{t.year}", t.number) for t in tables} == {
        (doc, number) for doc in docs for number in range(1, 9)}
    for table in tables:
        scope = f"{table.branch.upper()} {table.year}"
        lookup = curriculum_lookup(f"List sem {table.number} subjects for {scope}", rows)
        assert lookup.tables == (table,)
        clarification = curriculum_lookup(f"List sem {table.number} subjects for {scope} batch", rows)
        assert table.year in clarification.clarification and not clarification.tables
        assert all("Summer Internship" not in c.title for c in table.courses if table.year == "2025")
        assert {c.slot for c in table.courses} == set(range(1, table.courses[-1].slot + 1))
