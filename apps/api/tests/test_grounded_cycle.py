"""Grounding regressions independent of the live provider."""
from types import SimpleNamespace

import pytest

from apps.api.app.answering.evidence import select_passages
from apps.api.app.answering.generation import GenerationError
from apps.api.app.answering.grounded import _calendar_supported, _check_values, _procedure_supported


def test_calendar_padding_does_not_relax_decimal_or_date_checks():
    _check_values("May 4 to 8", "May 04 to 08")
    for invented in ("May 9", "4.8", "4%"):
        with pytest.raises(GenerationError):
            _check_values(invented, "0.4%" if invented == "4%" else "May 04 to 08")


@pytest.mark.parametrize("claim, support", [
    ("Ask the faculty advisor for consent.", "The respective course faculty grants consent."),
    ("The Dean approves leave.", "Approval by competent authority is required."),
    ("Apply, then appeal to the warden.", "Hostel warden and Chief Warden directory"),
    ("The Robotics club is Mars Rover Society.", "CS Club and Mars Rover Society"),
])
def test_directory_does_not_authorize_inferences(claim, support):
    assert not _procedure_supported("", claim, support)


def test_faq_scope():
    def source(name):
        return SimpleNamespace(document=SimpleNamespace(document_id=name, curriculum_year=2025))
    admitted = {"S1": source("faq-2025"), "S2": source("registration")}
    passages = {"S1:1": "Who handles design electives?", "S1:2": "Credit limit",
                "S2:1": "Registration for design electives"}
    assert select_passages("Who handles design electives per the 2025 FAQ?", admitted, passages) == {
        "S1:1": passages["S1:1"]
    }


def test_event_and_procedure_checks():
    table = "2026-04-21 | Tue | Last Instructional Day\n2026-04-24 | Fri | End Semester Examination"
    assert not _calendar_supported("End semester exams start on 2026‑04‑21.", table)
    assert _calendar_supported("End semester exams start on 2026-04-24.", table)
    assert not _calendar_supported("End‑semester exams end Sept 26", "Sept 26 Mid Semester Examination")
    assert _calendar_supported("End semester exams", "End Semester Examination")
    assert _procedure_supported("", "Register to make up credits.", "Register for one more semester.")
    assert not _procedure_supported("", "For a makeup exam submit E6.", "Submit E6 for medical leave.")


def test_holiday_lookup_preserves_filtered_snapshot():
    from apps.api.app.retrieval.advanced import prioritize_sources
    def row(key, event):
        return dict(chunk_id=key, metadata=dict(document_id="calendar-test"), embedding_text=event)
    corpus = {"a": row("a", "Holiday"), "b": row("b", "Onam"), "c": row("c", "Onam")}
    hits = prioritize_sources("Do we have a holiday for Onam?", [corpus["a"]], ["a", "b"], corpus)
    assert [row["chunk_id"] for row in hits] == ["b", "a"]
