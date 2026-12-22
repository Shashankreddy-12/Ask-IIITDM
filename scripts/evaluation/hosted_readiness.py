"""Build the Phase 7C.1 development request audit without a provider client."""

from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from apps.api.app.answering import service
from apps.api.app.answering.context import Context, DEFAULT_BUDGET, FRAMING_RESERVE, build_messages
from apps.api.app.answering.generation import GROQ_MODEL
from scripts.audit_reliable_answer import DN09_SHA256, PACKET_SHA256, SavedContexts
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_reranking import verified_trace
from scripts.evaluation.context_budget import load_tokenizer
from scripts.evaluation.dataset import read_development
from scripts.evaluation.metrics import covered_units
from scripts.evaluation.reliable_answer import CandidateDraft, COURSE_CODE, compatible, requested_scope, run_candidate
from scripts.evaluation.run import BASELINE, RecordedRetriever, load_config
from scripts.prepare_semantic_review import CONTEXT_REPLAY_SHA256
from scripts.preprocessing.models import Span

ARMS = {
    "A": ("original_A", "heuristic", "original"),
    "B": ("original_A", "tokenizer", "original"),
    "C": ("original_C", "tokenizer", "original"),
    "D": ("bge_D", "tokenizer", "original"),
    "E": ("bge_D", "tokenizer", "extractive"),
}
PHASE4_SHA256 = "8542cfcd808133cfabd25b2f6ee64063e6aad9023012b00961fc437892c27e35"
GUARDS_SHA256 = "e65fe75124925e4468cd95cdda8abbd5bfc5b3b4f1aeb467e948581b0572e3f8"
EXTRACTIVE_SCHEMA_SHA256 = "e515aa5e06011371343fc209b5b16a73f9b9cdca9473dd25c69ff18b62bd9f17"
AUDIT = LOCAL_OUTPUT / "phase7c1-request-audit.json"


def wire(value):
    """The exact compact UTF-8 serialization sent by the bounded runner."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def request_body(messages, schema, settings):
    return {
        "model": GROQ_MODEL, "messages": messages, "response_format": {
            "type": "json_schema", "json_schema": {"name": "academic_answer", "strict": True, "schema": schema},
        },
        "include_reasoning": False, "stream": False, **settings.model_dump(),
    }


def schema_profile(schema):
    """Check Groq's documented strict object requirements, retaining all contract keywords."""
    keywords = set()
    definitions = schema.get("$defs", {})

    def visit(node):
        keywords.update(node)
        if node.get("type") == "object":
            props = node["properties"]
            if node.get("additionalProperties") is not False or set(node.get("required", ())) != props.keys():
                raise ValueError("Strict schema requires closed objects with every field required.")
            for prop in props.values():
                visit(prop)
        if "items" in node:
            visit(node["items"])
        for branch in node.get("anyOf", ()):
            visit(branch)
        if "$ref" in node and not (
            node["$ref"].startswith("#/$defs/") and node["$ref"].split("/")[-1] in definitions
        ):
            raise ValueError("Schema reference does not resolve locally.")

    visit(schema)
    for value in definitions.values():
        visit(value)
    return {"strict_closed_required": True, "definitions": sorted(definitions), "keywords": sorted(keywords)}


class RequestCaptured(Exception):
    def __init__(self, body):
        super().__init__("Offline provider request captured.")
        self.body = body


class CaptureRequest:
    provider = "groq"
    model = GROQ_MODEL

    def generate(self, messages, schema, settings):
        raise RequestCaptured(request_body(messages, schema, settings))


@dataclass(frozen=True)
class FixedCase:
    request: object
    retrieval: object
    admitted: dict
    recorded: dict
    engine: str


def fixed_case(saved, arm, case_id):
    condition, mode, engine = ARMS[arm]
    request, retrieval, admitted = saved.context(case_id, condition=condition, mode=mode)
    recorded = saved.replay["conditions"][condition]["modes"][mode][case_id]
    return FixedCase(request, retrieval, admitted, recorded, engine)


def run_fixed(fixed, sources, generator, settings):
    if fixed.engine == "extractive":
        # No caller-supplied parts are available for the primary experiment.
        return run_candidate(fixed.request, fixed.retrieval, fixed.admitted, sources, generator)
    context = Context(fixed.admitted, [], build_messages(fixed.request, fixed.retrieval.limitations, fixed.admitted),
                      fixed.recorded["estimated_input_units"], DEFAULT_BUDGET)
    # Feed the saved context to the unchanged original generation/validation path.
    with patch.object(service, "build_context", return_value=context):
        return service.AnswerService(RecordedRetriever(fixed.retrieval), generator, settings=settings).answer(
            fixed.request)


def capture_historical_fixed(fixed, sources, settings):
    """Reproduce the legacy wire format using only an in-memory capture generator."""
    try:
        return run_fixed(fixed, sources, CaptureRequest(), settings)
    except RequestCaptured as captured:
        messages = captured.body["messages"]
        if fixed.engine == "extractive":
            user = json.loads(messages[1]["content"])
            user["coverage_registry"] = fixed.retrieval.limitations
            user["sources"] = {key: item.document.model_dump(mode="json") for key, item in fixed.admitted.items()}
            messages[1]["content"] = json.dumps(user, ensure_ascii=False)
        else:
            captured.body["messages"] = build_messages(fixed.request, fixed.retrieval.limitations, fixed.admitted)
        raise


def measures(body, question, encoding):
    count = lambda text: len(encoding.encode_ordinary(text))
    schema = body["response_format"]["json_schema"]["schema"]
    local_message_schema = json.dumps({"messages": body["messages"], "schema": schema}, ensure_ascii=False,
                                      sort_keys=True, separators=(",", ":"))
    allowance = FRAMING_RESERVE + (len(question.encode("utf-8")) + 1) // 2
    raw_wire = wire(body)
    structured = count(local_message_schema)
    transport = count(raw_wire.decode("utf-8"))
    reserve = body["max_completion_tokens"]
    return {
        "wire_bytes": len(raw_wire), "schema_json_tokens": count(wire(schema).decode("utf-8")),
        "system_message_content_tokens": count(body["messages"][0]["content"]),
        "user_message_content_tokens": count(body["messages"][1]["content"]),
        "messages_schema_json_tokens": structured, "full_wire_json_tokens": transport,
        "question_reserve": allowance - FRAMING_RESERVE, "framing_reserve": FRAMING_RESERVE,
        "prompt_estimate_messages_schema": structured + allowance, "prompt_estimate_full_wire": transport + allowance,
        "completion_reserve": reserve, "reserved_total": max(structured, transport) + allowance + reserve,
    }


def compact_probe(body, question, encoding):
    """Measure a separate hypothetical ID-only contract. The runner never uses it."""
    candidate = json.loads(body["messages"][1]["content"])
    candidate["excerpts"] = [{k: e[k] for k in ("excerpt_id", "evidence_id", "quote")} for e in candidate["excerpts"]]
    compact = json.loads(wire(body))
    compact["messages"] = [
        {"role": "system", "content": "Select excerpt IDs for each answerable part. Preserve source scope and "
                                      "qualifications. Mark unsupported parts missing. The renderer copies the excerpts."},
        {"role": "user", "content": wire(candidate).decode("utf-8")},
    ]
    schema = compact["response_format"]["json_schema"]["schema"]
    claim = schema["$defs"]["DraftClaim"]
    claim["properties"] = {key: value for key, value in claim["properties"].items() if key == "part_id"}
    claim["properties"]["excerpt_id"] = {"type": "string"}
    claim["required"] = ["part_id", "excerpt_id"]
    del schema["$defs"]["Selection"]
    return measures(compact, question, encoding)


def completion_probe(excerpts, encoding, reserve):
    def record(value):
        return {"part_id": "P1", "text": value.quote, "support": {
            "evidence_id": value.evidence_id, "excerpt_id": value.excerpt_id, "quote": value.quote}}

    count = lambda value: len(encoding.encode_ordinary(wire(value).decode("utf-8")))
    largest = sorted((record(e) for e in excerpts.values()), key=count, reverse=True)[:24]
    draft = {"disposition": "respond", "claims": largest[:1], "missing_parts": []}
    one = count(draft) if largest else None
    return {
        "largest_single_visible_claim_response_tokens": one,
        "largest_single_exceeds_reserve": one is not None and one > reserve,
        "up_to_24_largest_visible_claim_response_tokens": count(draft | {"claims": largest}) if largest else None,
        "reasoning_tokens_calibrated": False,
    }


def selectable_evidence(fixed, excerpts, case):
    scope = requested_scope(fixed.request)
    codes = {code.upper() for code in COURSE_CODE.findall(fixed.request.query)}
    eligible = [item for item in excerpts.values()
                if compatible(fixed.admitted[item.evidence_id].document, fixed.request, scope)
                and (not codes or codes.intersection(code.upper() for code in COURSE_CODE.findall(item.quote)))]

    def slices(items):
        return [fixed.admitted[e.evidence_id].model_copy(update={
            "sources": [Span(page=e.page, segment=e.segment, start=e.start, end=e.end)]}) for e in items]

    result = {}
    for match in ("strict", "collective"):
        admitted = covered_units(list(fixed.admitted.values()), case.evidence, match)
        catalog = covered_units(slices(excerpts.values()), case.evidence, match)
        selectable = covered_units(slices(eligible), case.evidence, match)
        result[match] = {"admitted": sorted(admitted), "catalog": sorted(catalog), "scope_and_id_selectable": sorted(selectable),
                         "lost_at_excerpt_boundary": sorted(admitted - catalog),
                         "lost_to_scope_or_id": sorted(catalog - selectable)}
    return {"excerpt_count": len(excerpts), "scope_and_id_count": len(eligible)} | result


def verify_historical_receipts(saved):
    historical_path = LOCAL_OUTPUT / "phase6-checkpoint-audit.json"
    historical = verified_trace(historical_path, "0363439799d629db194658da6fca0e94fb42380d7c726904b334e1cf6e837fe2")
    for name, expected in historical["historical_receipts"].items():
        if sha256((LOCAL_OUTPUT / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Historical receipt mismatch: {name}")
    folder = LOCAL_OUTPUT / "phase7a-semantic-baseline"
    receipts = verified_trace(folder / "technical-verification.json",
                              "6eeef55cce5caab30157fda3ff14b991e6eb092a4e36e754ee1036095283ab1f")
    for name, expected in receipts["artifacts"].items():
        if sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Phase 7A receipt mismatch: {name}")
    verified_trace(LOCAL_OUTPUT / "phase7b1-paired-guards.json", GUARDS_SHA256)
    schema = verified_trace(LOCAL_OUTPUT / "phase7b1-answer.schema.json", EXTRACTIVE_SCHEMA_SHA256)
    if schema != CandidateDraft.model_json_schema():
        raise ValueError("Current extractive schema differs from the Phase 7B.1 receipt.")
    archived = verified_trace(LOCAL_OUTPUT / "evaluation-archive/phase4-v1-development-hosted.json", PHASE4_SHA256)
    for row in archived["rows"]:
        if not row["oracle"]:
            recorded = saved.replay["conditions"]["original_A"]["modes"]["heuristic"][row["id"]]
            if (recorded["admitted"], recorded["excluded"], recorded["estimated_input_units"]) != (
                row["admitted"], row["excluded"], row["estimated_input_units"]
            ):
                raise ValueError(f"Historical baseline context differs: {row['id']}")
    return len(historical["historical_receipts"])


def build_audit(saved, encoding, config):
    count = verify_historical_receipts(saved)
    _, cases = read_development()
    rows, evidence_inputs = {}, {}
    for case in cases:
        for arm in ARMS:
            key = f"{arm}/{case.id}"
            fixed = fixed_case(saved, arm, case.id)
            if fixed.request.query != case.query or fixed.request.filters != case.filters:
                raise ValueError("The saved input differs from the original question or filters.")
            row = {"arm": arm, "case_id": case.id, "question": fixed.request.query,
                   "query_has_non_ascii": not fixed.request.query.isascii(),
                   "admitted_chunk_ids": [item.chunk_id for item in fixed.admitted.values()],
                   "saved_admission_estimate": fixed.recorded["estimated_input_units"],
                   "completion_reserve": config.generation_settings.max_completion_tokens}
            try:
                result = capture_historical_fixed(fixed, saved.sources, config.generation_settings)
            except RequestCaptured as capture:
                body = capture.body
                sizes = measures(body, fixed.request.query, encoding)
                row |= {
                    "disposition": "eligible" if sizes["reserved_total"] <= DEFAULT_BUDGET else "over_budget",
                    "payload": body, "wire_sha256": sha256(wire(body)).hexdigest(), "sizes": sizes,
                    "schema_profile": schema_profile(body["response_format"]["json_schema"]["schema"]),
                    "payload_messages_have_non_ascii": any(not m["content"].isascii() for m in body["messages"]),
                }
                if arm == "E":
                    row["compact_counterfactual_sizes"] = compact_probe(body, fixed.request.query, encoding)
            else:
                row |= {"disposition": "local_no_call", "local_status": result.status,
                        "local_decision_code": getattr(result, "decision_code", "original_coverage_guard"),
                        "local_answer": result.answer}
            if arm == "E":
                excerpts = saved.sources.excerpts(fixed.request, fixed.retrieval, fixed.admitted)
                row["completion_probe"] = completion_probe(excerpts, encoding, row["completion_reserve"])
                evidence_inputs[key] = fixed, excerpts, case
            rows[key] = row
    # Evaluate labels only after every request and local guard has been constructed.
    for key, args in evidence_inputs.items():
        rows[key]["selectable_evidence"] = selectable_evidence(*args)
    return {
        "identity": {"phase4_hosted_archive_sha256": PHASE4_SHA256, "phase7a_packet_sha256": PACKET_SHA256,
                     "phase7a_dn09_sha256": DN09_SHA256, "phase6_context_sha256": CONTEXT_REPLAY_SHA256,
                     "phase7b1_guard_sha256": GUARDS_SHA256, "dataset": saved.packet["dataset_manifest"],
                     "configuration_sha256": saved.replay["identity"]["config_sha256"],
                     "phase4_to_6_receipts_verified": count},
        "application_budget": DEFAULT_BUDGET, "arm_definitions": ARMS, "rows": rows,
        "semantic_judgment_status": "unsubmitted",
    }


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=AUDIT)
    args = parser.parse_args(argv)
    try:
        target = output_path(args.output)
        encoding = load_tokenizer(LOCAL_OUTPUT / "phase3-budget-review/tokenizer-cache")
        config, _ = load_config(BASELINE)
        audit = build_audit(SavedContexts(), encoding, config)
        save(target, audit)
        print(f"Audited {len(audit['rows'])} case-arm rows offline in {target}.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
