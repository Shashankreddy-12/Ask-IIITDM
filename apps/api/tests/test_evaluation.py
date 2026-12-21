"""Phase 4 contracts and hand-computed scores without provider or database access."""

from hashlib import sha256
import json

import pytest

from apps.api.app.answering.generation import Completion, GenerationError
from apps.api.app.retrieval.corpus import Corpus
from apps.api.tests.test_answering import Provider, Retriever, evidence
from scripts.evaluation.dataset import (
    Case, EvidenceAnchor, Manifest, normalize, read_dataset, read_development, select_cases, validate_sources,
    validate_splits,
)
from scripts.evaluation.metrics import covered_units, paired_evidence, score_case, summarize_evidence
from scripts.evaluation.review import Judgment, citation_identity, review_case, summarize_answers
from scripts.evaluation.run import BASELINE, PacedGenerator, load_config, run_case, summarize


def anchor(start=0, end=10, *, page=1, segment=0, text=None):
    return EvidenceAnchor(document_id="faq-2025", page=page, segment=segment,
                          start=start, end=end, anchor=text or "x" * (end - start))


def case(*units, id="P4-DTEST", split="development", query="What documentary rule applies here?",
         target="fixture", outcome="answerable"):
    doc = evidence(1).document
    return Case(id=id, split=split, category="direct" if units else "limitation", query=query,
                answerability=outcome, expected_behavior=["answer" if units else "abstain"],
                reference_answer="Expected documented result.", review="provisional",
                evidence=[{"id": unit, "alternatives": options} for unit, options in units],
                sources={doc.document_id: {"sha256": "b" * 64, "pages": [1, 2],
                         "programme": doc.programme, "cohort": doc.applicable_batches,
                         "version": doc.version_label, "curriculum_year": doc.curriculum_year,
                         "term": doc.academic_term}},
                facts=[{"id": unit, "text": f"Answer component {unit}.", "evidence": [unit]}
                       for unit, _ in units], limitations=[], target_keys=[target],
                justification="The verified fixture states the result.")


def hit(rank, start, end, *, page=1, segment=0, chunk=None):
    item = evidence(rank, pages=(page,), chunk=chunk)
    span = item.sources[0].model_copy(update={"segment": segment, "start": start, "end": end})
    return item.model_copy(update={"sources": [span]})


@pytest.fixture
def synthetic_dataset(tmp_path):
    development = case(("a", [[anchor()]]), query="What documentary deadline applies?", target="development")
    holdout = case(("b", [[anchor(45, 55)]]), id="P4-HTEST", split="holdout",
                   query="Who can attest the registration certificate?", target="holdout")
    manifest = {"schema_version": 1, "version": "synthetic-test", "snapshot_id": load_config(BASELINE)[0].snapshot_id}
    for sample in (development, holdout):
        payload = (sample.model_dump_json() + "\n").encode()
        (tmp_path / f"{sample.split}.jsonl").write_bytes(payload)
        manifest[f"{sample.split}_sha256"] = sha256(payload).hexdigest()
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path


def test_dataset_artifact_pins_and_split_gate(synthetic_dataset):
    manifest, cases = read_development()
    assert manifest.version == "1.0.0-provisional"
    assert len(select_cases(cases, "development")) == 30
    assert sum(q.diagnostic_id is not None for q in cases) == 20
    _, cases = read_dataset(synthetic_dataset)
    assert sum(q.split == "holdout" for q in cases) == 1
    with pytest.raises(ValueError, match="independently approved"):
        select_cases(cases, "holdout", final_holdout=True)
    approved = [q.model_copy(update={"review": "independently_approved", "reviewer": "fixture-reviewer"})
                for q in cases]
    with pytest.raises(ValueError, match="explicit final access"):
        select_cases(approved, "holdout")
    assert len(select_cases(approved, "holdout", final_holdout=True)) == 1


def test_cli_rejects_holdout_before_opening_runtime(monkeypatch, synthetic_dataset):
    from scripts import evaluate

    monkeypatch.setattr(evaluate, "load_frozen_corpus", lambda: pytest.fail("Holdout should fail before loading corpus"))
    out = synthetic_dataset / "holdout.json"
    with pytest.raises(SystemExit) as stopped:
        evaluate.main(["--dataset", str(synthetic_dataset), "run", "--split", "holdout",
                       "--final-holdout", "--output", str(out)])
    assert stopped.value.code == 2 and not out.exists()


def test_development_cli_does_not_parse_holdout(monkeypatch, tmp_path):
    from scripts import evaluate

    parse = Case.model_validate_json
    seen = []

    def developmental(line):
        item = parse(line)
        assert item.split == "development"
        seen.append(item.id)
        return item

    monkeypatch.setattr(Case, "model_validate_json", developmental)
    monkeypatch.setattr(evaluate, "write_worksheet", lambda *args: None)
    assert evaluate.main(["worksheet", "--output", str(tmp_path / "unused.csv")]) == 0
    assert len(seen) == 30
    with pytest.raises(SystemExit, match="2"):
        evaluate.main(["worksheet", "--split", "holdout", "--output", str(tmp_path / "unused.csv")])
    assert len(seen) == 30
    captured = tmp_path / "development.json"
    captured.write_text('{"split":"development"}', encoding="utf-8")
    monkeypatch.setattr(evaluate, "review", lambda args, manifest, cases: 0)
    assert evaluate.main(["review", "--run", str(captured), "--judgments", str(tmp_path / "unused.json"),
                          "--output", str(tmp_path / "unused.json"), "--final-holdout"]) == 0
    assert len(seen) == 60


def test_duplicate_ids_exact_near_questions_and_cross_split_anchors():
    development = case(("main", [[anchor()]]))
    with pytest.raises(ValueError, match="Duplicate question ID"):
        validate_splits([development, development])
    holdout = case(("secondary", [[anchor(4, 12)]]), id="P4-HTEST", split="holdout",
                   query="When is the official annual calendar published?", target="different")
    with pytest.raises(ValueError, match="Shared cross-split"):
        validate_splits([development, holdout])
    variant = holdout.model_copy(update={"query": development.query + " please"})
    with pytest.raises(ValueError, match="cross-split paraphrase"):
        validate_splits([development, variant])
    duplicate = holdout.model_copy(update={"query": development.query.upper() + "!"})
    with pytest.raises(ValueError, match="Exact duplicate"):
        validate_splits([development, duplicate])
    assert normalize("ＡＢＣ–2026") == "abc 2026"


def test_frozen_anchor_validation_rejects_text_scope_and_quarantine():
    q = case(("main", [[anchor(text="0123456789")]]))
    document = evidence(1).document
    page = {"document_id": document.document_id, "sha256": "b" * 64, "page": 1, "status": "ready",
            "warnings": [], "segments": [{"text": "0123456789", "bbox": [0, 0, 1, 1]}]}
    def fixture():
        content = ("\n".join(json.dumps(page | {"page": p}) for p in (1, 2)) + "\n").encode()
        corpus = Corpus({"hashes": {"data/processed/cleaned_pages.jsonl": sha256(content).hexdigest()}},
                        {"limitations": []}, {document.document_id: (document, "b" * 64)}, ())
        manifest = Manifest(schema_version=1, version="test", snapshot_id=corpus.snapshot_id,
                            development_sha256="a" * 64, holdout_sha256="b" * 64)
        return manifest, corpus, content
    def check(label):
        manifest, corpus, content = fixture()
        validate_sources(manifest, [label], corpus, content)
    check(q)
    with pytest.raises(ValueError, match="Evidence anchor mismatch"):
        check(case(("main", [[anchor(text="wrong text")]])))
    source = q.sources[document.document_id].model_copy(update={"programme": "made-up"})
    with pytest.raises(ValueError, match="Invalid scope"):
        check(q.model_copy(update={"sources": {document.document_id: source}}))
    page["status"] = "review"
    with pytest.raises(ValueError, match="Evidence anchor mismatch"):
        check(q)


def test_strict_collective_alternatives_and_no_cross_option_mixing():
    q = case(("main", [[anchor(0, 10), anchor(10, 15, page=2)],
                        [anchor(30, 40), anchor(40, 45, page=2)]]))
    first = hit(1, 0, 5)
    second = hit(2, 5, 10)
    wrong_option = hit(3, 40, 45, page=2)
    assert covered_units([first, second, wrong_option], q.evidence, "collective") == set()
    third = hit(4, 10, 15, page=2)
    assert covered_units([first, second, third], q.evidence, "strict") == set()
    assert covered_units([first, second, third, third], q.evidence, "collective") == {"main"}
    assert covered_units([first, hit(2, 6, 10), third], q.evidence, "collective") == set()
    assert covered_units([hit(1, 40, 52)], q.evidence, "strict") == set()
    alternative = case(("a", [[anchor()], [anchor(30, 40)]]))
    assert covered_units([hit(4, 30, 40)], alternative.evidence, "strict") == {"a"}


def test_hand_calculated_rank_metrics_precision_and_admission_loss():
    q = case(("A", [[anchor()]]), ("B", [[anchor(20, 30)]]))
    ranked = [hit(1, 50, 60), hit(2, 0, 10), hit(3, 0, 10), hit(4, 20, 30)]
    stats = score_case(q, ranked, ranked[2:3], {ranked[0].chunk_id: "irrelevant",
                                               ranked[1].chunk_id: "relevant"}, production_k=4)
    scores = stats["strict"]
    assert scores["at_k"]["1"]["hit"] is False
    assert scores["at_k"]["3"]["recall"] == 0.5
    assert scores["at_k"]["5"]["recall"] == 1
    assert scores["first_rank"] == 2 and scores["reciprocal_rank_at_10"] == 0.5
    assert scores["retrieval_miss"] == [] and scores["admission_loss"] == ["B"]
    assert scores["facts"]["B"]["lost_at_admission"] == ["B"]
    assert stats["retrieval_precision"]["3"] == {
        "relevant": 1, "irrelevant": 1, "unjudged": 1, "judged_precision": 0.5,
    }
    assert stats["context_precision"]["judged_precision"] is None
    shallow = score_case(q, ranked, ranked[2:3], production_k=3)["strict"]
    assert shallow["retrieval_miss"] == ["B"] and shallow["admission_loss"] == []
    aggregate = summarize_evidence([{"evidence": stats}, {"evidence": None}], 10)
    assert aggregate["strict"]["hit_at_k"]["3"] == {"mean": 1, "n": 1}
    assert aggregate["strict"]["mrr_at_10"] == {"mean": 0.5, "n": 1}


def test_multipart_completeness_faithfulness_and_missing_judgments():
    q = case(("A", [[anchor()]]), ("B", [[anchor(20, 30)]]))
    row = {"answer": {"status": "answered"}, "citation_identity": {"ids": ["S1"], "valid": True, "count": 1}}
    result = review_case(q, row, Judgment(reviewer="reviewer", factual_correctness="partial", addressed_fact_ids=["A"],
                                          claims=[{"claim": "Supported A", "supported_by_admitted_evidence": True,
                                                   "citations": {"S1": True}}]))
    assert result["completeness"] == 0.5 and result["faithfulness"] == 1
    assert result["outcome"] == "partially_answered"
    wrong = review_case(q, row, Judgment(reviewer="reviewer", factual_correctness="incorrect",
                                         addressed_fact_ids=["A"]))
    assert wrong["outcome"] == "incorrectly_answered" and wrong["completeness"] == 0.5
    unreviewed = review_case(q, row, None)
    judge = review_case(q, row, Judgment(reviewer="experimental", method="judge", factual_correctness="correct"))
    assert unreviewed == judge and unreviewed["correctness"] is None
    aggregate = summarize_answers([row, row], [result, unreviewed])
    assert aggregate["answer_coverage"]["rate"] == 1
    assert aggregate["correctness_among_answered"] == {"mean": 0, "n": 1}
    paired = [row | {"id": q.id, "oracle": oracle, "category": q.category} for oracle in (False, True)]
    report = summarize(paired, {q.id: q}, 10, {
        q.id + "@oracle": Judgment(reviewer="reviewer", factual_correctness="correct",
                                   addressed_fact_ids=["A", "B"]),
    })
    assert report["overall"]["answers"]["human_reviewed"] == 0
    assert report["oracle_answers"]["outcomes"] == {"fully_answered": 1}
    with pytest.raises(ValueError, match="unknown citations"):
        review_case(q, row, Judgment(reviewer="reviewer", claims=[
            {"claim": "A claim", "supported_by_admitted_evidence": True, "citations": {"S9": True}},
        ]))


@pytest.mark.parametrize("appropriate", [True, False, None])
def test_abstention_and_dependency_failure_counts(appropriate):
    q = case(outcome="withheld")
    judgment = Judgment(reviewer="reviewer", abstention_appropriate=appropriate)
    row = {"answer": {"status": "insufficient_evidence"}, "citation_identity": {"count": 0, "ids": []}}
    result = review_case(q, row, judgment)
    expected = {True: "appropriately_abstained", False: "incorrectly_abstained", None: "abstained_unreviewed"}
    assert result["outcome"] == expected[appropriate]
    failed = {"answer": None, "error": {"stage": "generation", "code": "provider_timeout"}}
    reviewed_failure = review_case(q, failed, judgment)
    assert reviewed_failure["outcome"] == "generation_failure"
    assert summarize_answers([failed, row], [reviewed_failure, result])["successful_responses"] == 1


def test_invalid_inline_citation_and_trusted_identity():
    from apps.api.app.answering.service import AnswerTrace, AnswerService
    from apps.api.app.answering.contracts import AnswerRequest

    trace = AnswerTrace()
    result = AnswerService(Retriever(evidence(1)), Provider()).answer(AnswerRequest(query="Question?"), trace=trace)
    assert citation_identity(result, trace.context.admitted)["valid"]
    tampered = result.model_copy(update={"answer": "Unsupported example [S2]."})
    assert not citation_identity(tampered, trace.context.admitted)["valid"]
    forged = result.citations[0].model_copy(update={"pages": [19]})
    assert not citation_identity(result.model_copy(update={"citations": [forged]}), trace.context.admitted)["valid"]


def test_config_fingerprint_and_fake_service_stage_failures():
    config, fingerprint = load_config(BASELINE)
    config.verify_runtime(config.snapshot_id, config.embedding_configuration_id)
    assert len(fingerprint) == 64
    with pytest.raises(ValueError, match="differs"):
        config.model_copy(update={"prompt_sha256": "b" * 64}).verify_runtime(
            config.snapshot_id, config.embedding_configuration_id)
    q = case(("A", [[anchor()]]))
    retriever = Retriever(evidence(1))
    offline = run_case(q, config, retriever)
    assert offline["answer"] is None and offline["evidence"]["strict"]["admitted"] == ["A"]
    assert run_case(q, config, retriever, generator=Provider())["citation_identity"]["valid"]
    for output, stage in [
        (Completion("{}", "length", 1), "response_validation"),
        (GenerationError("provider_timeout", "Timed out.", 504), "generation"),
    ]:
        row = run_case(q, config, retriever, generator=Provider(output))
        assert row["answer"] is None and row["error"]["stage"] == stage
        assert row["evidence"]["strict"]["admitted"] == ["A"]


def test_pacer_reserves_each_retry_and_respects_allocation(monkeypatch):
    from apps.api.app.answering.contracts import GenerationSettings, TokenUsage
    from apps.api.app.answering import context

    now = [0.]
    def wait(seconds):
        now[0] += seconds
    paced = PacedGenerator(2, 12_000, clock=lambda: now[0], wait=wait)
    monkeypatch.setattr(context, "estimate_input", lambda messages, q: 4500)
    def generate(messages, schema, settings):
        paced._before_retry(0.25)
        return Completion("{}", "stop", 1, TokenUsage(total_tokens=2200), attempts=2)
    monkeypatch.setattr(paced.driver, "generate", generate)
    messages = [{"content": "system"}, {"content": '{"question":"Question?"}'}]
    paced.generate(messages, {}, GenerationSettings())
    assert paced.requests == 2 and now[0] == 62
    assert paced.quota_wait_ms == pytest.approx(61_750)
    assert paced.tokens == 4500 + 1024 + 2200
    with pytest.raises(GenerationError, match="allocation"):
        paced.generate(messages, {}, GenerationSettings())


@pytest.mark.parametrize("change", [
    {"context_budget": 6400}, {"rank_pool_k": 20}, {"production_commit": "b" * 40},
    {"oracle_cases": []},
])
def test_baseline_name_rejects_changed_configuration(tmp_path, change):
    config, digest = load_config(BASELINE)
    from scripts.evaluation.run import configuration_kind

    assert configuration_kind(config, digest) == "phase3_baseline_configuration"
    experiment = tmp_path / "experiment.json"
    experiment.write_text(config.model_copy(update=change).model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="exact approved"):
        load_config(experiment)
    experiment.write_text(config.model_copy(update=change | {"name": "trial"}).model_dump_json(), encoding="utf-8")
    config, digest = load_config(experiment)
    assert configuration_kind(config, digest) == "experiment"


def test_production_sources_checked_against_commit_even_with_index_flags(tmp_path):
    from subprocess import check_output
    from scripts.evaluation.run import verify_production_source

    def git(*args):
        return check_output(["git", *args], cwd=tmp_path)

    git("init", "-q")
    path = tmp_path / "apps/api/app/retrieval/service.py"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"baseline = True\n")
    git("-c", "core.autocrlf=false", "add", "--", "apps")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.org", "commit", "-qm", "Fixture")
    commit = git("rev-parse", "HEAD").decode().strip()
    verify_production_source(commit, tmp_path)
    path.write_bytes(b"baseline = True\r\n")
    verify_production_source(commit, tmp_path)
    git("update-index", "--assume-unchanged", "apps/api/app/retrieval/service.py")
    path.write_bytes(b"baseline = False\n")
    with pytest.raises(ValueError, match="retrieval/service.py"):
        verify_production_source(commit, tmp_path)
    path.write_bytes(b"baseline = True\n")
    path.with_name("added.py").write_bytes(b"# untracked\n")
    with pytest.raises(ValueError, match="added.py"):
        verify_production_source(commit, tmp_path)


def test_paired_denominators_report_both_failed_and_pending_cases():
    cases = {f"P4-D{i}": case(("A", [[anchor()]]), id=f"P4-D{i}") for i in range(1, 5)}
    good = {"evidence": score_case(cases["P4-D1"], [hit(1, 0, 10)], [])}
    missed = {"evidence": score_case(cases["P4-D1"], [hit(1, 50, 55)], [])}
    failed = {"error": {"stage": "retrieval", "code": "expanded_retrieval_unavailable"}}
    ref = dict(zip(cases, [good, good, failed, failed]))
    cand = dict(zip(cases, [missed, {"pending": True}, good, failed]))
    result = paired_evidence(ref, cand, cases, 10, 10)
    assert result["cohort_cases"] == 4 and result["jointly_measured"] == 1
    assert result["reference"]["retrieval_failures"] == 2
    assert result["candidate"]["evidence_case_status"]["pending"] == 1
    assert result["candidate_minus_reference"]["strict"]["hit_at_k"]["5"] == {"mean": -1, "n": 1}
    assert [row["id"] for row in result["unpaired_cases"]] == ["P4-D2", "P4-D3", "P4-D4"]
    with pytest.raises(ValueError, match="same nonempty"):
        paired_evidence(ref, {"P4-D1": good}, cases, 10, 10)


def test_review_lifecycle_and_unjudged_claim_and_citation_denominators():
    q = case(("A", [[anchor()]]), ("B", [[anchor(20, 30)]]))
    row = {"answer": {"status": "answered"},
           "citation_identity": {"ids": ["S1", "S2"], "count": 2, "valid": True}}
    empty = review_case(q, row, Judgment(reviewer="fixture"))
    assert not empty["human_review"] and empty["review_status"] == "submitted_unassessed"
    claims = [{"claim": "Claim one", "supported_by_admitted_evidence": True, "citations": {"S1": True}},
              {"claim": "Claim two", "supported_by_admitted_evidence": None, "citations": {"S2": None}}]
    partial = review_case(q, row, Judgment(reviewer="fixture", factual_correctness="partial",
                                         addressed_fact_ids=["A"], claims=claims))
    claims[1].update(supported_by_admitted_evidence=False, citations={"S2": False})
    full = review_case(q, row, Judgment(reviewer="fixture", factual_correctness="partial",
                                       addressed_fact_ids=["A"], claims=claims, claims_complete=True))
    assert partial["review_status"] == "partially_assessed"
    assert full["review_status"] == "fully_assessed"
    summary = summarize_answers([row] * 3, [empty, partial, full])
    assert [summary["human_submitted"], summary["human_reviewed"], summary["human_fully_assessed"]] == [3, 2, 1]
    denominators = summary["review_denominators"]
    assert denominators["listed_claims_unjudged"] == denominators["listed_citation_links_unjudged"] == 1
    assert denominators["returned_citations_unmapped"] == 2
    assert denominators["dimensions"]["faithfulness"]["unassessed_cases"] == 1


def test_saved_review_checks_exact_trace_and_all_binding_fields(synthetic_dataset, monkeypatch):
    from argparse import Namespace
    from scripts import evaluate
    from scripts.evaluation.artifacts import judgment_binding, load_saved_run
    from scripts.evaluation.run import RecordedRetriever, request_for

    tmp_path = synthetic_dataset
    manifest, cases = read_dataset(synthetic_dataset)
    config, digest = load_config(BASELINE)
    q = cases[0]
    retrieval = Retriever(evidence(1)).retrieve(request_for(q, config)).model_copy(update={
        "snapshot_id": config.snapshot_id, "configuration_id": config.embedding_configuration_id,
    })
    generator = Provider()
    generator.model, generator.provider = config.model, config.provider
    row = run_case(q, config, RecordedRetriever(retrieval), generator=generator)
    payload = {"schema_version": 1, "dataset": manifest.model_dump(), "split": "development",
               "mode": "hosted", "config": config.model_dump(mode="json"),
               "config_sha256": digest, "rows": [row], "remaining": []}
    path = tmp_path / "run.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    _, _, _, identity = load_saved_run(path, BASELINE, manifest, cases)
    assert not identity["reference_cohort"]
    original = tmp_path / "phase4-v1-development-hosted.json"
    original.write_bytes(path.read_bytes())
    with pytest.raises(ValueError, match="pinned receipt"):
        load_saved_run(original, BASELINE, manifest, cases)
    labels = tmp_path / "labels.json"
    output = tmp_path / "summary.json"
    monkeypatch.setattr(evaluate, "LOCAL_OUTPUT", tmp_path)
    args = Namespace(run=path, config=BASELINE, final_holdout=False, judgments=labels, output=output)
    binding = judgment_binding(identity)
    for field in binding:
        labels.write_text(json.dumps(binding | {field: "wrong", "cases": {}}), encoding="utf-8")
        with pytest.raises(ValueError, match="exact run"):
            evaluate.review(args, manifest, cases)
    labels.write_text(json.dumps(binding | {"cases": {}}), encoding="utf-8")
    assert evaluate.review(args, manifest, cases) == 0
    result = json.loads(output.read_bytes())
    assert result["case_reviews"][q.id]["review_status"] == "not_submitted"
    payload["config"]["rank_pool_k"] = 20
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="supplied configuration"):
        load_saved_run(path, BASELINE, manifest, cases)


def test_timing_buckets_and_legacy_trace_missing_production_estimate():
    from types import SimpleNamespace
    from scripts.evaluation.run import case_timing, saved_timing

    production = SimpleNamespace(timings=SimpleNamespace(end_to_end_ms=5))
    expanded = SimpleNamespace(timings=SimpleNamespace(end_to_end_ms=11))
    answer = SimpleNamespace(total_ms=40, retrieval_ms=2)
    timing = case_timing(production, expanded, elapsed=67, generation=20, answer=answer, quota_wait=7)
    assert timing == {"evaluation_elapsed_ms": 67, "production_retrieval_ms": 5, "expanded_retrieval_ms": 11,
                      "generation_ms": 20, "quota_wait_ms": 7, "production_end_to_end_estimate_ms": 36}
    legacy = saved_timing({"oracle": False, "elapsed_ms": 67, "generation_ms": 20,
                           "retrieval_timing_ms": {"end_to_end_ms": 5}})
    assert legacy["expanded_retrieval_ms"] is legacy["production_end_to_end_estimate_ms"] is None


def test_expanded_retrieval_failure_retains_production_timing():
    from apps.api.app.retrieval.database import DatabaseUnavailable

    class FailingExpansion(Retriever):
        def retrieve(self, request):
            if request.top_k == 10:
                raise DatabaseUnavailable("fixture")
            return super().retrieve(request)

    config, _ = load_config(BASELINE)
    q = case(("A", [[anchor()]]))
    row = run_case(q, config, FailingExpansion(evidence(1)))
    assert row["error"] == {"stage": "retrieval", "code": "expanded_retrieval_unavailable"}
    assert row["evidence"] is None and row["timing_ms"]["production_retrieval_ms"] == 0
    assert row["timing_ms"]["expanded_retrieval_ms"] is None
    evidence_summary = summarize([row], {q.id: q}, 10)["overall"]["evidence"]
    assert evidence_summary["retrieval_failures"] == 1
    assert evidence_summary["cases_with_retrieval"] == 0 and evidence_summary["cases_with_expected_units"] == 1
