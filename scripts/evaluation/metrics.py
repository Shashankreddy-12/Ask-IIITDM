"""Evidence scores use physical source offsets shared across chunking strategies."""

from collections import Counter
from statistics import mean
from typing import Literal, Sequence

from scripts.preprocessing.models import Chunk
from scripts.retrieval_diagnostics import KS
from .dataset import Case, EvidenceAnchor, EvidenceUnit

Mode = Literal["strict", "collective"]
Relevance = Literal["relevant", "irrelevant"]


def intervals(chunk: Chunk, anchor: EvidenceAnchor) -> list[tuple[int, int]]:
    if chunk.document.document_id != anchor.document_id:
        return []
    return [(span.start, span.end) for span in chunk.sources
            if (span.page, span.segment) == (anchor.page, anchor.segment)
            and span.start < anchor.end and anchor.start < span.end]


def covers_anchor(chunks: Sequence[Chunk], anchor: EvidenceAnchor, mode: Mode) -> bool:
    spans = [span for chunk in chunks for span in intervals(chunk, anchor)]
    if mode == "strict":
        return any(start <= anchor.start and anchor.end <= end for start, end in spans)
    cursor = anchor.start
    for start, end in sorted(spans):
        if start > cursor:
            break
        cursor = max(cursor, end)
        if cursor >= anchor.end:
            return True
    return False


def covered_units(chunks: Sequence[Chunk], units: list[EvidenceUnit], mode: Mode) -> set[str]:
    if mode == "strict":
        return {unit.id for unit in units if any(
            all(covers_anchor((chunk,), anchor, mode) for anchor in option)
            for option in unit.alternatives for chunk in chunks
        )}
    return {unit.id for unit in units if any(
        all(covers_anchor(chunks, anchor, mode) for anchor in option) for option in unit.alternatives
    )}


def precision_at(chunks: Sequence[Chunk], judgments: dict[str, Relevance]) -> dict:
    counts = Counter(judgments.get(chunk.chunk_id, "unjudged") for chunk in chunks)
    judged = counts["relevant"] + counts["irrelevant"]
    return {"relevant": counts["relevant"], "irrelevant": counts["irrelevant"], "unjudged": counts["unjudged"],
            "judged_precision": counts["relevant"] / judged if judged else None}


def score_case(case: Case, ranked: Sequence[Chunk], admitted: Sequence[Chunk],
               judgments: dict[str, Relevance] | None = None, *, production_k: int | None = None) -> dict:
    judgments = judgments or {}
    expected = {unit.id for unit in case.evidence}
    result = {"expected_units": len(expected),
              "retrieval_precision": {str(k): precision_at(ranked[:k], judgments) for k in KS},
              "context_precision": precision_at(admitted, judgments)}
    for mode in ("strict", "collective"):
        top = {str(k): covered_units(ranked[:k], case.evidence, mode) for k in KS}
        recovered = covered_units(ranked[:production_k], case.evidence, mode)
        in_context = covered_units(admitted, case.evidence, mode)
        first = next((k for k in range(1, min(10, len(ranked)) + 1)
                      if covered_units(ranked[:k], case.evidence, mode)), None)
        result[mode] = {
            "at_k": {k: {"units": sorted(values), "hit": bool(values) if expected else None,
                         "recall": len(values) / len(expected) if expected else None}
                     for k, values in top.items()},
            "first_rank": first, "reciprocal_rank_at_10": (1 / first if first else 0.0) if expected else None,
            "retrieved": sorted(recovered), "admitted": sorted(in_context),
            "context_hit": bool(in_context) if expected else None,
            "context_recall": len(in_context) / len(expected) if expected else None,
            "retrieval_miss": sorted(expected - recovered), "admission_loss": sorted(recovered - in_context),
            "facts": {fact.id: {
                "missing_at_retrieval": sorted(set(fact.evidence) - recovered),
                "lost_at_admission": sorted((set(fact.evidence) & recovered) - in_context),
            } for fact in case.facts},
        }
    return result


def average(values) -> dict:
    scored = [value for value in values if value is not None]
    return {"mean": mean(scored) if scored else None, "n": len(scored)}


def evidence_status(row: dict) -> str:
    if row.get("evidence") is not None:
        return "measured"
    if row.get("error"):
        return row["error"]["stage"] + ":" + row["error"]["code"]
    return "pending" if row.get("pending") else "unmeasured"


def summarize_evidence(rows: list[dict], pool_k: int) -> dict:
    """Rank metrics use the expanded retrieval pool. Context uses the production slice."""
    measured = [row["evidence"] for row in rows if row.get("evidence") is not None]
    statuses = Counter(evidence_status(row) for row in rows)
    result = {"cases_with_retrieval": len(measured), "cases": len(rows), "rank_pool_k": pool_k,
              "cases_with_expected_units": sum(row.get("has_expected_units", False) for row in rows),
              "retrieval_failures": sum(value for key, value in statuses.items() if key.startswith("retrieval:")),
              "evidence_case_status": dict(statuses)}
    for mode in ("strict", "collective"):
        scores = [row[mode] for row in measured]
        result[mode] = {
            "hit_at_k": {str(k): average(row["at_k"][str(k)]["hit"] for row in scores)
                         for k in KS if k <= pool_k},
            "recall_at_k": {str(k): average(row["at_k"][str(k)]["recall"] for row in scores)
                            for k in KS if k <= pool_k},
            "mrr_at_10": average(row["reciprocal_rank_at_10"] for row in scores) if pool_k >= 10 else None,
            "context_hit": average(row["context_hit"] for row in scores),
            "context_recall": average(row["context_recall"] for row in scores),
            "expected_units": sum(row["expected_units"] for row in measured),
            "production_retrieved_units": sum(len(row["retrieved"]) for row in scores),
            "admitted_units": sum(len(row["admitted"]) for row in scores),
            "retrieval_missed_units": sum(len(row["retrieval_miss"]) for row in scores),
            "admission_lost_units": sum(len(row["admission_loss"]) for row in scores),
        }
    result["retrieval_precision"] = {
        str(k): summarize_precision(row["retrieval_precision"][str(k)] for row in measured)
        for k in KS if k <= pool_k
    }
    result["context_precision"] = summarize_precision(row["context_precision"] for row in measured)
    return result


def paired_evidence(reference: dict[str, dict], candidate: dict[str, dict], cases: dict[str, Case],
                    reference_k: int, candidate_k: int) -> dict:
    if reference.keys() != candidate.keys() or not reference:
        raise ValueError("Paired comparison requires exactly the same nonempty regular case cohort.")
    left, right = [], []
    for case_id in sorted(reference):
        label = {"has_expected_units": bool(cases[case_id].evidence)}
        left.append(reference[case_id] | label)
        right.append(candidate[case_id] | label)
    pairs = list(zip(left, right, strict=True))
    measured = [(a["evidence"], b["evidence"]) for a, b in pairs
                if evidence_status(a) == evidence_status(b) == "measured"]
    unpaired = [{"id": case_id, "reference": evidence_status(a), "candidate": evidence_status(b),
                 "has_expected_units": a["has_expected_units"]}
                for case_id, (a, b) in zip(sorted(reference), pairs, strict=True)
                if evidence_status(a) != "measured" or evidence_status(b) != "measured"]
    ks = [str(k) for k in KS if k <= min(reference_k, candidate_k)]
    deltas = {}
    for mode in ("strict", "collective"):
        def metric_delta(getter):
            observed = [(getter(a[mode]), getter(b[mode])) for a, b in measured]
            return average(b - a for a, b in observed if a is not None and b is not None)
        deltas[mode] = {
            field + "_at_k": {k: metric_delta(lambda scores: scores["at_k"][k][field]) for k in ks}
            for field in ("hit", "recall")
        }
        for field in ("reciprocal_rank_at_10", "context_hit", "context_recall"):
            if field != "reciprocal_rank_at_10" or "10" in ks:
                deltas[mode][field] = metric_delta(lambda scores: scores[field])
    return {"cohort_cases": len(pairs), "jointly_measured": len(measured),
            "unpaired_cases": unpaired,
            "reference": summarize_evidence(left, reference_k), "candidate": summarize_evidence(right, candidate_k),
            "candidate_minus_reference": deltas}


def summarize_precision(rows) -> dict:
    totals = Counter()
    for row in rows:
        totals.update({name: row[name] for name in ("relevant", "irrelevant", "unjudged")})
    judged = totals["relevant"] + totals["irrelevant"]
    return {"relevant": totals["relevant"], "irrelevant": totals["irrelevant"], "unjudged": totals["unjudged"],
            "judged_precision": totals["relevant"] / judged if judged else None}
