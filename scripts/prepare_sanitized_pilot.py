"""Capture and inspect a Phase 10 diagnostic plan offline. No dispatch entry point."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from scripts.audit_reliable_answer import SavedContexts
from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluation.compact_readiness import COMPARISON, comparison_case, run_comparison_case
from scripts.evaluation.context_budget import load_tokenizer
from scripts.evaluation.hosted_readiness import CaptureRequest, RequestCaptured, measures, verify_historical_receipts, wire
from scripts.evaluation.run import BASELINE, load_config
from scripts.hosted_pilot import RATE_MARGIN, REVISED_PLAN, load_plan

MANIFEST = ROOT / "eval/configs/phase10-sanitized-hosted-pilot.json"
HISTORICAL_DIGEST = "c592fa150436ee32a248e2e26b4c2094ae92da50c87bf27bb908892ad5fa73d1"
FORBIDDEN_FIELDS = {"verification_notes", "filename", "metadata_verification_status", "safe_answering",
                    "source_index", "section_path", "sections", "methods", "review_status", "build_log"}
PATTERNS = {
    "email": re.compile(r"[\w.+-]+\s*(?:@|\[at\]|\(at\))\s*[\w-]+"
                        r"(?:\s*(?:\.|\[dot\]|\(dot\))\s*[\w-]+)+", re.I),
    "credential": re.compile(r"\bgsk_[\w-]{15,}|\bsk-(?:proj-)?[\w-]{18,}|\bgh[pousr]_[A-Za-z0-9]{20,}|"
                             r"\bgithub_pat_[\w]{20,}|\bAKIA[A-Z0-9]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
                             r"[a-z]+://[^\s/@]+:[^\s/@]+@|\bbearer\s+[A-Za-z0-9._~+/-]{12,}|"
                             r"\b(?:password|api[_ -]?key|client[_ -]?secret|access[_ -]?token)"
                             r"\s*[:=]\s*[\w./+-]{6,}", re.I),
    "internal_path": re.compile(r"[A-Z]:\\|\b(?:data/(?:processed|manifest)|scripts/evaluation|eval/reports)/?|"
                                r"\b[\w.-]+\.(?:jsonl|log)\b", re.I),
    "contact_label": re.compile(r"\b(?:phone|mobile|telephone|fax|whatsapp|e[- ]?mail|contact\s+(?:person|number))"
                                r"\s*[:=]", re.I),
    "phone_like": re.compile(r"(?<![\w.])(?:\+?\d[\s().-]*){9,13}\d(?![\w.])"),
}


def inspect_payload(body, raw_notes):
    """Report categories and counts only. ISBN-formatted references are counted separately."""
    user = json.loads(next(message["content"] for message in body["messages"] if message["role"] == "user"))
    outside_user = {key: value for key, value in body.items() if key != "messages"}
    outside_user["messages"] = [entry for entry in body["messages"] if entry["role"] != "user"]
    findings = set()
    isbn_like = 0

    def visit(value):
        nonlocal isbn_like
        if isinstance(value, dict):
            if FORBIDDEN_FIELDS.intersection(value):
                findings.add("internal_metadata_field")
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, str):
            text = unicodedata.normalize("NFKC", value).replace("\u200b", "").replace("\u00ad", "")
            if any(note in value for note in raw_notes):
                findings.add("raw_manifest_note")
            for category, regex in PATTERNS.items():
                if category == "phone_like":
                    for match in regex.finditer(text):
                        digits = re.sub(r"\D", "", match[0])
                        if len(digits) == 13 and digits.startswith(("978", "979")):
                            isbn_like += 1
                        else:
                            findings.add(category)
                elif regex.search(text):
                    findings.add(category)

    visit(user)
    visit(outside_user)
    return {"categories": sorted(findings), "isbn_like_occurrences": isbn_like}


def plan_bytes(plan):
    return (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def build_plan():
    previous, digest, rows = load_plan(REVISED_PLAN, COMPARISON)
    if digest != HISTORICAL_DIGEST or previous.max_calls != 12 or len(previous.no_call_guards) != 8:
        raise ValueError("Expected the exact historical six-pair pilot.")
    saved = SavedContexts()
    verify_historical_receipts(saved)
    config, _ = load_config(BASELINE)
    encoding = load_tokenizer(LOCAL_OUTPUT / "phase3-budget-review/tokenizer-cache")
    raw_notes = {document.verification_notes for document, _ in saved.corpus.documents.values()
                 if document.verification_notes}
    payloads, pairs, guards, inspections, calls = {}, {}, {}, {}, []

    for call in previous.calls:
        arm, case_id = call.key.split("/")
        fixed = comparison_case(saved, arm, case_id)
        evidence = {"ranked": [item.chunk_id for item in fixed.retrieval.results],
                    "admitted": {key: item.chunk_id for key, item in fixed.admitted.items()}}
        if pairs.setdefault(case_id, evidence) != evidence:
            raise ValueError(f"Unequal paired evidence for {call.key}.")
        try:
            run_comparison_case(fixed, saved.sources, CaptureRequest(), config.generation_settings)
        except RequestCaptured as captured:
            body = captured.body
        else:
            raise ValueError(f"Unexpected local guard for {call.key}.")
        old = rows[call.key]["payload"]
        if any(body[key] != old[key] for key in body if key != "messages"):
            raise ValueError(f"Changed model settings or API schema for {call.key}.")
        if body["messages"][0] != old["messages"][0]:
            raise ValueError(f"Changed system instructions for {call.key}.")
        new_user, old_user = (json.loads(item["messages"][1]["content"]) for item in (body, old))
        if arm == "D":
            same = [(item["id"], item["text"]) for item in new_user["evidence"]] == [
                (item["id"], item["text"]) for item in old_user["evidence"]]
        else:
            same = new_user["parts"] == old_user["parts"] and [
                item["excerpts"] for item in new_user["sources"]] == [item["excerpts"] for item in old_user["sources"]]
        if not same or new_user.get("question") != old_user.get("question") or (
            new_user.get("scope_filters") != old_user.get("scope_filters")
        ):
            raise ValueError(f"Changed question or source text for {call.key}.")
        inspection = inspect_payload(body, raw_notes)
        if inspection["categories"]:
            raise ValueError(f"Payload {call.key} needs review: {', '.join(inspection['categories'])}.")
        inspections[call.key] = inspection
        sizes = measures(body, fixed.request.query, encoding)
        if sizes["reserved_total"] > config.context_budget:
            raise ValueError(f"Payload {call.key} exceeds the existing application budget.")
        payloads[call.key] = body
        calls.append({"key": call.key, "wire_sha256": sha256(wire(body)).hexdigest(),
                      "prompt_estimate_messages_schema": sizes["prompt_estimate_messages_schema"],
                      "prompt_estimate_full_wire": sizes["prompt_estimate_full_wire"],
                      "completion_reserve": sizes["completion_reserve"], "reserved_total": sizes["reserved_total"]})

    for key, decision_code in previous.no_call_guards.items():
        arm, case_id = key.split("/")
        fixed = comparison_case(saved, arm, case_id)
        try:
            outcome = run_comparison_case(fixed, saved.sources, CaptureRequest(), config.generation_settings)
        except RequestCaptured:
            raise ValueError(f"Guard produced a wire payload for {key}.") from None
        if (outcome.status != rows[key]["local_status"] or outcome.answer != rows[key]["local_answer"]
                or getattr(outcome, "decision_code", "original_coverage_guard") != decision_code):
            raise ValueError(f"Guard drift for {key}.")
        guards[key] = {"decision_code": decision_code, "status": outcome.status}

    plan = {
        "version": "phase10.2-sanitized-df-v1", "status": "offline_only",
        "historical_plan_sha256": digest, "model": previous.model,
        "generation_settings": config.generation_settings.model_dump(), "max_attempts": previous.max_calls,
        "minimum_gap_seconds": previous.minimum_gap_seconds, "application_budget": config.context_budget,
        "estimated_prompt_tokens": sum(call["reserved_total"] - call["completion_reserve"] for call in calls),
        "maximum_completion_tokens": sum(call["completion_reserve"] for call in calls),
        "per_attempt_quota_margin": RATE_MARGIN,
        "local_daily_reservation": sum(call["reserved_total"] + RATE_MARGIN for call in calls),
        "largest_minute_reservation": max(call["reserved_total"] for call in calls) + RATE_MARGIN,
        "paired_evidence_sha256": {key: sha256(wire(value)).hexdigest() for key, value in pairs.items()},
        "calls": calls, "local_guards": guards,
    }
    return {"plan": plan, "plan_sha256": sha256(plan_bytes(plan)).hexdigest(),
            "payloads": payloads, "inspections": inspections}


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        output = output_path(args.output)
        bundle = build_plan()
        if MANIFEST.exists() and MANIFEST.read_bytes().replace(b"\r\n", b"\n") != plan_bytes(bundle["plan"]):
            raise ValueError("Sanitized manifest differs from the offline reproduction.")
        save(output, bundle)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Verified 12 sanitized payloads and eight local guards. Plan SHA-256 {bundle['plan_sha256']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
