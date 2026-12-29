"""Regression checks for isolated section mode. No provider or DB calls."""
from types import SimpleNamespace
import pytest
from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.grounded import GroundedTrace
from apps.api.app.answering.sections import SectionAnswerService, credit_conflict, _meaning_supported
from apps.api.app.retrieval.sections import expand_sections
from apps.api.tests.test_grounded_answer import _doc, _est, _ev, _retrieval, _StubGenerator, _StubRetriever


def service(items, claims):
    return SectionAnswerService(_StubRetriever(_retrieval(items)),
        _StubGenerator(dict(disposition="answer", missing=[], clarification_question="", claims=claims)),
        estimator=_est)


@pytest.mark.parametrize("source,correct,wrong", [
    ("Prior approval is a must for on-duty.", "Prior approval is required for on-duty leave.",
     "Prior approval is not required for on-duty leave."),
    ("Prior permission is not needed.", "No prior permission is necessary.", "Permission is mandatory."),
    ("Students may seek consent for extensions.", "Students can seek consent.", "Students must obtain consent."),
    ("No prior permission is needed for illness. For on-duty, prior approval is required.",
     "On-duty leave requires approval.", "On-duty leave is permitted without approval."),
    ("A maximum of 9 credits can be transferred from NPTEL.", "Up to 9 credits may be transferred.",
     "A maximum of 9 NPTEL courses can be completed."),
    ("Only 6 credits can be transferred.", "6 credits can be transferred.",
     "Students can complete at most 6 credits."),
    ("You may register for 3 courses.", "You can register for 3 courses.", "You can register for 3 credits."),
])
def test_relation_controls(source, correct, wrong):
    assert _meaning_supported(correct, source)
    assert not _meaning_supported(wrong, source)


def test_failed_relation_preserves_independent_fact():
    source = "Prior approval is mandatory. Students upload the form."
    svc = service([_ev(1, "a"*64, source)], [dict(text="Approval is optional.", refs=["S1"]),
                                           dict(text="Students upload the form.", refs=["S1"])])
    result = svc.answer(AnswerRequest(query="What is the procedure?"))
    assert "optional" not in result.answer and "upload" in result.answer


def test_reserve_secondary_topic_before_neighbors():
    def row(i):
        return dict(chunk_id=i, embedding_text="travel allowance" if i == 9 else "course enrollment",
                    metadata=dict(document_id="guide", document_type="faq"),
                    provenance=dict(pages=[1], section_path=["Rules"],
                                    sources=[dict(page=1, segment=i, start=0)]))
    corpus = {i: row(i) for i in range(10)}
    query = "When is enrollment and how much travel allowance is paid?"
    hits = expand_sections(query, list(corpus.values()), corpus, corpus)
    assert [r["chunk_id"] for r in hits[:4]] == [0, 1, 2, 9]


def test_step_neighbors_stay_in_the_filtered_document():
    def row(i, doc):
        return dict(chunk_id=i, metadata=dict(document_id=doc, document_type="circular"),
                    provenance=dict(pages=[3], section_path=["Review"],
                                    sources=[dict(page=3, segment=i, start=0)]))
    corpus = {i: row(i, "notice" if i < 4 else "other") for i in range(5)}
    rows = expand_sections("What are the steps?", [corpus[1]], [0, 1, 3, 4], corpus)
    assert {r["chunk_id"] for r in rows} == {0, 1, 3}


def test_local_conflict_preserves_both_exact_rows_but_never_compares_versions():
    doc = _doc("bt-me-2025", "ME", "curriculum")
    table = "Semester 4\nCourse | L | T | P | C\n2 | 25ME2111 | Fluid Mechanics | Core | 3 | 0 | 2 | 4"
    sheet = ("Course Code | 25ME2111 | Course Title | Fluid Mechanics |\n\n"
             "Department | Mechanical | Structure (LTPC) | L | T | P | C\n\n| | 2 | 0 | 2 | 3")
    items = [_ev(1, "1"*64, table, doc), _ev(2, "2"*64, sheet, doc)]
    svc = service(items, [])
    query = "How many credits is Fluid Mechanics?"
    answer = svc.answer(AnswerRequest(query=query))
    assert answer.status == "conflicting_evidence"
    assert "4 credits" in answer.answer and "3 credits" in answer.answer
    assert svc.generator.calls == 0 and len(answer.citations) == 2
    assert all(c.quotes[0] in item.embedding_text for c, item in zip(answer.citations, items))
    assert credit_conflict(query, {"S1": items[0], "S2": items[1].model_copy(update={"sha256":"f"*64})}) is None


@pytest.mark.parametrize("bad,ref", [
    ("An adviser must sign it.", "S8"),
    ("Submit within 22 days.", "S1"),
    ("The Dean must approve it.", "S1"),
    ("Use ABC (Academic Board Council).", "S1"),
])
def test_invalid_claim_does_not_erase_supported_sibling(bad, ref):
    rule = "Obtain the signature of the faculty advisor."
    item = _ev(1, "a"*64, rule)
    svc = service([item], [dict(text=rule, refs=["S1"]), dict(text=bad, refs=[ref])])
    trace = GroundedTrace()
    answer = svc.answer(AnswerRequest(query="Who signs the form?"), trace=trace)
    assert answer.status == "answered" and "faculty advisor" in answer.answer
    assert bad not in answer.answer and answer.citations[0].quotes == [rule]
    assert trace.checks[-1]["reason"] != "accepted"
    assert answer.strategy == "structured" and svc.generator.calls == 1


def test_current_applicability_is_not_inferred_from_old_rule():
    svc = service([_ev(1, "b"*64, "Apply before term.")], [])
    answer = svc.answer(AnswerRequest(query="Does that rule apply to me today?"))
    assert answer.status == "insufficient_evidence" and svc.generator.calls == 0


def test_dates_from_other_terms_never_enter_prompt():
    wrong = _doc("calendar-b", "Calendar B", "calendar", term="Aug-Dec 2025")
    right = _doc("calendar-a", "Calendar A", "calendar", term="Jan-May 2025")
    row = "2025-03-05 | Wed | Declaration of Mid Semester Exam Results"
    items = [_ev(1, "a"*64, "Mid semester results in October.", wrong),
             _ev(2, "b"*64, row, right)]
    trace = GroundedTrace()
    svc = service(items, [])
    svc.source_pages = {("calendar-a", 1): SimpleNamespace(
        sha256=items[1].sha256, status="ready", segments=[SimpleNamespace(text=row, ready=True)])}
    result = svc.answer(AnswerRequest(query="When are midsem results in Jan–May 2025?"), trace=trace)
    assert result.citations[0].document_id == "calendar-a"
    assert "5 March 2025" in result.answer and not svc.generator.calls
    assert all("October" not in m["content"] for m in trace.context.messages)
    both = AnswerRequest(query="Compare midsem results in Jan-May 2025 and Aug-Dec 2025.")
    svc.answer(both, trace=trace)
    assert len(trace.selected) == 2


def test_no_matching_term_abstains_locally():
    item = _ev(1, "a"*64, "Results in March.", _doc("notice", "Notice", "circular", term="Jan-May 2025"))
    svc = service([item], [])
    answer = svc.answer(AnswerRequest(query="Midsem results Aug-Dec 2026?"))
    assert answer.status == "insufficient_evidence" and svc.generator.calls == 0


@pytest.mark.parametrize("query, expected", [
    ("In Mechanical Engineering 2025 what semester is this course?", {"me-2025"}),
    ("Compare ME and Smart Manufacturing credits in 2025", {"me-2025", "sm-2025"}),
    ("Show me the 2020 and 2025 Mechanical Engineering curricula", {"me-2020", "me-2025"}),
    ("Compare CSE and CSE (AI) 2025", {"cse-2025", "cse-ai-2025"}),
    ("CSE-AI curriculum 2025", {"cse-ai-2025"}),
    ("Electronics and Communication Engineering in Jan-May 2026", {"ece-2020"}),
    ("Tell me about Engineering Physics in the 2026 batch", {"ep-2025"}),
    ("Show me the ECE 2025 curriculum", set()),
])
def test_hybrid_tail_obeys_curriculum_scope(query, expected):
    names = ["sm-2025", "me-2020", "me-2025", "ep-2025", "ece-2020", "cse-2025", "cse-ai-2025"]
    corpus = {name: dict(chunk_id=name, embedding_text="Shared course",
                         metadata=dict(document_id="bt-" + name, document_type="curriculum")) for name in names}
    rows = expand_sections(query, list(corpus.values()), corpus, corpus)
    assert {row["chunk_id"] for row in rows} == expected


def test_older_ai_specialization_survives_scope_check():
    doc = _doc("bt-cse-ai-2020", "CSE AI", "curriculum",
               "B.Tech in Computer Science and Engineering with specialization in Artificial Intelligence")
    svc = service([_ev(1, "a"*64, "Core course", doc)], [dict(text="Core course.", refs=["S1"])])
    assert svc.answer(AnswerRequest(query="Is this a core course in CSE-AI?")).status == "answered"


@pytest.mark.parametrize("text,verified,expected", [
    ("The 2023 Freshers' Handbook lists a gym.", True, "answered"),
    ("According to the 2023 handbook, there is a gym.", True, "answered"),
    ("The 2023 handbook lists a gym.", False, "insufficient_evidence"),
    ("The 2022 handbook lists a gym.", True, "insufficient_evidence"),
    ("The 2023 handbook says the gym opened in 2023.", True, "insufficient_evidence"),
    ("The 2023 handbook lists 50 courts.", True, "insufficient_evidence"),
    ("There are 2023 handbook copies.", True, "insufficient_evidence"),
])
def test_edition_is_not_a_numeric_fact(text, verified, expected):
    doc = _doc("guide", "Handbook", "handbook", None, status="verified" if verified else "partial")
    doc = doc.model_copy(update={"version_label": "2023", "curriculum_year": None})
    svc = service([_ev(1, "b"*64, "Campus facilities include a gym.", doc)], [dict(text=text, refs=["S1"])])
    result = svc.answer(AnswerRequest(query="Which facilities are listed in the handbook?"))
    assert result.status == expected


def test_mixed_handbook_editions_do_not_support_a_year():
    docs = [_doc("guide-" + year, "Handbook", "handbook", None).model_copy(
        update={"version_label": year, "curriculum_year": None}) for year in ("2022", "2023")]
    items = [_ev(i, str(i)*64, "Library", doc) for i, doc in enumerate(docs, 1)]
    svc = service(items, [dict(text="The 2023 handbook lists a library.", refs=["S1", "S2"])])
    assert svc.answer(AnswerRequest(query="Which facilities are listed?")).status == "insufficient_evidence"


def test_partial_facility_answer_preserves_live_limit():
    svc = service([_ev(1, "a"*64, "The gym is on campus.")],
                  [dict(text="The gym is on campus.", refs=["S1"])])
    svc.generator.payload["missing"] = ["other"]
    result = svc.answer(AnswerRequest(query="Where is the gym? Is it available tomorrow?"))
    assert "gym is on campus" in result.answer and "can't check live" in result.answer


@pytest.mark.parametrize("query,excluded,gap", [
    ("Where is the gym, and is it booked tonight?", "booked", "live availability"),
    ("Is a court free tomorrow? Where is the gym?", "tomorrow", "live availability"),
    ("Where is the gym and has my refund been processed?", "refund", "portal"),
])
def test_separate_unverifiable_part_before_generation(query, excluded, gap):
    svc = service([_ev(1, "a"*64, "The gym is in Block B.")], [dict(text="Block B.", refs=["S1"])])
    trace = GroundedTrace()
    result = svc.answer(AnswerRequest(query=query), trace=trace)
    assert result.status == "answered" and len(result.citations) == 1 and svc.generator.calls == 1
    assert "Block B" in result.answer and gap in result.answer
    assert excluded not in trace.context.messages[-1]["content"]


def test_pure_availability_request_stays_local():
    svc = service([_ev(1, "a"*64, "Courts on campus.")], [])
    result = svc.answer(AnswerRequest(query="Are any courts available tonight?"))
    assert result.status == "insufficient_evidence" and "live availability" in result.answer
    assert not svc.generator.calls


GROUPS = ("For 2nd semester students only the following courses are open. No other choices.\n"
          "(a) DS2000 Circuits.\nFor 4th and 6th Semester students the following courses are open.\n"
          "(a) EC4000 Systems.\n(b) EC4001 Signals.")


def test_course_headings_follow_cited_source_when_order_is_reversed():
    svc = service([_ev(1, "a"*64, GROUPS)], [
        dict(text="EC4001 Signals.", refs=["S1"]), dict(text="DS2000 Circuits.", refs=["S1"])])
    result = svc.answer(AnswerRequest(query="What courses are available by semester?"))
    assert "Semesters 4 and 6 — EC4001" in result.answer and "Semester 2 — DS2000" in result.answer
    assert result.citations[0].quotes == [GROUPS]


@pytest.mark.parametrize("bad", ["DS2000 in semester 4.", "Semester 2 and 6 offer EC4000.",
                                 "Only the 4th semester offers EC4001.", "EC4000 and DS2000."])
def test_mixed_or_swapped_course_labels_fail_without_hiding_verified_course(bad):
    svc = service([_ev(1, "a"*64, GROUPS)], [
        dict(text=bad, refs=["S1"]), dict(text="EC4001 in semesters 4 and 6.", refs=["S1"])])
    result = svc.answer(AnswerRequest(query="Which semester offers each course?"))
    assert bad not in result.answer and "EC4001 in semesters 4 and 6" in result.answer
    assert "remaining details" in result.answer


@pytest.mark.parametrize("query", ["Has my application been approved?", "Did my fee payment clear today?",
                                  "Can you check my refund status?"])
def test_private_status_is_local(query):
    svc = service([_ev(1, "a"*64, "Payment procedure")], [])
    result = svc.answer(AnswerRequest(query=query))
    assert not svc.generator.calls and result.status == "insufficient_evidence"
    assert "portal" in result.answer and "ordinance" not in result.answer


def test_portal_instructions_are_not_a_status_check():
    svc = service([_ev(1, "a"*64, "Use the portal.")], [dict(text="Use the portal.", refs=["S1"])])
    result = svc.answer(AnswerRequest(query="How do I check my application status?"))
    assert result.status == "answered"


def test_calendar_gap_names_requested_term_without_inventing_a_date():
    doc = _doc("old", "Calendar", "calendar", term="Jan-May 2025")
    svc = service([_ev(1, "a"*64, "Classes begin on 3 January.", doc)], [])
    result = svc.answer(AnswerRequest(query="When do classes begin in Jan-May 2027?"))
    assert result.status == "insufficient_evidence" and not svc.generator.calls
    assert "Jan-May 2027" in result.answer and "3 January" not in result.answer


def test_filter_wrong_term_before_truncation_and_keep_explicit_comparisons():
    def row(i, term):
        return dict(chunk_id=i, metadata=dict(document_id=f"notice-{i}", document_type="circular",
                                              academic_term=term),
                    provenance=dict(pages=[1], section_path=[], sources=[dict(page=1, segment=i, start=0)]))
    corpus = {i: row(i, "Jan-May 2024" if i < 10 else "Jul-Nov 2024") for i in range(11)}
    hits = list(corpus.values())
    assert expand_sections("Leave in July-November 2024?", hits, corpus, corpus) == [corpus[10]]
    both = expand_sections("Compare Jan-May 2024 with Jul-Nov 2024", hits, corpus, corpus)
    assert len(both) == len(hits)


def test_general_results_row_cannot_support_midterm_results():
    doc = _doc("calendar-a", "Calendar", "calendar")
    item = _ev(1, "a"*64, "2025-05-21 | Wed | Declaration of Results", doc)
    svc = service([item], [dict(text="Midsem results are declared on 21 May 2025.", refs=["S1"])])
    trace = GroundedTrace()
    result = svc.answer(AnswerRequest(query="When do we get our midsem results?"), trace=trace)
    assert result.status == "insufficient_evidence"
    assert trace.checks[0]["reason"] == "calendar_event_mismatch"

