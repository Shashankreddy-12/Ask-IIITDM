from apps.api.app.answering.policy import _minor, policy_fallback, policy_lookup
import pytest
from apps.api.app.answering.grounded import Claim, _asserts_penalty, _verified_claim, _passages
from apps.api.app.policy import policy_clauses
from apps.api.tests.test_grounded_answer import (
    AnswerRequest, GenerationError, GroundedAnswerService, _StubRetriever, _doc, _est, _ev, _retrieval,
)


def test_recommendation_cannot_license_separate_outcome():
    assert _asserts_penalty("The committee will recommend a sanction and access will be denied.")
    assert not _asserts_penalty("The committee shall recommend a possible reduction.")


def test_wrapped_ordinance_preserves_conditions_and_exact_text():
    clause = "A candidate with a score\n\nof 7 or more may apply\n\nfor the award."
    text = clause + "\n\nR.4.5 A separate application is needed."
    ev = _ev(1, "a"*64, text, _doc("dd-ordinance", "DD", "ordinance"))
    assert list(_passages({"S1": ev}).values()) == [clause, "R.4.5 A separate application is needed."]


def test_workflow_groups_steps_without_crossing_headings():
    one = "WORKFLOW TO APPLY FOR LEAVE\n\n1. Fill form.\n\n2. Obtain signatures."
    two = "WORKFLOW TO APPLY FOR TRAVEL\n\n1. Request approval."
    ev = _ev(1, "a"*64, one + "\n\n" + two, _doc("rules", "Notice", "circular"))
    assert list(_passages({"S1": ev}).values()) == [one, two]


def test_lecture_and_total_must_share_scope_and_valid_sum():
    query = "Mechanical Engineering 2025 total credits and expert lectures?"
    count = "8 Expert lectures to be attended from Sem 2 to Sem 6"
    for total in [160, 161]:
        table = "Total | " + "20 | " * 8 + str(total) + " | 100"
        ev = _ev(1, "a"*64, count + "\n" + table, _doc("bt-me-2025", "ME", "curriculum"))
        answer = policy_lookup(query, {"S1": ev}, {"S1:1": count, "S1:2": table})
        if total == 160:
            assert answer[1] == {"S1": [count, table]}
        else:
            assert answer is None


def test_eligibility_uses_recipients_not_provider():
    table = """2. | VLSI System Design | ECE | CSE, ME | 4
4. | Design | SIDI | ECE | 3
Minor offered by Engg Depts: Enrollment requires no history of backlog and disciplinary actions."""
    for name in ("VLSI", "VLSI System Design"):
        assert "ECE offers the VLSI System Design minor for students in CSE, ME." in _minor(name, table)
    assert _minor("VLSI or Design", table) is None


def test_personal_credit_balance_is_not_a_source_for_rules():
    units = {"S1:1": "A minimum of 80 credits is required."}
    items = {"S1": _ev(1, "a"*64, units["S1:1"])}
    def check(text):
        return _verified_claim(Claim(text=text, refs=list(units)), units, "I earned 78 credits.", items)[0]
    assert check("With 78 credits, the minimum is 80 credits.") == "The minimum is 80 credits."
    for text in ["With 78 credits, the minimum is 78 credits.", "With 79 credits, the minimum is 80 credits.",
                 "With 78 credits after semester 6, the minimum is 80 credits."]:
        with pytest.raises(GenerationError, match="invalid grounded"):
            check(text)


def test_circular_year_only_omitted_for_exact_in_term_dates():
    doc = _doc("notice", "Notice", "circular", term="Jul-Nov 2027")
    text = "Apply September 3 – 6 by September 15. Also December 4."
    items = {"S1": _ev(1, "a"*64, text, doc)}
    def check(body):
        return _verified_claim(Claim(text=body, refs=["S1:1"]), {"S1:1": text}, "", items)[0]
    assert check("September 3–6, 2027, by September 15, 2027.") == "September 3–6, by September 15."
    for bad in ["December 4, 2027", "September 4, 2027", "September 15, 2028", "Pay 2027"]:
        with pytest.raises(GenerationError):
            check(bad)


def test_roman_semester_cannot_authorize_other_values():
    from apps.api.app.answering.grounded import _check_values
    rule = "CGPA of 8.0 in the VI and VII semesters."
    _check_values("6th and 7th semesters", rule)
    for text in ["6 credits", "8th semester", "7th semester and a fee of 7"]:
        with pytest.raises(GenerationError):
            _check_values(text, rule)


@pytest.mark.parametrize("amount, expected", [("17", "falls short"), ("20", "meets"), ("under 21", None)])
def test_progress_compares_only_exact_balances(amount, expected):
    clause = ("A B.Tech student should earn not less than 10 credits in the first semester and "
              "20 credits at the end of the second semester. Students may continue the studies.")
    result, _ = policy_lookup(f"B.Tech {amount} credits after two semesters?",
                              {"S1": _ev(1, "a"*64, clause)}, {"S1:1": clause})
    assert expected in result.answer if expected else "stated total" not in result.answer


def test_missing_backlog_clause_does_not_prove_eligibility():
    text = "What is Honors? CGPA of 9.0 and above at the end of 4 semesters can register for B.Tech (hons)."
    assert not policy_lookup("Honours after a backlog?", {"S1": _ev(1, "a"*64, text)}, {"S1:1": text})


def test_term_boundaries():
    text = "Medical leave should be applied within ten days from the last day of the leave period."
    items = [("S1", "attendance-jan-2026", text)]
    assert list(policy_clauses("Jan-May 2026 medical leave deadline", items))
    assert not list(policy_clauses("Jul-Nov 2026 medical leave deadline", items))


def test_partial_makeup_rule_does_not_decide_outcome():
    item = _ev(1, "a"*64, "R.18.1 Students may take the Examination only after absence.",
               _doc("btech-ordinance", "Regulations", "ordinance"))
    assert not policy_fallback("B.Tech makeup quiz and end semester?", {"S1": item})


def test_schema_failure_preserves_bounded_source():
    class Reject:
        provider = model = "stub"

        def generate(self, *args):
            raise GenerationError("provider_schema_rejected", "invalid response", 502)

    text = "9 Credits for the BTP can be earned through an Industry Internship in the final semester."
    item = _ev(1, "a"*64, text, _doc("bt-me-2025", "Mechanical", "curriculum", "B.Tech ME"))
    svc = GroundedAnswerService(_StubRetriever(_retrieval([item])), Reject(), estimator=_est)
    answer = svc.answer(AnswerRequest(query="ME 2025 BTP internship options?"))
    assert answer.generation_attempts == 1
    assert answer.citations[0].quotes == [text]

