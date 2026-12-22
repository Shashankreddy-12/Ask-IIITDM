"""Prepare and verify the development-only Phase 7A semantic review bundle."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from apps.api.app.answering.contracts import AnswerResult
from apps.api.app.answering.validation import INLINE_ID
from apps.api.app.retrieval.corpus import load_frozen_corpus
from apps.api.app.retrieval.service import Evidence, matches_filters
from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT
from scripts.evaluate_reranking import verified_trace
from scripts.evaluation.artifacts import judgment_binding, load_saved_run
from scripts.evaluation.dataset import read_development, validate_sources
from scripts.evaluation.review import citation_identity, review_case, review_key, summarize_answers
from scripts.evaluation.run import BASELINE
from scripts.preprocessing.models import Chunk, CleanedPage

ARCHIVE = LOCAL_OUTPUT / "evaluation-archive/phase4-v1-development-hosted.json"
PLAN = ROOT / "eval/configs/phase7a-claim-inventory.json"
CONTEXT_REPLAY = LOCAL_OUTPUT / "phase6b1-context-budget.json"
CONTEXT_REPLAY_SHA256 = "3a6becd3ec638470e236d02230b959f747870af4f63fae7294ce94969556ece3"
DEFAULT_DIR = LOCAL_OUTPUT / "phase7a-semantic-baseline"
FOCUS = {
    "P4-DS01": "Review both requested transfer paths. Check the NPTEL statement and the cap against the cited span, "
              "and assess the partner-institution fact separately.",
    "P4-DN03": "Compare the requested Jul-Nov 2026 term with the resolved citation's academic term. "
              "Check prior approval, the form, attachments, submission and upload timing against the later notice.",
    "P4-DL02": "Review both parts of the labeled historical NSS conflict and the local guard response. "
              "The archive returned no citation for this case. The expected anchors are available separately.",
    "P4-DN09": "Review the original Phase 4 abstention. The separate Phase 6 packet contains context and guard "
              "traces for the same question and no generated answers for those contexts.",
}


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def source_span(pages, document_id, span):
    page = pages.get((document_id, span["page"]))
    index = span["segment"]
    if page is None or page.status != "ready" or not 0 <= index < len(page.segments):
        raise ValueError(f"Unavailable physical source for {document_id}: {span}.")
    segment = page.segments[index]
    start, end = span["start"], span["end"]
    if not segment.ready or not 0 <= start < end <= len(segment.text):
        raise ValueError(f"Excluded or out-of-range source span for {document_id}: {span}.")
    return {"document_id": document_id, "document_sha256": page.sha256,
            "page": page.page, "segment": index, "start": start, "end": end,
            "text": segment.text[start:end], "method": segment.method,
            "section": segment.section, "segment_bbox": segment.bbox}


def claims_for(answer, plan):
    """Materialize draft claim excerpts and links from exact archived character offsets."""
    text = answer["answer"]
    markers = {match.start(): match for match in INLINE_ID.finditer(text)}
    returned = {citation["evidence_id"] for citation in answer["citations"]}
    previous_end = 0
    used = set()
    result = []
    for number, entry in enumerate(plan, 1):
        start, end = entry["start"], entry["end"]
        offsets = entry["citation_marker_offsets"]
        if (not previous_end <= start < end <= len(text) or not text[start:end].strip()
                or INLINE_ID.search(text[start:end])
                or entry["kind"] not in {"factual_claim", "archived_qualification", "local_guard_statement"}
                or len(set(offsets)) != len(offsets)
                or any(offset not in markers or offset < end for offset in offsets)):
            raise ValueError("Invalid or overlapping draft claim or citation offsets.")
        links = [{"id": markers[offset][1], "marker_start": offset, "marker_end": markers[offset].end()}
                 for offset in offsets]
        used.update(offsets)
        previous_end = end
        result.append({"id": f"claim-{number:02}", "kind": entry["kind"], "start": start, "end": end,
                       "text": text[start:end], "citation_links": links, "review_status": "unjudged"})
    if used != markers.keys() or {markers[offset][1] for offset in used} != returned:
        raise ValueError("A returned citation or inline citation occurrence is missing from the draft inventory.")
    if answer["status"] in {"answered", "conflicting_evidence"} and not result:
        raise ValueError("Substantive archived responses require a draft claim inventory.")
    return result


def admitted_sources(case, chunks, pages, admitted):
    evidence, records = {}, {}
    for key, raw in admitted.items():
        item = Evidence.model_validate(raw)
        chunk = chunks.get(item.chunk_id)
        if (chunk is None or item.model_dump(include=set(Chunk.model_fields)) != chunk.model_dump()
                or not matches_filters(item.document, case.filters)):
            raise ValueError(f"Admitted source drift for {case.id}/{key}.")
        spans = [source_span(pages, item.document.document_id, span.model_dump()) for span in item.sources]
        if any(span["document_sha256"] != item.sha256 or span["page"] not in item.pages for span in spans):
            raise ValueError(f"Admitted span provenance differs for {case.id}/{key}.")
        evidence[key] = item
        records[key] = {"chunk": raw, "exact_source_spans": spans}
    return evidence, records


def label_record(case, documents, pages):
    sources = {}
    for key, value in case.sources.items():
        document, _ = documents[key]
        sources[key] = {"label_scope": value.model_dump(mode="json"), "document": document.model_dump(mode="json"),
                        "physical_pages": [{"page": n, "status": pages[key, n].status,
                                            "warnings": pages[key, n].warnings} for n in value.pages]}
    units = [{"id": unit.id, "alternatives": [
        [source_span(pages, anchor.document_id, anchor.model_dump()) for anchor in option]
        for option in unit.alternatives]} for unit in case.evidence]
    return {"case_id": case.id, "question": case.query, "scope_filters": case.filters.model_dump(mode="json"),
            "answerability": case.answerability, "category": case.category, "label_status": case.review,
            "expected_behavior": case.expected_behavior, "provisional_reference_answer": case.reference_answer,
            "required_facts": [fact.model_dump(mode="json") for fact in case.facts],
            "expected_evidence": units, "sources": sources, "limitations": case.limitations}


def judgment_fields(claims):
    return {"reviewer": None, "method": "human", "factual_correctness": None,
            "addressed_fact_ids": None, "claims": [
                {"claim": c["text"], "supported_by_admitted_evidence": None,
                 "citations": {link["id"]: None for link in c["citation_links"]}} for c in claims],
            "claims_complete": False, "abstention_appropriate": None, "notes": ""}


def response_record(case, label, archived, draft_plan, chunks, pages):
    answer, failure = archived.get("answer"), archived.get("error")
    if answer is not None and failure is not None:
        raise ValueError(f"Conflicting answer and failure for {case.id}.")
    evidence, admitted = admitted_sources(case, chunks, pages, archived.get("admitted", {}))
    review = review_case(case, archived, None)
    claims, citations = [], []
    if answer is not None:
        resolved = AnswerResult.model_validate(answer)
        identity = citation_identity(resolved, evidence, historical=True)
        if not identity["valid"] or identity != archived["citation_identity"] or resolved.admitted_count != len(admitted):
            raise ValueError(f"Archived resolution mismatch for {case.id}.")
        claims = claims_for(answer, draft_plan)
        citations = [{"resolved": citation, "exact_cited_spans": admitted[citation["evidence_id"]]["exact_source_spans"]}
                     for citation in answer["citations"]]
    elif draft_plan:
        raise ValueError(f"Claim entries require an archived response for {case.id}.")
    return {
        "review_id": review_key(archived), "cohort": "oracle" if archived["oracle"] else "regular_development",
        "archive_row_sha256": sha256(encode(archived)).hexdigest(), "case": label,
        "response": answer, "response_status": answer["status"] if answer is not None else None,
        "technical_failure": failure, "record_outcome": review["outcome"],
        "response_origin": ("archived_hosted" if answer["generation_attempts"] else "archived_local")
                           if answer is not None else None,
        "admitted_sources": admitted, "resolved_citations": citations, "ranked_top_five": archived.get("ranked", [])[:5],
        "context_exclusions": archived.get("excluded", []),
        "draft_claim_inventory": claims, "review_status": review["review_status"],
        "applicable_dimensions": review["applicable"],
        "judgment_template": judgment_fields(claims) if answer is not None else None,
        "review_focus": FOCUS.get(case.id),
    }


def review_counts(rows, cases, records):
    reviewed = [review_case(cases[row["id"]], row, None) for row in rows]
    summary = summarize_answers(rows, reviewed)
    return summary | {
        "response_statuses": dict(Counter(row["response_status"] for row in records if row["response_status"])),
        "response_origins": dict(Counter(row["response_origin"] for row in records if row["response_origin"])),
        "technical_failures": dict(Counter(row["technical_failure"]["stage"] for row in records if row["technical_failure"])),
        "missing_responses_without_technical_failure": sum(
            row["response"] is None and row["technical_failure"] is None for row in records),
        "draft_claims_unjudged": sum(len(row["draft_claim_inventory"]) for row in records),
        "draft_claim_citation_links_unjudged": sum(len(c["citation_links"]) for row in records
                                                   for c in row["draft_claim_inventory"]),
    }


def dn09_packet(identity, case, label, chunks, pages, phase4_record):
    trace = verified_trace(CONTEXT_REPLAY, CONTEXT_REPLAY_SHA256)
    if (trace["identity"]["dataset"]["development_sha256"] != identity["dataset_sha256"]
            or trace["identity"]["config_sha256"] != identity["configuration_sha256"]
            or trace["identity"]["split"] != identity["split"]):
        raise ValueError("DN09 trace does not match the review dataset and configuration.")
    conditions = {}
    for name, condition in trace["conditions"].items():
        ranking = condition["rankings"][case.id]
        if ranking["filters"] != case.filters.model_dump(exclude_none=True):
            raise ValueError(f"DN09 scope differs in {name}.")
        modes = {}
        for mode, rows in condition["modes"].items():
            row = rows[case.id]
            _, records = admitted_sources(case, chunks, pages, row["admitted"])
            modes[mode] = {"coverage": row["coverage"], "prompt_sha256": row["prompt_sha256"],
                           "estimated_input_units": row["estimated_input_units"], "context_trials": row["trials"],
                           "admitted_sources": records, "generated_answer": None}
        conditions[name] = {"ranking": ranking, "guard_traces": modes}
    return {"identity": identity, "phase6_context_capture_sha256": CONTEXT_REPLAY_SHA256, "case": label,
            "archived_phase4_review_id": phase4_record["review_id"],
            "archived_phase4_row_sha256": phase4_record["archive_row_sha256"],
            "conditions": conditions, "review_status": "unjudged",
            "scope": "Offline context and local guard diagnostics. No Phase 6 responses were generated."}


def build_bundle():
    manifest, development = read_development()
    _, archived, cases, archive_identity = load_saved_run(ARCHIVE, BASELINE, manifest, development)
    identity = judgment_binding(archive_identity)
    if archive_identity["capture_provenance"] != "original_phase4_reference" or identity["split"] != "development":
        raise ValueError("Phase 7A requires the original Phase 4 hosted development receipt.")
    raw_plan = PLAN.read_bytes()
    plan = json.loads(raw_plan)
    if (plan["schema_version"] != 1 or plan["run_sha256"] != identity["run_sha256"]
            or plan["claims"].keys() != archived.keys()):
        raise ValueError("Claim inventory and archived response identities differ.")
    corpus = load_frozen_corpus()
    cleaned = (LOCAL_OUTPUT / "cleaned_pages.jsonl").read_bytes()
    validate_sources(manifest, development, corpus, cleaned)
    pages = {(p.document_id, p.page): p for p in map(CleanedPage.model_validate_json, cleaned.splitlines())}
    chunks = {chunk.chunk_id: chunk for chunk in corpus.chunks}
    labels = {key: label_record(case, corpus.documents, pages) for key, case in cases.items()}
    records = {key: response_record(cases[row["id"]], labels[row["id"]], row, plan["claims"][key], chunks, pages)
               for key, row in archived.items()}
    groups = {}
    for group in ("regular_development", "oracle"):
        keys = [key for key, row in records.items() if row["cohort"] == group]
        groups[group] = review_counts([archived[key] for key in keys], cases, [records[key] for key in keys])
    regular, oracle = groups["regular_development"], groups["oracle"]
    if (regular["response_statuses"] != {"answered": 15, "insufficient_evidence": 14, "conflicting_evidence": 1}
            or oracle["response_statuses"] != {"answered": 2}
            or {key for key in records if records[key]["cohort"] == "oracle"} != {"P4-DD01@oracle", "P4-DE01@oracle"}
            or any(group["technical_failures"] or group["missing_responses_without_technical_failure"]
                   or group["human_submitted"] for group in groups.values())
            or sum(group["citation_identity"]["references"] for group in groups.values()) != 17):
        raise ValueError("Archived cohort denominators differ from the original baseline.")
    dn09 = dn09_packet(identity, cases["P4-DN09"], labels["P4-DN09"], chunks, pages, records["P4-DN09"])
    guard_changes = [name for name, record in dn09["conditions"].items()
                     if record["guard_traces"]["heuristic"]["coverage"]["decision"] is not None
                     and record["guard_traces"]["tokenizer"]["coverage"]["decision"] is None]
    if guard_changes != ["original_A", "original_B", "original_C", "original_D", "bge_A"]:
        raise ValueError("Saved DN09 guard comparison differs.")
    packet = {"schema_version": 1, "identity": identity, "corpus_snapshot_id": corpus.snapshot_id,
              "dataset_manifest": manifest.model_dump(mode="json"), "cleaned_pages_sha256": sha256(cleaned).hexdigest(),
              "claim_inventory_sha256": sha256(raw_plan.replace(b"\r\n", b"\n")).hexdigest(),
              "coverage_registry": corpus.limitations, "records": records, "denominators": groups}
    outputs = {"review-packet.json": encode(packet), "semantic-judgments.template.json": encode(identity | {"cases": {}}),
               "dn09-guard-comparison.json": encode(dn09)}
    outputs["technical-verification.json"] = encode({
        "identity": identity, "artifacts": {name: sha256(raw).hexdigest() for name, raw in outputs.items()},
        "records": len(records), "denominators": groups, "dn09_guard_changes": guard_changes,
        "holdout_check": "opaque normalized-file SHA-256 only",
        "validated": ["original archive and dataset receipts", "frozen corpus and source anchors",
                      "whole admitted source provenance", "citation resolutions and exact source offsets",
                      "verbatim draft claims and inline citation offsets", "regular and oracle cohort counts",
                      "empty independent judgments", "separate offline DN09 context and guard receipts"],
    })
    return outputs


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "verify"))
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args(argv)
    directory = args.output_dir.resolve()
    if directory == LOCAL_OUTPUT.resolve() or not directory.is_relative_to(LOCAL_OUTPUT.resolve()):
        parser.error("Review packet directories must be under ignored data/processed.")
    try:
        if args.command == "build" and directory.exists():
            raise ValueError("Choose a fresh review packet directory.")
        bundle = build_bundle()
        if args.command == "build":
            directory.mkdir(parents=True)
            for name, raw in bundle.items():
                with (directory / name).open("xb") as stream:
                    stream.write(raw)
        elif any((directory / name).read_bytes() != raw for name, raw in bundle.items()):
            raise ValueError("The review bundle differs from the receipt-verified sources.")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{'Wrote' if args.command == 'build' else 'Verified'} 32 archived responses, DN09 guard traces "
          f"and an empty independent judgment file in {directory}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
