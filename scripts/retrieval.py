"""Run local model setup, schema migration, ingestion or evidence search."""

import argparse
from dataclasses import asdict
import json
import sys
from typing import get_args

from pydantic import ValidationError

from apps.api.app.retrieval.corpus import CorpusError, load_frozen_corpus
from apps.api.app.retrieval.database import DatabaseUnavailable, NoActiveSnapshot, connect, migrate
from apps.api.app.retrieval.embeddings import (
    MODEL_ARTIFACTS, EmbeddingService, InferenceError, InvalidText, ModelUnavailable, resolve_checkpoint,
)
from apps.api.app.retrieval.ingestion import IngestionError, ingest
from apps.api.app.retrieval.service import MetadataFilters, RetrievalMode, RetrievalRequest, RetrievalService, Strategy


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify-corpus", help="Verify frozen inputs, provenance and counts")
    commands.add_parser("setup-model", help="Download and verify the pinned model")
    commands.add_parser("check-model", help="Verify the local model and all frozen runtime token IDs")
    commands.add_parser("migrate", help="Apply pending retrieval database schema migrations")
    ingest_parser = commands.add_parser("ingest", help="Publish the full frozen corpus")
    ingest_parser.add_argument("--batch-size", type=int, default=32)
    ingest_parser.add_argument("--cpu-threads", type=int)
    search = commands.add_parser("search", help="Retrieve cited evidence using one strategy")
    search.add_argument("query")
    search.add_argument("--strategy", choices=get_args(Strategy), required=True)
    search.add_argument("--top-k", type=int, default=5)
    search.add_argument("--mode", choices=get_args(RetrievalMode), default="dense")
    search.add_argument("--configuration-id")
    search.add_argument("--document-id")
    search.add_argument("--document-type")
    search.add_argument("--programme")
    search.add_argument("--cohort")
    search.add_argument("--curriculum-year", type=int)
    search.add_argument("--version-label")
    search.add_argument("--academic-term")
    search.add_argument("--json", action="store_true")
    return parser


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "verify-corpus":
            corpus = load_frozen_corpus()
            result = {
                "snapshot_id": corpus.snapshot_id, "chunk_counts": corpus.counts,
                "artifacts": corpus.specification,
            }
        elif args.command == "migrate":
            with connect() as connection:
                result = migrate(connection)
        elif args.command in {"setup-model", "check-model"}:
            embedder = EmbeddingService()
            if args.command == "setup-model":
                resolve_checkpoint(download=True)
            vector = embedder.embed_query("When do students register for courses?")
            result = {
                "configuration_id": embedder.configuration_id, "model": embedder.configuration,
                "runtime": embedder.runtime, "query_dimension": vector.size,
                "artifacts": MODEL_ARTIFACTS,
            }
            if args.command == "check-model":
                corpus = load_frozen_corpus()
                embedder.verify_document_tokens(
                    [c.embedding_text for c in corpus.chunks], [c.token_count for c in corpus.chunks],
                )
                result["runtime_token_ids_verified"] = corpus.counts
        elif args.command == "ingest":
            result = asdict(ingest(EmbeddingService(args.batch_size, args.cpu_threads)))
        else:
            filters = MetadataFilters(**{name: getattr(args, name) for name in MetadataFilters.model_fields})
            request = RetrievalRequest(query=args.query, strategy=args.strategy, top_k=args.top_k,
                                       configuration_id=args.configuration_id, filters=filters, mode=args.mode)
            retrieved = RetrievalService(EmbeddingService()).retrieve(request)
            if not args.json:
                print(f"Snapshot {retrieved.snapshot_id} | configuration {retrieved.configuration_id}"
                      f" | mode {retrieved.mode}")
                if retrieved.hybrid_config:
                    print(retrieved.hybrid_config.model_dump_json())
                for hit in retrieved.results:
                    if hit.rrf is not None:
                        score = f"{hit.rrf.score:.6f} RRF score"
                    elif hit.lexical_score is not None:
                        score = f"{hit.lexical_score:.6f} ts_rank"
                    else:
                        score = f"{hit.cosine_similarity:.6f} cosine similarity"
                    print(f"\n{hit.rank}. {score} | "
                          f"{hit.document.document_id} | physical pages {', '.join(map(str, hit.pages))}")
                    print(f"   {hit.chunk_id}\n   {hit.document.source_url}")
                    for warning in [hit.document.verification_notes, *hit.warnings, *hit.limitation_ids]:
                        if warning:
                            print(f"   Evidence note: {warning}")
                    print(hit.embedding_text)
                if not retrieved.results:
                    print("No eligible evidence matched the requested scope.")
                print("\nSnapshot limitation IDs:", ", ".join(
                    item["id"] for item in retrieved.limitations["limitations"]))
                return 0
            result = retrieved.model_dump(mode="json")
        # ASCII escapes keep machine output usable on Windows consoles and pipes.
        print(json.dumps(result, indent=2, ensure_ascii=True))
    except IngestionError as exc:
        print(json.dumps({"error": str(exc), "affected_batch_chunk_ids": exc.affected_chunks}), file=sys.stderr)
        return 1
    except ValidationError as exc:
        for item in exc.errors(include_input=False, include_context=False, include_url=False):
            print(f"{'.'.join(map(str, item['loc']))}: {item['msg']}", file=sys.stderr)
        return 1
    except (CorpusError, DatabaseUnavailable, NoActiveSnapshot, ModelUnavailable, InferenceError, InvalidText) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        # Driver, network and file errors can include confidential connection or machine details.
        print(f"{args.command} failed ({type(exc).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
