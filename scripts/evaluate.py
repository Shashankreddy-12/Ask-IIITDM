"""Validate labels, measure a pinned RAG baseline, and apply independent reviews."""

from argparse import ArgumentParser
from collections import Counter
import csv
import json
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from apps.api.app.answering.generation import GenerationError
from apps.api.app.retrieval.corpus import load_frozen_corpus
from apps.api.app.retrieval.service import retrieval_service
from scripts.documents import ROOT, load_manifest
from scripts.evaluation.artifacts import is_reference_cohort, judgment_binding, load_saved_run
from scripts.evaluation.dataset import DATASET, read_dataset, read_development, select_cases, validate_sources
from scripts.evaluation.metrics import Relevance, paired_evidence
from scripts.evaluation.review import Judgment, review_case, review_key
from scripts.evaluation.run import (
    BASELINE, PacedGenerator, RecordedRetriever, load_config, oracle_retrieval, pinned_retriever,
    configuration_kind, request_for, run_case, summarize, verify_production_source,
)

LOCAL_OUTPUT = ROOT / "data/processed"


def output_path(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(LOCAL_OUTPUT.resolve()):
        raise ValueError("Run and worksheet outputs belong under ignored data/processed.")
    if resolved.exists():
        raise ValueError("Choose a fresh output path to preserve existing results.")
    return resolved


def save(path: Path, payload: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_worksheet(path: Path, cases) -> None:
    documents = {document.document_id: document for document in load_manifest()}
    with output_path(path).open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["case_id", "category", "question", "reference_answer", "expected_behavior",
                         "source_scope_and_pages", "required_facts", "evidence_anchors", "limitations",
                         "label_status", "reviewer", "decision", "corrections"])
        for case in cases:
            writer.writerow([case.id, case.category, case.query, case.reference_answer,
                             ", ".join(case.expected_behavior), source_refs(case, documents),
                             fact_refs(case), anchor_refs(case), ", ".join(case.limitations), case.review, "", "", ""])


def source_refs(case, documents) -> str:
    return "\n".join(
        f"{key} pp. {','.join(map(str, value.pages))} | "
        + " / ".join(str(item) for item in (value.programme, value.version, value.term, value.curriculum_year,
                                           ", ".join(value.cohort or ())) if item)
        + f" | {documents[key].source_url}"
        for key, value in case.sources.items()
    )


def fact_refs(case) -> str:
    return "\n".join(f"{fact.id}: {fact.text}" for fact in case.facts)


def anchor_refs(case) -> str:
    return "\n".join(
        f"{unit.id}, alt {number}: {a.document_id} p.{a.page} seg {a.segment} [{a.start}:{a.end}] {a.anchor}"
        for unit in case.evidence for number, alternative in enumerate(unit.alternatives, 1) for a in alternative
    )


def write_answer_worksheet(args, manifest, cases) -> int:
    run, _, selected, identity = load_saved_run(
        args.run, args.config, manifest, cases, final_holdout=args.final_holdout,
    )
    documents = {document.document_id: document for document in load_manifest()}
    with output_path(args.output).open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([*judgment_binding(identity), "case_key", "question", "reference_answer",
                         "expected_behavior", "required_facts", "source_scope_and_pages", "evidence_anchors",
                         "limitations", "captured_status", "captured_answer", "captured_citations",
                         "admitted_evidence", "label_status", "reviewer", "factual_correctness",
                         "addressed_fact_ids", "claims_and_citation_support", "claims_complete",
                         "abstention_appropriate", "notes"])
        for row in run["rows"]:
            case = selected[row["id"]]
            answer = row.get("answer")
            if answer is None:
                continue
            citations = "\n".join(f"{cit['evidence_id']} {cit['document_id']} pp. "
                                  + ",".join(map(str, cit["pages"])) + f" | {cit['source_url']}"
                                  for cit in answer["citations"])
            admitted = "\n\n".join(f"{key} {chunk['document']['document_id']} pp. "
                                    + ",".join(map(str, chunk["pages"])) + f"\n{chunk['embedding_text']}"
                                    for key, chunk in row["admitted"].items())
            captured = answer["answer"]
            if captured.startswith(("=", "+", "-", "@", "\t", "\r")):
                captured = "'" + captured
            writer.writerow([*judgment_binding(identity).values(), review_key(row), case.query,
                             case.reference_answer, ", ".join(case.expected_behavior), fact_refs(case),
                             source_refs(case, documents), anchor_refs(case), ", ".join(case.limitations),
                             answer["status"], captured, citations, admitted, case.review, *[""] * 7])
    return 0


def run(args, manifest, cases, corpus) -> int:
    split_cases = select_cases(cases, args.split, final_holdout=args.final_holdout)
    split_ids = {case.id for case in split_cases}
    selected = split_cases
    if args.case:
        if args.split != "development" or len(set(args.case)) != len(args.case):
            raise ValueError("Case selection requires distinct development IDs.")
        if not set(args.case) <= split_ids:
            raise ValueError("Unknown development case ID.")
        selected = [case for case in selected if case.id in args.case]
    case_map = {case.id: case for case in selected}
    config, config_digest = load_config(args.config)
    verify_production_source(config.production_commit)
    service = retrieval_service()
    config.verify_runtime(corpus.snapshot_id, service.embedder.configuration_id)
    retriever = pinned_retriever(service, config)
    path = output_path(args.output)
    judgments = {}
    if args.relevance:
        labels = json.loads(args.relevance.read_bytes())
        if (labels["dataset_sha256"], labels["configuration_sha256"], labels["split"]) != (
            getattr(manifest, f"{args.split}_sha256"), config_digest, args.split,
        ) or not labels["reviewer"]:
            raise ValueError("Relevance judgments do not match this dataset and run configuration.")
        judgments = TypeAdapter(dict[str, dict[str, Relevance]]).validate_python(labels["cases"])
        if not set(judgments) <= split_ids:
            raise ValueError("Relevance file lists cases outside this split.")
        unknown = {chunk for values in judgments.values() for chunk in values} - {
            chunk.chunk_id for chunk in corpus.chunks if chunk.strategy == config.strategy
        }
        if unknown:
            raise ValueError("Relevance file lists unknown chunks for this strategy.")
    generator = None
    if args.mode == "hosted":
        if (args.request_budget is None or args.token_budget is None
                or not 1 <= args.request_budget <= 90 or not 1 <= args.token_budget <= 180_000):
            raise ValueError("Hosted runs require explicit request and token allocations within the Free-plan allowance.")
        generator = PacedGenerator(args.request_budget, args.token_budget)
        try:
            generator.driver.check_access()
        except GenerationError as exc:
            generator.blocked = exc.code
    elif args.request_budget is not None or args.token_budget is not None:
        raise ValueError("Hosted allocations apply to hosted runs.")

    schedule = [(case, oracle) for case in selected
                for oracle in ((False, True) if case.id in config.oracle_cases and args.split == "development"
                               else (False,))]
    payload = {
        "schema_version": 1, "dataset": manifest.model_dump(), "config": config.model_dump(mode="json"),
        "config_sha256": config_digest, "mode": args.mode, "split": args.split,
        "verified_production_commit": config.production_commit,
        "configuration_kind": configuration_kind(config, config_digest),
        "reference_cohort": is_reference_cohort(manifest, args.split, set(case_map), split_ids),
        "rows": [], "remaining": [dict(id=case.id, oracle=oracle) for case, oracle in schedule],
    }
    if generator:
        payload["hosted"] = {"request_budget": generator.request_limit, "token_budget": generator.token_limit,
                             "attempts_charged": 0, "units_charged": 0, "block_reason": generator.blocked}

    save(path, payload)
    for case, oracle in schedule:
        if oracle:
            try:
                source = RecordedRetriever(oracle_retrieval(case, request_for(case, config), corpus, config))
            except ValueError:
                row = {"id": case.id, "category": case.category, "oracle": True, "answerability": case.answerability,
                       "evidence": None, "answer": None, "error": {"stage": "oracle", "code": "oracle_source_unavailable"}}
            else:
                row = run_case(case, config, source, generator=generator, oracle=True)
        else:
            row = run_case(case, config, retriever, generator=generator, judgments=judgments.get(case.id))
        payload["rows"].append(row)
        payload["remaining"].pop(0)
        if generator:
            payload["hosted"].update(attempts_charged=generator.requests, units_charged=generator.tokens,
                                     block_reason=generator.blocked)
        save(path, payload)
        if args.split == "development":
            status = (row.get("answer") or {}).get("status") or (row.get("error") or {}).get("code") or "evidence measured"
            print(f"{case.id}{' oracle' if oracle else ''}: {status}", flush=True)
    payload["summary"] = summarize(payload["rows"], case_map, config.rank_pool_k)
    save(path, payload)
    print(f"Saved {args.split} evaluation to {path}")
    return 0


def review(args, manifest, cases):
    payload, _, eligible, identity = load_saved_run(
        args.run, args.config, manifest, cases, final_holdout=args.final_holdout,
    )
    labels = json.loads(args.judgments.read_bytes())
    if any(labels.get(key) != value for key, value in judgment_binding(identity).items()):
        raise ValueError("Judgments must identify the exact run, dataset split and configuration.")
    judgments = TypeAdapter(dict[str, Judgment]).validate_python(labels["cases"])
    allowed = {review_key(row) for row in payload["rows"] if row.get("answer")}
    if not set(judgments) <= allowed:
        raise ValueError("Judgments must reference completed answers in this split.")
    summary = summarize(payload["rows"], eligible, payload["config"]["rank_pool_k"], judgments)
    cases_reviewed = {review_key(row): review_case(eligible[row["id"]], row, judgments.get(review_key(row)))
                      for row in payload["rows"]}
    save(output_path(args.output), identity | {"summary": summary, "case_reviews": cases_reviewed})
    return 0


def compare(args, manifest, cases):
    reference, ref_rows, eligible, ref_id = load_saved_run(
        args.reference, args.reference_config, manifest, cases, final_holdout=args.final_holdout,
    )
    candidate, cand_rows, _, cand_id = load_saved_run(
        args.candidate, args.candidate_config, manifest, cases, final_holdout=args.final_holdout,
    )
    if ref_id["split"] != cand_id["split"]:
        raise ValueError("Paired comparisons require the same split.")
    result = paired_evidence(
        {key: row for key, row in ref_rows.items() if not row["oracle"]},
        {key: row for key, row in cand_rows.items() if not row["oracle"]},
        eligible, reference["config"]["rank_pool_k"], candidate["config"]["rank_pool_k"],
    )
    save(output_path(args.output), {"reference": ref_id, "candidate": cand_id, "comparison": result})
    return 0


def evaluation_inputs(args):
    """Read holdout labels only for an explicitly authorized holdout command."""
    if args.command in ("run", "worksheet") and args.split == "holdout":
        if not args.final_holdout:
            raise ValueError("Holdout access requires the explicit --final-holdout flag.")
        return read_dataset(args.dataset)
    if args.command in ("answer-worksheet", "review", "compare") and args.final_holdout:
        paths = (args.reference, args.candidate) if args.command == "compare" else (args.run,)
        splits = {json.loads(path.read_bytes())["split"] for path in paths}
        if len(splits) > 1:
            raise ValueError("Paired comparisons require the same split.")
        if splits == {"holdout"}:
            return read_dataset(args.dataset)
    return read_development(args.dataset)


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    worksheet = sub.add_parser("worksheet")
    worksheet.add_argument("--split", choices=("development", "holdout"), default="development")
    worksheet.add_argument("--output", type=Path, required=True)
    worksheet.add_argument("--final-holdout", action="store_true", help="Explicitly open holdout labels for review")
    answer_sheet = sub.add_parser("answer-worksheet")
    answer_sheet.add_argument("--run", type=Path, required=True)
    answer_sheet.add_argument("--config", type=Path, default=BASELINE)
    answer_sheet.add_argument("--output", type=Path, required=True)
    answer_sheet.add_argument("--final-holdout", action="store_true")
    evaluation = sub.add_parser("run")
    evaluation.add_argument("--config", type=Path, default=BASELINE)
    evaluation.add_argument("--split", choices=("development", "holdout"), default="development")
    evaluation.add_argument("--case", action="append", help="Repeat for development cases to run in isolation")
    evaluation.add_argument("--final-holdout", action="store_true")
    evaluation.add_argument("--mode", choices=("offline", "hosted"), default="offline")
    evaluation.add_argument("--output", type=Path, required=True)
    evaluation.add_argument("--request-budget", type=int)
    evaluation.add_argument("--token-budget", type=int)
    evaluation.add_argument("--relevance", type=Path)
    reviews = sub.add_parser("review")
    reviews.add_argument("--run", type=Path, required=True)
    reviews.add_argument("--config", type=Path, default=BASELINE)
    reviews.add_argument("--judgments", type=Path, required=True)
    reviews.add_argument("--output", type=Path, required=True)
    reviews.add_argument("--final-holdout", action="store_true")
    comparison = sub.add_parser("compare")
    comparison.add_argument("--reference", type=Path, required=True)
    comparison.add_argument("--candidate", type=Path, required=True)
    comparison.add_argument("--reference-config", type=Path, default=BASELINE)
    comparison.add_argument("--candidate-config", type=Path, default=BASELINE)
    comparison.add_argument("--output", type=Path, required=True)
    comparison.add_argument("--final-holdout", action="store_true")
    args = parser.parse_args(argv)
    try:
        manifest, cases = evaluation_inputs(args)
        if args.command == "worksheet":
            write_worksheet(args.output, [case for case in cases if case.split == args.split])
            return 0
        if args.command == "review":
            return review(args, manifest, cases)
        if args.command == "answer-worksheet":
            return write_answer_worksheet(args, manifest, cases)
        if args.command == "compare":
            return compare(args, manifest, cases)
        if args.command == "run":
            select_cases(cases, args.split, final_holdout=args.final_holdout)
        corpus = load_frozen_corpus()
        validate_sources(manifest, cases, corpus, (LOCAL_OUTPUT / "cleaned_pages.jsonl").read_bytes())
        if args.command == "validate":
            print(json.dumps({"version": manifest.version, "splits": dict(Counter(q.split for q in cases)),
                              "categories": dict(Counter(q.category for q in cases)),
                              "review": dict(Counter(q.review for q in cases))}, indent=2))
            return 0
        return run(args, manifest, cases, corpus)
    except ValidationError:
        parser.exit(2, "Evaluation failed: invalid input schema. Check the dataset or command arguments.\n")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Evaluation failed: {exc}\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
