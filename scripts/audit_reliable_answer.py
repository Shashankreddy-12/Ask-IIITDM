"""Replay the experimental reliability guards against receipt-bound development contexts."""

from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path

from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.coverage import assess_coverage
from apps.api.app.retrieval.corpus import load_frozen_corpus
from apps.api.app.retrieval.service import Evidence, RetrievalResult
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_reranking import verified_trace
from scripts.evaluation.dataset import read_development
from scripts.evaluation.reliable_answer import FrozenSources, run_candidate
from scripts.evaluation.review import historical_citations
from scripts.prepare_semantic_review import CONTEXT_REPLAY, CONTEXT_REPLAY_SHA256

PACKET = LOCAL_OUTPUT / "phase7a-semantic-baseline/review-packet.json"
PACKET_SHA256 = "97a2d0f2395fe988aa13a25bdd89ae8a703a458df11c91afd2ff3a322239a078"
DN09_SHA256 = "aa8e0fea713b64c9c9bef4f8a41032fcccd607bd20b641baa1d345b135438499"


class NoGeneration:
    def generate(self, *_):
        raise AssertionError("A paired guard replay must not attempt generation.")


class SavedContexts:
    def __init__(self):
        self.packet = verified_trace(PACKET, PACKET_SHA256)
        self.replay = verified_trace(CONTEXT_REPLAY, CONTEXT_REPLAY_SHA256)
        self.dn09 = verified_trace(PACKET.parent / "dn09-guard-comparison.json", DN09_SHA256)
        manifest, _ = read_development()
        self.corpus = load_frozen_corpus()
        if (self.packet["dataset_manifest"] != manifest.model_dump(mode="json")
                or self.replay["identity"]["dataset"] != manifest.model_dump(mode="json")
                or self.dn09["phase6_context_capture_sha256"] != CONTEXT_REPLAY_SHA256
                or self.dn09["identity"] != self.packet["identity"]
                or self.packet["corpus_snapshot_id"] != self.corpus.snapshot_id):
            raise ValueError("Saved development contexts do not match the frozen receipts.")
        self.sources = FrozenSources(self.corpus, (LOCAL_OUTPUT / "cleaned_pages.jsonl").read_bytes())

    def context(self, review_id, *, condition=None, mode="tokenizer"):
        record = self.packet["records"][review_id]
        label = record["case"]
        config_id = self.replay["identity"]["embedding_configuration_id"]
        request = AnswerRequest(query=label["question"], filters=label["scope_filters"], configuration_id=config_id)
        if condition is None:
            ranked = record["ranked_top_five"]
            admitted = {key: value["chunk"] for key, value in record["admitted_sources"].items()}
        else:
            run = self.replay["conditions"][condition]
            ranked = run["rankings"][label["case_id"]]["context_input"]
            admitted = run["modes"][mode][label["case_id"]]["admitted"]
        results = [Evidence.model_validate(
            row | {"embedding_text": self.sources.chunks[row["chunk_id"]].embedding_text}
        ) for row in ranked]
        result = RetrievalResult(
            snapshot_id=self.corpus.snapshot_id, configuration_id=config_id, strategy=request.strategy,
            filters=request.filters, limitations=self.corpus.limitations, results=results,
            timings={"query_embedding_ms": 0, "database_search_ms": 0, "end_to_end_ms": 0},
        )
        return request, result, {key: Evidence.model_validate(row) for key, row in admitted.items()}


def historical_guard_result(result, coverage, admitted):
    ids = [citation.evidence_id for citation in result.citations]
    return result.model_copy(update={"qualifications": coverage.qualifications,
                                     "citations": historical_citations(ids, admitted)}).model_dump(mode="json")


def paired_guard_diagnostics(saved):
    dn09 = {}
    for key, condition in saved.dn09["conditions"].items():
        variants = {}
        for mode, trace in condition["guard_traces"].items():
            request, result, admitted = saved.context("P4-DN09", condition=key, mode=mode)
            coverage = assess_coverage(request, result, admitted)
            baseline = coverage.decision
            if bool(baseline) != bool(trace["coverage"]["decision"]) or (
                baseline and baseline.status != trace["coverage"]["decision"]["status"]
            ):
                raise ValueError(f"Saved DN09 guard changed in {key}/{mode}.")
            candidate = run_candidate(request, result, admitted, saved.sources, NoGeneration())
            if candidate.status != "insufficient_evidence" or candidate.claims or candidate.citations:
                raise ValueError(f"DN09 candidate applicability is unresolved in {key}/{mode}.")
            variants[mode] = {
                "baseline_local_decision": asdict(baseline) if baseline else None,
                "candidate_local_result": historical_guard_result(candidate, coverage, admitted),
                "generation_attempted": False,
                "admitted_document_ids": [item.document.document_id for item in admitted.values()],
            }
        dn09[key] = variants
    conflict = {}
    for label, condition in (("original_admitted", None), ("both_statements_admitted", "bge_D")):
        request, result, admitted = saved.context("P4-DL02", condition=condition)
        coverage = assess_coverage(request, result, admitted)
        baseline = coverage.decision
        candidate = run_candidate(request, result, admitted, saved.sources, NoGeneration())
        if candidate.status != "conflicting_evidence" or len(candidate.claims) != (2 if condition else 0):
            raise ValueError("Conflict rendering does not match the admitted statements.")
        conflict[label] = {"baseline_local_decision": asdict(baseline),
                           "candidate_local_result": historical_guard_result(candidate, coverage, admitted),
                           "generation_attempted": False}
    return {"phase4_review_packet_sha256": PACKET_SHA256, "phase6_context_sha256": CONTEXT_REPLAY_SHA256,
            "phase7a_dn09_sha256": DN09_SHA256, "dn09": dn09, "dl02": conflict,
            "scope": "Local guard replay only. No semantic judgments or generated responses."}


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        target = output_path(args.output)
        save(target, paired_guard_diagnostics(SavedContexts()))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Verified 16 DN09 and two DL02 local guard comparisons in {target}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
