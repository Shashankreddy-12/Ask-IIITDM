"""Structured semantic review. Unknown dimensions remain unscored."""

from collections import Counter
from typing import Literal

from pydantic import Field

from apps.api.app.answering.validation import INLINE_ID, resolve_citations
from .dataset import Case, LabelModel
from .metrics import average


class ClaimReview(LabelModel):
    claim: str = Field(min_length=1)
    supported_by_admitted_evidence: bool | None
    citations: dict[str, bool | None]


class Judgment(LabelModel):
    reviewer: str = Field(min_length=1)
    method: Literal["human", "judge"] = "human"
    factual_correctness: Literal["incorrect", "partial", "correct"] | None = None
    addressed_fact_ids: list[str] | None = None
    claims: list[ClaimReview] | None = None
    claims_complete: bool = False
    abstention_appropriate: bool | None = None
    notes: str = ""


def review_key(row: dict) -> str:
    return row["id"] + ("@oracle" if row["oracle"] else "")


def historical_citations(ids, admitted):
    """Rebuild the original citation metadata only for offline archive checks."""
    citations = resolve_citations(ids, admitted)
    for citation, key in zip(citations, ids, strict=True):
        item = admitted[key]
        note = item.document.verification_notes
        citation.warnings = list(dict.fromkeys(item.warnings + ([note] if note else [])))
        citation.limitation_ids = item.limitation_ids
    return citations


def citation_identity(result, admitted, *, historical=False) -> dict:
    ids = [citation.evidence_id for citation in result.citations]
    inline = list(dict.fromkeys(INLINE_ID.findall(result.answer)))
    valid = ids == inline and all(key in admitted for key in ids)
    if valid:
        resolver = historical_citations if historical else resolve_citations
        valid = result.citations == resolver(ids, admitted)
    return {"valid": valid, "count": len(ids), "ids": ids}


def review_case(case: Case, row: dict, judgment: Judgment | None) -> dict:
    base = {"correctness": None, "completeness": None, "faithfulness": None,
            "citation_support": None, "abstention_appropriate": None, "human_review": False,
            "review_status": "not_submitted", "claims_complete": False, "applicable": [],
            "facts_total": 0, "facts_assessed": 0, "facts_addressed": 0,
            "claims_listed": 0, "faithfulness_claims_scored": 0, "claims_supported": 0,
            "citation_links_listed": 0, "citation_links_scored": 0, "citation_links_supported": 0,
            "returned_citations_unmapped": 0}
    if row.get("error"):
        return base | {"outcome": row["error"]["stage"] + "_failure"}
    answer = row.get("answer")
    if answer is None:
        return base | {"outcome": "generation_not_run"}
    status = answer["status"]
    outcome = {"answered": "answered_unreviewed", "conflicting_evidence": "conflicting_evidence",
               "needs_clarification": "clarification", "insufficient_evidence": "abstained_unreviewed"}[status]
    facts = {fact.id for fact in case.facts}
    ids = set(row["citation_identity"].get("ids", ()))
    substantive = status in ("answered", "conflicting_evidence")
    applicable = (["correctness", "faithfulness"] if substantive else [])
    if facts:
        applicable.append("completeness")
    if ids:
        applicable.append("citation_support")
    if status != "answered" or "answer" not in case.expected_behavior:
        applicable.append("abstention_appropriate")
    base.update(applicable=applicable, facts_total=len(facts), returned_citations_unmapped=len(ids))
    if judgment is None or judgment.method != "human":
        return base | {"outcome": outcome}

    completeness = None
    addressed = set()
    if judgment.addressed_fact_ids is not None:
        addressed = set(judgment.addressed_fact_ids)
        if not addressed <= facts or len(addressed) != len(judgment.addressed_fact_ids):
            raise ValueError(f"Unknown or repeated fact in review of {case.id}.")
        if facts:
            completeness = len(addressed) / len(facts)
    claims = judgment.claims or []
    if any(not set(claim.citations) <= ids for claim in claims):
        raise ValueError(f"Review references unknown citations for {case.id}.")
    if judgment.claims_complete and judgment.claims is None:
        raise ValueError(f"A complete claim inventory requires a list in {case.id}.")
    if claims and "faithfulness" not in applicable:
        applicable.append("faithfulness")
    links = [value for claim in claims for value in claim.citations.values()]
    mapped = {key for claim in claims for key in claim.citations}
    faithfulness = average(claim.supported_by_admitted_evidence for claim in claims)
    citation_support = average(links)
    if status == "answered" and judgment.factual_correctness is not None:
        if judgment.factual_correctness == "incorrect":
            outcome = "incorrectly_answered"
        elif judgment.factual_correctness == "correct" and completeness == 1.0:
            outcome = "fully_answered"
        elif judgment.factual_correctness == "partial" or completeness is not None and 0 < completeness < 1:
            outcome = "partially_answered"
        else:
            outcome = "answered_reviewed"
    if status == "insufficient_evidence" and judgment.abstention_appropriate is not None:
        outcome = "appropriately_abstained" if judgment.abstention_appropriate else "incorrectly_abstained"
    scores = {"correctness": judgment.factual_correctness, "completeness": completeness,
              "faithfulness": faithfulness["mean"], "citation_support": citation_support["mean"],
              "abstention_appropriate": judgment.abstention_appropriate}
    assessed = any(value is not None for value in scores.values())
    complete = all(scores[key] is not None for key in applicable
                   if key not in {"faithfulness", "citation_support"}) and (
        "faithfulness" not in applicable or judgment.claims_complete and faithfulness["n"] == len(claims)
    ) and ("citation_support" not in applicable or judgment.claims_complete and mapped == ids
           and citation_support["n"] == len(links))
    review_status = ("submitted_unassessed" if not assessed else
                     "fully_assessed" if complete else "partially_assessed")
    return base | scores | {
        "outcome": outcome, "human_review": assessed, "review_status": review_status,
        "claims_complete": judgment.claims_complete,
        "facts_assessed": len(facts) if completeness is not None else 0, "facts_addressed": len(addressed),
        "claims_listed": len(claims), "faithfulness_claims_scored": faithfulness["n"],
        "claims_supported": sum(claim.supported_by_admitted_evidence is True for claim in claims),
        "citation_links_listed": len(links), "citation_links_scored": citation_support["n"],
        "citation_links_supported": sum(value is True for value in links),
        "returned_citations_unmapped": len(ids - mapped),
    }


def review_denominators(reviews: list[dict]) -> dict:
    totals = Counter()
    for row in reviews:
        totals.update({key: row[key] for key in (
            "facts_total", "facts_assessed", "facts_addressed", "claims_listed",
            "faithfulness_claims_scored", "claims_supported", "citation_links_listed",
            "citation_links_scored", "citation_links_supported", "returned_citations_unmapped",
        )})
    dimensions = {}
    for dimension in ("correctness", "completeness", "faithfulness", "citation_support", "abstention_appropriate"):
        applicable = [row for row in reviews if dimension in row["applicable"] or row[dimension] is not None]
        assessed = sum(row[dimension] is not None for row in applicable)
        dimensions[dimension] = {"applicable_cases": len(applicable), "assessed_cases": assessed,
                                 "unassessed_cases": len(applicable) - assessed}
    return dict(totals) | {
        "facts_unassessed": totals["facts_total"] - totals["facts_assessed"],
        "listed_claims_unjudged": totals["claims_listed"] - totals["faithfulness_claims_scored"],
        "listed_citation_links_unjudged": totals["citation_links_listed"] - totals["citation_links_scored"],
        "incomplete_claim_inventories": sum("faithfulness" in row["applicable"] and
                                             not row["claims_complete"] for row in reviews),
        "dimensions": dimensions,
    }


def summarize_answers(rows: list[dict], reviews: list[dict]) -> dict:
    completed = [row for row in rows if row.get("answer") is not None]
    answered = [review for row, review in zip(rows, reviews, strict=True)
                if (row.get("answer") or {}).get("status") == "answered"]
    citation_rows = [row["citation_identity"] for row in completed if row["citation_identity"]["count"]]
    return {
        "attempted_cases": sum(bool(row.get("answer") or row.get("error")) for row in rows),
        "successful_responses": len(completed),
        "answer_coverage": {"answered": len(answered), "successful_responses": len(completed),
                            "cases": len(rows), "rate": len(answered) / len(completed) if completed else None,
                            "rate_over_cases": len(answered) / len(rows) if rows else None},
        "answers_judged_for_correctness": sum(row["correctness"] is not None for row in answered),
        "correctness_among_answered": average(
            row["correctness"] == "correct" if row["correctness"] is not None else None for row in answered),
        "citation_identity": {"valid_responses": sum(row["valid"] for row in citation_rows),
                              "responses_with_citations": len(citation_rows),
                              "references": sum(row["count"] for row in citation_rows)},
        "completeness": average(row["completeness"] for row in reviews),
        "faithfulness": average(row["faithfulness"] for row in reviews),
        "citation_support": average(row["citation_support"] for row in reviews),
        "abstention_appropriateness": average(row["abstention_appropriate"] for row in reviews),
        "human_reviewed": sum(row["human_review"] for row in reviews),
        "human_submitted": sum(row["review_status"] != "not_submitted" for row in reviews),
        "human_partially_assessed": sum(row["review_status"] == "partially_assessed" for row in reviews),
        "human_fully_assessed": sum(row["review_status"] == "fully_assessed" for row in reviews),
        "human_submitted_unassessed": sum(row["review_status"] == "submitted_unassessed" for row in reviews),
        "review_denominators": review_denominators(reviews),
        "outcomes": dict(Counter(row["outcome"] for row in reviews)),
    }
