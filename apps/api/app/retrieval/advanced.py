"""Opt-in runtime advanced retrieval: dense + BM25 RRF + exact identifiers + cross-encoder reranking.

Self-contained under apps/api/app so serving containers do not depend on scripts/evaluation.
"""

from collections import Counter
from hashlib import sha256
from itertools import zip_longest
from math import fsum, isfinite, log1p
from pathlib import Path
import re
from threading import Lock
from time import perf_counter
from typing import Protocol, Sequence

import numpy as np

from .database import NoActiveSnapshot, connect, retrieval_connection
from .embeddings import CACHE, EmbeddingService, InvalidText, validate_text, validate_vectors
from .fusion import HybridConfig, fuse, unique_ranks
from .service import (
    EVIDENCE_COLUMNS,
    LEXICAL_CONFIG,
    MEMBERSHIP_SQL,
    SCOPE_SQL,
    SEARCH_SQL,
    FusionScores,
    HybridCandidates,
    RetrievalRequest,
    RetrievalResult,
    RetrievalTiming,
    _evidence,
)

MAX_IDENTIFIER_ADDITIONS = 4
COURSE_CODE_PATTERN = re.compile(r"(?:[0-9]{2}|[0-9]{4})?[a-z]{2,5}[0-9]{3,4}")
DEFAULT_RERANKER_MODEL = "BAAI/bge-reranker-base"
DEFAULT_RERANKER_REVISION = "2cfc18c9415c912f9d8155881c133215df768a70"
DEFAULT_RERANKER_ARTIFACTS = {
    "config.json": "289adf7ada1eb6b4afa7589a48a032d45a076cf2e46dcdb3b4cabc33be14f708",
    "model.safetensors": "ced967c45fd1902eb92716c9ceeca7c95a936770ea9db611f5a841b926e33fbd",
    "sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
    "special_tokens_map.json": "d5469a60db23249c7f8945013d78df30b44b6bf686c6bb4740f4223f77b1b535",
    "tokenizer.json": "9eb652ac4e40cc093272bbbe0f55d521cf67570060227109b5cdc20945a4489e",
    "tokenizer_config.json": "a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b",
}

ACTIVE_SNAPSHOT_SQL = """
    SELECT s.snapshot_id, s.limitations
    FROM retrieval.active_snapshots AS a JOIN retrieval.snapshots AS s USING (snapshot_id)
    WHERE a.configuration_id = %s
"""
SCOPE_IDS_SQL = f"SELECT c.chunk_id {MEMBERSHIP_SQL} {SCOPE_SQL}"
NORMALIZE_SQL = "SELECT tsvector_to_array(to_tsvector(%s::regconfig, %s)) AS terms"
BM25_CORPUS_SQL = f"""
    SELECT {EVIDENCE_COLUMNS},
           (SELECT coalesce(jsonb_object_agg(lexeme, frequency), '{{}}'::jsonb)
            FROM (
                SELECT lexeme, count(*) AS frequency
                FROM ts_debug(%(text_config)s::regconfig, c.embedding_text) AS token
                CROSS JOIN LATERAL unnest(token.lexemes) AS terms(lexeme)
                GROUP BY lexeme
            ) AS occurrences) AS parsed_counts
    {MEMBERSHIP_SQL}
    WHERE m.snapshot_id = %(snapshot_id)s AND c.strategy = %(strategy)s
"""
EXACT_IDENTIFIER_SQL = f"""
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


def course_codes(lexemes: Sequence[str]) -> list[str]:
    """Return sorted unique course-code-shaped normalized lexemes."""
    return sorted({term for term in lexemes if COURSE_CODE_PATTERN.fullmatch(term)})


def select_identifier_additions(
    baseline_ids: Sequence[str],
    matches: dict[str, list[str]],
    *,
    max_additions: int = MAX_IDENTIFIER_ADDITIONS,
) -> list[str]:
    """Select up to max_additions unseen chunks round-robin across matched identifiers."""
    seen = set(baseline_ids)
    by_term: dict[str, list[str]] = {}
    for chunk_id in sorted(matches):
        if chunk_id not in seen:
            for term in matches[chunk_id]:
                by_term.setdefault(term, []).append(chunk_id)
    added: list[str] = []
    for turn in zip_longest(*(by_term[term] for term in sorted(by_term))):
        for chunk_id in turn:
            if chunk_id is not None and chunk_id not in seen:
                added.append(chunk_id)
                seen.add(chunk_id)
                if len(added) == max_additions:
                    return added
    return added


class BM25Index:
    """In-memory BM25 over normalized PostgreSQL English lexeme counts for one snapshot+strategy."""

    def __init__(self, frequencies: dict[str, dict[str, int]], *, k1: float = 1.2, b: float = 0.75):
        if k1 <= 0 or not 0 <= b <= 1:
            raise ValueError("Invalid BM25 parameters.")
        self.k1 = k1
        self.b = b
        self.frequencies = frequencies
        self.lengths = {chunk_id: sum(counts.values()) for chunk_id, counts in frequencies.items()}
        self.dfs = Counter(term for counts in frequencies.values() for term in counts)
        self.n = len(frequencies)
        self.avgdl = sum(self.lengths.values()) / self.n if self.n else 0.0

    def rank(self, terms: Sequence[str], eligible_ids: Sequence[str]) -> list[tuple[str, float]]:
        idfs = {
            term: log1p((self.n - self.dfs[term] + 0.5) / (self.dfs[term] + 0.5))
            for term in sorted(set(terms))
            if term in self.dfs
        }
        if not idfs:
            return []
        ranked: list[tuple[str, float]] = []
        for chunk_id in eligible_ids:
            counts = self.frequencies.get(chunk_id)
            if not counts:
                continue
            norm = self.k1 * (1.0 - self.b + self.b * self.lengths[chunk_id] / self.avgdl) if self.avgdl else self.k1
            score = fsum(
                idf * (counts[term] * (self.k1 + 1.0) / (counts[term] + norm))
                for term, idf in idfs.items()
                if term in counts
            )
            if score > 0:
                ranked.append((chunk_id, score))
        return sorted(ranked, key=lambda hit: (-hit[1], hit[0]))


class Reranker(Protocol):
    def score_pairs(self, query: str, texts: Sequence[str]) -> list[float]: ...


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


class LocalBGEReranker:
    """Lazy, receipt-verified local BGE cross-encoder for runtime reranking."""

    def __init__(
        self,
        *,
        device: str = "cpu",
        batch_size: int = 4,
        max_length: int = 512,
        cache: Path = CACHE,
        model: str = DEFAULT_RERANKER_MODEL,
        revision: str = DEFAULT_RERANKER_REVISION,
        artifacts: dict[str, str] | None = None,
    ):
        if device not in ("cpu", "cuda"):
            raise ValueError("Reranker device must be 'cpu' or 'cuda'.")
        self.device = device
        self.batch_size = batch_size
        self.max_length = max_length
        self.cache = cache
        self.model_name = model
        self.revision = revision
        self.artifacts = artifacts or DEFAULT_RERANKER_ARTIFACTS
        self._lock = Lock()
        self._tokenizer = None
        self._model = None
        self._target = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            from huggingface_hub import snapshot_download
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            target = self.device
            if target == "cuda" and not torch.cuda.is_available():
                raise RuntimeError("CUDA requested for reranker but is unavailable.")
            directory = Path(snapshot_download(
                self.model_name, revision=self.revision, cache_dir=self.cache,
                token=False, local_files_only=True, allow_patterns=list(self.artifacts),
            ))
            if directory.name != self.revision or any(
                not (directory / name).is_file() or _file_sha256(directory / name) != digest
                for name, digest in self.artifacts.items()
            ):
                raise RuntimeError("Local reranker checkpoint differs from the pinned receipt.")
            torch.set_float32_matmul_precision("highest")
            if target == "cuda":
                torch.backends.cuda.matmul.allow_tf32 = False
                torch.backends.cudnn.allow_tf32 = False
            tokenizer = AutoTokenizer.from_pretrained(
                directory, use_fast=True, local_files_only=True, trust_remote_code=False,
            )
            model = AutoModelForSequenceClassification.from_pretrained(
                directory, dtype=torch.float32, use_safetensors=True,
                local_files_only=True, trust_remote_code=False,
            ).to(target).eval()
            if model.config.num_labels != 1 or model.config.max_position_embeddings < self.max_length:
                raise RuntimeError("Incompatible cross-encoder architecture.")
            self._tokenizer = tokenizer
            self._model = model
            self._target = target

    def score_pairs(self, query: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        self._ensure_loaded()
        import torch

        scores: list[float] = []
        for offset in range(0, len(texts), self.batch_size):
            group = list(texts[offset:offset + self.batch_size])
            batch = self._tokenizer(
                [query] * len(group), group, max_length=self.max_length,
                truncation="only_second", padding=True, return_tensors="pt",
            )
            batch = {key: tensor.to(self._target) for key, tensor in batch.items()}
            with torch.inference_mode():
                logits = self._model(**batch).logits
                if logits.shape != (len(group), 1):
                    raise RuntimeError("Unexpected cross-encoder logit shape.")
                values = logits[:, 0].cpu().tolist()
            if not all(isfinite(value) for value in values):
                raise RuntimeError("Non-finite cross-encoder score.")
            scores.extend(float(value) for value in values)
        return scores


def promote_identifier_matches(
    pool_rows: list[dict],
    exact_matches: dict[str, list[str]],
    *,
    max_promoted: int = MAX_IDENTIFIER_ADDITIONS,
) -> list[dict]:
    """Stably promote up to max_promoted exact-identifier matches ahead of non-exact hits."""
    if not exact_matches or max_promoted <= 0:
        return pool_rows
    promoted = [row for row in pool_rows if row["chunk_id"] in exact_matches][:max_promoted]
    promoted_ids = {row["chunk_id"] for row in promoted}
    return promoted + [row for row in pool_rows if row["chunk_id"] not in promoted_ids]


def prioritize_sources(query: str, rows: list[dict], eligible: Sequence[str], corpus: dict) -> list[dict]:
    """Reserve one slot per matching source rule, then preserve hybrid order."""
    from .course_tables import candidate_rows, course_scope
    from ..structured import route_for, structured_hits
    from ..policy import policy_clauses, policy_topic

    route = route_for(query)
    if route:
        hits = structured_hits(route, eligible, corpus)
        if hits:
            return hits
    if policy_topic(query):
        ranked = {row["chunk_id"]: row for row in rows}
        candidates = [(cid, corpus[cid]["metadata"]["document_id"], corpus[cid]["embedding_text"])
                      for cid in dict.fromkeys([*ranked, *sorted(eligible)]) if cid in corpus]
        matches = dict(policy_clauses(query, candidates))
        if matches:
            promoted = {cid: ranked.get(cid, corpus[cid] | {"lexical_score": None, "rrf": None})
                        for cid in matches}
            return list((promoted | ranked).values())
    scope = course_scope(query)
    if scope:
        ranked = {row["chunk_id"]: row for row in rows}
        tables = {}
        for cid in dict.fromkeys([*ranked, *sorted(eligible)]):
            row = corpus[cid]
            doc = row["metadata"]["document_id"]
            if doc not in tables and next(candidate_rows(query, doc, row["embedding_text"], scope), None):
                tables[doc] = ranked.get(cid, row | {"lexical_score": None, "rrf": None})
        if tables:
            return list(tables.values())
    rules = []
    q = query.casefold()
    if re.search(r"\b(?:holidays?|days? off)\b", q):
        events = set(re.findall(r"[a-z]{4,}", q)) - {
            "have", "holiday", "holidays", "days", "just", "when", "what", "this", "that", "does",
        }
        if events:
            rules.append(("calendar-", r"\b(?:" + "|".join(sorted(events)) + r")\b"))
    if re.search(r"\bcourse reg(?:istration)?\b", q) and re.search(r"\b(?:when|week|start|date)\b", q):
        rules.append(("calendar-", r"semester course registration week"))
    if re.search(r"\bend[ -]?sem(?:s|ester)?\b", q) and re.search(r"\b(?:when|ending|last|date)\b", q):
        rules.append(("calendar-", r"end semester examination\n\d{4}-\d\d-\d\d .*"))
    if re.search(r"\bnptel\b", q):
        if re.search(r"cgpa|sgpa|grade|marks?|\bh\b", q):
            rules.append(("faq-", r"only credits earned from NPTEL"))
        if re.search(r"credit|transfer|limit|cap", q):
            rules.append(("faq-", r"maximum of only \d+ credits can be transferred from NPTEL"))
    if re.search(r"\batt\w*ance\b|\battendnce\b|medical form|medical leave", q):
        rules.append(("attendance-", r"attendance, leave"))
    if re.search(r"make[ -]?up exam|supplementary", q):
        rules.append(("faq-", r"make-up and supplementary"))
    if "supplementary" in q:
        rules.append(("calendar-", r"supplementary exam.*final years"))
        rules.append(("calendar-", r"supplementary examination week"))
    if "credit" in q and re.search(r"graduat|total|degree", q):
        # Each curriculum can have its own table layout and admission cohort.
        if "smart manufacturing" in q:
            rules.extend([("bt-sm-", r"^total \|.*\| 100\s*$"),
                          ("bt-sm-", r"\| total .*\| 100\.0 \|")])
        rules.append(("faq-", r"one more semester to complete"))
    academic_query = bool(rules)
    payment = re.search(r"\b(?:receipt|qfix|fee payment|payment receipt)\b", q)
    if payment:
        rules.append(("freshers-", r"qfix|fee payment|institute fee:"))
        rules.append(("registration-", r"remitted the fees"))
    club = re.search(r"\b(?:join|interview|recruitment)\b", q) and re.search(r"\bclubs?\b", q)
    if club:
        rules.append(("freshers-", r"technical clubs"))
        rules.append(("freshers-", r"manages clubs"))
    directory_only = (payment or club or "moodle" in q) and not academic_query and not re.search(
        r"registration|enrol|elective", q,
    )
    if "moodle" in q:
        rules.append(("freshers-", r"computer centre"))
    if re.search(r"open electives?|electve|moodle|add/\s*drop|registration", q):
        rules.append(("registration-", r"add/drop"))
    if "prerequisite" in q:
        rules.append(("faq-", r"consent of the teacher"))
    if "open elective" in q:
        rules.append(("faq-", r"any elective from any year"))
    if "add/drop" in q.replace(" ", ""):
        rules.append(("faq-", r"closing date of the add/drop"))
    if not rules:
        return rows

    # Only consider chunks in the filtered snapshot. Prefer the existing hybrid
    # ranking when multiple terms contain the same policy.
    ranked = {row["chunk_id"]: row for row in rows}
    candidates = dict.fromkeys([*ranked, *sorted(eligible)])
    selected = {}
    for prefix, pattern in rules:
        for cid in candidates:
            row = corpus[cid]
            if not row["metadata"]["document_id"].startswith(prefix):
                continue
            if re.search(pattern, row["embedding_text"], re.I | re.M):
                selected[cid] = ranked.get(cid, row | {"lexical_score": None, "rrf": None})
                break
    # A directory or payment link is useful only for that narrow lookup.
    # Do not fill remaining slots with unrelated forms or engineering syllabi.
    if selected and directory_only:
        return list(selected.values())
    if "smart manufacturing" in q and "credit" in q and selected:
        ranked = {
            cid: row for cid, row in ranked.items()
            if row["metadata"]["document_id"].startswith(("bt-sm-", "faq-", "btech-"))
        }
    return list((selected | ranked).values())


class AdvancedRetrievalService:
    """Advanced runtime retriever: dense + BM25 RRF + exact-identifier promotion (optional reranker)."""

    def __init__(
        self,
        embedder: EmbeddingService,
        connection_factory=connect,
        *,
        hybrid_config: HybridConfig | None = None,
        reranker: Reranker | None = None,
        promote_exact_identifiers: bool = True,
        prioritize_policies: bool = False,
        section_context: bool = False,
        bm25_k1: float = 1.2,
        bm25_b: float = 0.75,
        max_identifier_additions: int = MAX_IDENTIFIER_ADDITIONS,
    ):
        self.embedder = embedder
        self.connection_factory = connection_factory
        self.hybrid_config = hybrid_config or HybridConfig()
        self.reranker = reranker
        self.promote_exact_identifiers = promote_exact_identifiers
        self.prioritize_policies = prioritize_policies
        self.section_context = section_context
        self.bm25_k1 = bm25_k1
        self.bm25_b = bm25_b
        self.max_identifier_additions = max_identifier_additions
        self._cache_lock = Lock()
        self._bm25_cache: dict[tuple[str, str], tuple[BM25Index, dict[str, dict]]] = {}

    def _get_bm25(self, connection, snapshot_id: str, strategy: str) -> tuple[BM25Index, dict[str, dict]]:
        key = (snapshot_id, strategy)
        with self._cache_lock:
            cached = self._bm25_cache.get(key)
        if cached is not None:
            return cached
        records = connection.execute(BM25_CORPUS_SQL, {
            "snapshot_id": snapshot_id, "strategy": strategy,
            "text_config": LEXICAL_CONFIG.text_search_configuration,
        }).fetchall()
        rows: dict[str, dict] = {}
        frequencies: dict[str, dict[str, int]] = {}
        for record in records:
            chunk_id = record["chunk_id"]
            rows[chunk_id] = {name: record[name] for name in (
                "chunk_id", "sha256", "strategy", "embedding_text", "token_count", "provenance", "metadata",
            )}
            frequencies[chunk_id] = record["parsed_counts"]
        index = BM25Index(frequencies, k1=self.bm25_k1, b=self.bm25_b)
        with self._cache_lock:
            self._bm25_cache[key] = (index, rows)
        return index, rows

    def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        start = perf_counter()
        configuration_id = request.configuration_id or self.embedder.configuration_id
        if configuration_id != self.embedder.configuration_id:
            raise InvalidText("Requested configuration is incompatible with the loaded model.")
        vector = np.asarray(self.embedder.embed_query(request.query))
        validate_vectors(vector[None, ...], 1)
        embedded = perf_counter()

        with retrieval_connection(self.connection_factory, vector=True) as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = connection.execute(ACTIVE_SNAPSHOT_SQL, (configuration_id,)).fetchone()
            if snapshot is None:
                raise NoActiveSnapshot("No active corpus snapshot for this embedding configuration.")
            snapshot_id = snapshot["snapshot_id"]
            scope = request.filters.model_dump() | {"snapshot_id": snapshot_id, "strategy": request.strategy}
            search_started = perf_counter()

            dense_rows = connection.execute(SEARCH_SQL, scope | {
                "embedding": vector, "configuration_id": configuration_id,
                "top_k": self.hybrid_config.dense_pool,
            }).fetchall()
            bm25_index, corpus_rows = self._get_bm25(connection, snapshot_id, request.strategy)
            lexemes = connection.execute(
                NORMALIZE_SQL, (LEXICAL_CONFIG.text_search_configuration, request.query),
            ).fetchone()["terms"]
            eligible_ids = [row["chunk_id"] for row in connection.execute(SCOPE_IDS_SQL, scope)]
            bm25_ranking = bm25_index.rank(lexemes, eligible_ids)[:self.hybrid_config.lexical_pool]
            lexical_rows = [corpus_rows[cid] | {"lexical_score": score} for cid, score in bm25_ranking]

            dense_ranks = unique_ranks(dense_rows)
            lexical_ranks = unique_ranks(lexical_rows)
            fused = fuse(dense_ranks, lexical_ranks, self.hybrid_config)
            fused_ids = [hit.row["chunk_id"] for hit in fused]

            identifiers = course_codes(lexemes)
            exact_rows: dict[str, dict] = {}
            exact_matches: dict[str, list[str]] = {}
            if identifiers:
                for row in connection.execute(EXACT_IDENTIFIER_SQL, scope | {"identifiers": identifiers}):
                    exact_rows[row["chunk_id"]] = row
                    exact_matches[row["chunk_id"]] = row["matched_identifiers"]
            added_ids = select_identifier_additions(
                fused_ids, exact_matches, max_additions=self.max_identifier_additions,
            )
            search_ms = (perf_counter() - search_started) * 1000

        pool_rows: list[dict] = []
        for hit in fused:
            pool_rows.append(hit.row | {
                "lexical_score": hit.lexical.row["lexical_score"] if hit.lexical else None,
                "rrf": FusionScores(
                    dense_rank=hit.dense.rank if hit.dense else None,
                    lexical_rank=hit.lexical.rank if hit.lexical else None,
                    dense_contribution=float(hit.dense_contribution),
                    lexical_contribution=float(hit.lexical_contribution),
                    score=float(hit.score),
                ),
            })
        for chunk_id in added_ids:
            pool_rows.append(exact_rows[chunk_id] | {"lexical_score": None, "rrf": None})

        if self.reranker is not None and pool_rows:
            validate_text(request.query)
            scores = self.reranker.score_pairs(request.query, [row["embedding_text"] for row in pool_rows])
            if len(scores) != len(pool_rows):
                raise RuntimeError("Reranker did not return one score per candidate.")
            pool_rows = [
                row for _, row in sorted(zip(scores, pool_rows), key=lambda pair: (-pair[0], pair[1]["chunk_id"]))
            ]
        elif self.promote_exact_identifiers and exact_matches:
            pool_rows = promote_identifier_matches(
                pool_rows, exact_matches, max_promoted=self.max_identifier_additions,
            )

        curriculum = None
        if self.section_context:
            from .curriculum import curriculum_lookup
            from .sections import expand_sections
            if request.strategy == "structured":
                curriculum = curriculum_lookup(request.query, (corpus_rows[cid] for cid in eligible_ids), request.top_k)
            if curriculum:
                pool_rows = [corpus_rows[cid] for cid in curriculum.chunks]
            else:
                pool_rows = expand_sections(request.query, pool_rows, eligible_ids, corpus_rows)
        elif self.prioritize_policies and not identifiers:
            pool_rows = prioritize_sources(request.query, pool_rows, eligible_ids, corpus_rows)
        final_rows = pool_rows[:request.top_k]
        results = _evidence(final_rows, snapshot["limitations"])
        return RetrievalResult(
            curriculum=curriculum,
            snapshot_id=snapshot_id,
            configuration_id=configuration_id,
            limitations=snapshot["limitations"],
            strategy=request.strategy,
            filters=request.filters,
            mode="hybrid",
            top_k=request.top_k,
            results=results,
            lexical_config=LEXICAL_CONFIG,
            hybrid_config=self.hybrid_config,
            hybrid_candidates=HybridCandidates(dense=list(dense_ranks), lexical=list(lexical_ranks)),
            timings=RetrievalTiming(
                query_embedding_ms=(embedded - start) * 1000,
                database_search_ms=search_ms,
                end_to_end_ms=(perf_counter() - start) * 1000,
            ),
        )
