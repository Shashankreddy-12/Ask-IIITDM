"""Diagnose exact course identifiers on the saved dense + BM25 candidate unions."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
from itertools import zip_longest
import json
from pathlib import Path
import re

from apps.api.app.retrieval.corpus import load_frozen_corpus
from apps.api.app.retrieval.database import DatabaseUnavailable, NoActiveSnapshot, retrieval_connection
from apps.api.app.retrieval.ingestion import _chunk_payload
from apps.api.app.retrieval.service import (
    EVIDENCE_COLUMNS, LEXICAL_CONFIG, MEMBERSHIP_SQL, SCOPE_SQL, MetadataFilters, matches_filters,
)
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_bm25 import load_inputs
from scripts.evaluation.bm25 import NORMALIZE_SQL, require_active
from scripts.evaluation.dataset import read_development, validate_sources
from scripts.evaluation.metrics import covered_units
from scripts.evaluation.run import BASELINE, load_config

PHASE51_SHA256 = "3d7e4c3a8858e9f3e68b6658ee35c3ce47192b79b24ab9c7563f78a17bd01b7b"
MAX_ADDITIONS = 4
COURSE_CODE = re.compile(r"(?:[0-9]{2}|[0-9]{4})?[a-z]{2,5}[0-9]{3,4}")
EXACT_SQL = f"""
    WITH query AS (
        SELECT string_agg(array_to_tsvector(ARRAY[lexeme])::text, ' | '
                          ORDER BY lexeme COLLATE "C")::tsquery AS terms
        FROM unnest(%(identifiers)s::text[]) AS terms(lexeme)
    )
    SELECT {EVIDENCE_COLUMNS},
           ARRAY(SELECT lexeme FROM unnest(%(identifiers)s::text[]) AS identifiers(lexeme)
                 WHERE lexeme = ANY(tsvector_to_array(c.search_vector))
                 ORDER BY lexeme COLLATE "C") AS matched_identifiers
    {MEMBERSHIP_SQL}
    CROSS JOIN query
    {SCOPE_SQL}
      AND c.search_vector @@ query.terms
"""


def course_codes(lexemes):
    """Find whole, already-normalized contiguous course-code-shaped lexemes."""
    return sorted({term for term in lexemes if COURSE_CODE.fullmatch(term)})


def select_additions(baseline_ids, matches):
    """Take one turn per identifier in lexical order, with stable chunk-ID ties."""
    seen = set(baseline_ids)
    by_term = {}
    for chunk_id in sorted(matches):
        if chunk_id not in seen:
            for term in matches[chunk_id]:
                by_term.setdefault(term, []).append(chunk_id)
    added = []
    for turn in zip_longest(*(by_term[term] for term in sorted(by_term))):
        for chunk_id in turn:
            if chunk_id is not None and chunk_id not in seen:
                added.append(chunk_id)
                seen.add(chunk_id)
                if len(added) == MAX_ADDITIONS:
                    return added
    return added


def exact_matches(db, query, filters, snapshot_id, strategy, chunks, *, expected_lexemes=None, explain=False):
    lexemes = db.execute(NORMALIZE_SQL, (LEXICAL_CONFIG.text_search_configuration, query)).fetchone()["terms"]
    if expected_lexemes is not None and lexemes != expected_lexemes:
        raise ValueError("Live normalized lexemes differ from the Phase 5.1 trace.")
    identifiers = course_codes(lexemes)
    if not identifiers:
        return identifiers, {}, None
    params = filters.model_dump() | {"snapshot_id": snapshot_id, "strategy": strategy, "identifiers": identifiers}
    matches = {}
    for row in db.execute(EXACT_SQL, params):
        chunk = chunks.get(row["chunk_id"])
        if chunk is None or not matches_filters(chunk.document, filters) or (
            row["sha256"], row["strategy"], row["embedding_text"], row["token_count"],
            row["metadata"], row["provenance"],
        ) != (
            chunk.sha256, chunk.strategy, chunk.embedding_text, chunk.token_count,
            chunk.document.model_dump(mode="json"), _chunk_payload(chunk),
        ):
            raise ValueError(f"Exact match scope or provenance differs from the freeze for {row['chunk_id']}.")
        matches[chunk.chunk_id] = row["matched_identifiers"]
    plan = None
    if explain:
        plan = db.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + EXACT_SQL, params).fetchone()["QUERY PLAN"][0]
    return identifiers, dict(sorted(matches.items())), plan


def load_comparison(phase5, phase51, manifest, cases):
    _, phase51_plan_hash, phase5_plan, _ = load_inputs(phase5)
    raw = phase51.read_bytes()
    if sha256(raw).hexdigest() != PHASE51_SHA256:
        raise ValueError("Supply the original receipt-verified Phase 5.1 comparison.")
    run = json.loads(raw)
    identity = run["identity"]
    config, baseline_hash = load_config(BASELINE)
    if not run["verified"] or (
        identity["split"], identity["dataset"], identity["plan_sha256"], identity["baseline_configuration_sha256"],
        identity["snapshot_id"], identity["strategy"], identity["embedding_configuration_id"], identity["candidate_depth"],
    ) != (
        "development", manifest.model_dump(), phase51_plan_hash, baseline_hash,
        config.snapshot_id, config.strategy, config.embedding_configuration_id, phase5_plan.candidate_depth,
    ) or any(set(run["rows"][mode]) != cases.keys() for mode in ("dense", "bm25", "hybrid_bm25")):
        raise ValueError("Phase 5.1 identity or development cohort drift.")
    return run, config


def compare_case(case, run, chunks, identifiers, matches):
    case_id = case.id
    rows = {mode: run["rows"][mode][case_id] for mode in ("dense", "bm25", "hybrid_bm25")}
    if any(row["error"] for row in rows.values()):
        raise ValueError(f"The Phase 5.1 comparison lacks a measured union for {case_id}.")
    arms = {mode: [hit["chunk_id"] for hit in rows[mode]["ranked"]] for mode in ("dense", "bm25")}
    if arms != rows["hybrid_bm25"]["candidate_ids"] or any(len(ids) > run["identity"]["candidate_depth"]
                                                          for ids in arms.values()):
        raise ValueError(f"The Phase 5.1 candidate pools disagree for {case_id}.")
    baseline = list(dict.fromkeys(arms["dense"] + arms["bm25"]))
    if any(not matches_filters(chunks[key].document, case.filters) for key in baseline):
        raise ValueError(f"The Phase 5.1 union contains out-of-scope chunks for {case_id}.")
    added = select_additions(baseline, matches)
    coverage = {}
    for matching in ("strict", "collective"):
        original = covered_units([chunks[key] for key in baseline], case.evidence, matching)
        augmented = covered_units([chunks[key] for key in baseline + added], case.evidence, matching)
        saved = {unit for unit, stages in run["coverage"][case_id][matching].items() if stages["bm25_union"]}
        if original != saved:
            raise ValueError(f"The Phase 5.1 baseline unit coverage did not reproduce for {case_id}.")
        coverage[matching] = {
            "baseline": sorted(original), "augmented": sorted(augmented), "gained": sorted(augmented - original),
            "remaining_misses": sorted({unit.id for unit in case.evidence} - augmented),
        }
    return {
        "id": case_id, "filters": case.filters.model_dump(exclude_none=True),
        "identifiers": identifiers, "expected_units": [unit.id for unit in case.evidence],
        "baseline_ids": baseline, "added_ids": added, "augmented_ids": baseline + added,
        "exact_matches": matches, "already_in_baseline": sorted(set(matches) & set(baseline)),
        "omitted_at_cap": sorted(set(matches) - set(baseline) - set(added)), "coverage": coverage,
    }


def summarize(rows):
    groups = {
        "all": rows,
        "no_identifiers": [row for row in rows if not row["identifiers"]],
        "one_identifier": [row for row in rows if len(row["identifiers"]) == 1],
        "multiple_identifiers": [row for row in rows if len(row["identifiers"]) > 1],
    }
    return {name: {
        "cases": len(group),
        "expected_units": sum(len(row["expected_units"]) for row in group),
        "queries_with_additions": sum(bool(row["added_ids"]) for row in group),
        "added_candidates": sum(len(row["added_ids"]) for row in group),
        "already_in_baseline": sum(len(row["already_in_baseline"]) for row in group),
        "omitted_at_cap": sum(len(row["omitted_at_cap"]) for row in group),
        "coverage": {matching: {
            stage: sum(len(row["coverage"][matching][stage]) for row in group)
            for stage in ("baseline", "augmented", "gained", "remaining_misses")
        } for matching in ("strict", "collective")},
    } for name, group in groups.items()}


def run(args):
    target = output_path(args.output)
    manifest, cases = read_development()
    baseline, config = load_comparison(args.phase5, args.phase51, manifest, {case.id: case for case in cases})
    corpus = load_frozen_corpus()
    validate_sources(manifest, cases, corpus, (LOCAL_OUTPUT / "cleaned_pages.jsonl").read_bytes())
    if corpus.snapshot_id != config.snapshot_id:
        raise ValueError("The frozen corpus differs from the pinned comparison.")
    chunks = {chunk.chunk_id: chunk for chunk in corpus.chunks if chunk.strategy == config.strategy}
    started = datetime.now(timezone.utc).isoformat()
    rows = []
    with retrieval_connection() as db, db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        snapshot = require_active(db, config.embedding_configuration_id, config.snapshot_id)
        if (snapshot["specification"], snapshot["limitations"]) != (corpus.specification, corpus.limitations):
            raise ValueError("The active snapshot metadata differs from the freeze.")
        database = db.execute("SELECT current_setting('server_version') AS postgres").fetchone()
        for case in cases:
            lexemes = baseline["rows"]["bm25"][case.id]["lexemes"]
            identifiers, matches, _ = exact_matches(db, case.query, case.filters, config.snapshot_id,
                                                   config.strategy, chunks, expected_lexemes=lexemes)
            rows.append(compare_case(case, baseline, chunks, identifiers, matches))
        # The pinned cohort may have no multi-code case. Exercise all its observed codes
        # together in a separate, unlabeled probe on the same database view.
        probe_query = " ".join(sorted({term for row in rows for term in row["identifiers"]}))
        probe = None
        if probe_query:
            terms, neighbors, plan = exact_matches(db, probe_query, MetadataFilters(), config.snapshot_id,
                                                  config.strategy, chunks, explain=True)
            probe_added = select_additions([], neighbors)
            probe = {"query": probe_query, "identifiers": terms, "exact_matches": neighbors, "added_ids": probe_added,
                     "omitted_at_cap": sorted(set(neighbors) - set(probe_added)), "plan": plan}
    matched_ids = {key for row in rows for key in row["exact_matches"]}
    if probe:
        matched_ids.update(probe["exact_matches"])
    save(target, {
        "identity": {
            "name": "phase5-exact-identifier-diagnostic", "started_utc": started, "split": "development",
            "dataset": manifest.model_dump(), "snapshot_id": config.snapshot_id, "strategy": config.strategy,
            "configuration_id": config.embedding_configuration_id, "phase51_sha256": PHASE51_SHA256,
            "phase5_primary_sha256": baseline["identity"]["phase5_primary_sha256"], "database": database,
            "source_sha256": sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            "identifier_pattern": COURSE_CODE.pattern, "max_additions": MAX_ADDITIONS,
        },
        "rows": rows, "summary": summarize(rows), "multi_identifier_probe": probe,
        "exact_chunk_provenance": {key: chunks[key].model_dump(mode="json", exclude={"embedding_text"})
                                  for key in sorted(matched_ids)},
    })
    print(f"Saved {target}")
    return 0


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--phase5", type=Path, default=LOCAL_OUTPUT / "phase5-primary.json")
    parser.add_argument("--phase51", type=Path, default=LOCAL_OUTPUT / "phase51-bm25-comparison.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (DatabaseUnavailable, NoActiveSnapshot, OSError, KeyError, ValueError) as exc:
        parser.exit(2, f"Identifier diagnostic failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
