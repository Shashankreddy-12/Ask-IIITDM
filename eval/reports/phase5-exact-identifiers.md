# Phase 5 follow-up · Exact-identifier candidate augmentation

The augmented dense + BM25 union covered **30 of 30 expected evidence units**, up from **29 of 30**, across all 30 provisional development cases. The only addition was the pinned `25CS3005` Reinforcement Learning row. The pinned `25CS3001` Compiler Design row was already in the union and remained there. This diagnostic measures candidate presence. Dense remains the production default.

## Diagnostic method

The runner reads the receipt-verified Phase 5 primary and Phase 5.1 comparison. For each development case it reconstructs the union from the saved dense and BM25 top-20 lists, checks those IDs against the Phase 5.1 fusion inputs, and reproduces the original source-anchored union coverage. It validates the frozen corpus and uses one read-only repeatable-read PostgreSQL transaction against the same active embedding configuration and snapshot. Live query normalization is checked against the saved Phase 5.1 lexemes for every case. The dataset loader verifies the holdout digest and parses the development labels. [Phase 5 results](phase5-retrieval.md) · [Phase 5.1 results](phase5.1-bm25.md)

The shape rule accepts a complete normalized lexeme with an optional two- or four-digit prefix, two to five ASCII letters, and three or four trailing digits. For example, it accepts `cs101` and `25cs3001`. It excludes common non-course shapes such as `2025`, `r.26.5` and `ipv6`. It is a format heuristic. Identifiers split into separate lexemes or using other course-code formats fall outside this diagnostic.

PostgreSQL combines the detected lexemes into exact `tsquery` operands and matches them against the existing GIN-indexed `search_vector`. There are no prefix operators. The query shares the production snapshot membership, chunking strategy and metadata predicates. Returned matches are checked against frozen text, provenance and scope. Candidate selection discards IDs already in the baseline union, visits identifiers in lexical order round-robin with chunk-ID ordering within each identifier, and admits at most four new unique IDs. The diagnostic ends with two candidate sets and source-anchored coverage. No fusion, context admission, reranking or generation is executed. [PostgreSQL exact and prefix lexeme matching](https://www.postgresql.org/docs/16/datatype-textsearch.html) · [PostgreSQL GIN text-search indexes](https://www.postgresql.org/docs/16/textsearch-indexes.html)

## Development results

Thirty regular cases were measured, including 25 with expected evidence. Strict and collective source matching agreed. Ordinary queries had no detected course-code-shaped lexeme and skipped candidate SQL after normalization.

| Development group | Cases | Expected units | Baseline union | Augmented union | Added candidates | Remaining missed units |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 30 | 30 | 29 | 30 | 1 | 0 |
| No detected identifier | 27 | 27 | 27 | 27 | 0 | 0 |
| One detected identifier | 3 | 3 | 2 | 3 | 1 | 0 |
| Multiple detected identifiers | 0 | 0 | — | — | — | — |

The three activated queries had six exact matches in total. Five were already present, and the four-addition cap removed none on the scored development cases. The sum of per-case pool sizes rose from 835 to 836.

| Case | Exact term | Original → augmented pool size | Pinned evidence result |
| --- | --- | ---: | --- |
| P4-DE01 | `25cs3001` | 34 → 34 | Compiler Design, CSE 2025 physical p. 3, was already present in chunk `0fe52664…`. The syllabus match was also present. |
| P4-DE02 | `25ph3004` | 36 → 36 | The Engineering Physics row at physical p. 3 and its syllabus match were already present. |
| P4-DN04 | `25cs3005` | 34 → 35 | Added `e75523b6…`, the pinned CSE (AI) 2025 row on physical p. 3 in a chunk spanning pp. 2–3. The pp. 33–34 syllabus match was already present. |

No pinned development query contained multiple detected course codes. A separate unlabeled PostgreSQL probe combined all three observed identifiers, starting with an empty candidate set. Six unique chunks matched. The cap retained four chunks spanning all three identifiers and omitted two, including the `25CS3005` curriculum chunk. This shows that multiple source chunks per code can compete for a capped slot even when every code has a match. The probe has no evidence-coverage denominator and is outside the scored cohort.

On PostgreSQL 16.16, `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` for the combined probe selected a Bitmap Index Scan on `chunks_search_vector_gin`, intersected with the fixed-strategy index. The initial implementation joined each identifier separately, and PostgreSQL used the relational indexes to visit all 905 fixed chunks before applying the match. Combining the exact operands into one OR predicate produced the GIN scan. All 30 rows, candidate IDs and provenance matched the initial diagnostic. Query-plan selection can vary by database and query.

## Source map

| Function | What to review |
| --- | --- |
| [course_codes](../../scripts/evaluate_exact_identifiers.py#L44) | Whole-lexeme shape rule with no list of course identifiers. |
| [EXACT_SQL](../../scripts/evaluate_exact_identifiers.py#L27) · [exact_matches](../../scripts/evaluate_exact_identifiers.py#L68) | Bound query normalization, exact index predicate, shared scope and provenance verification. |
| [select_additions](../../scripts/evaluate_exact_identifiers.py#L49) | Round-robin allocation, deduplication and the four-candidate cap. |
| [load_comparison](../../scripts/evaluate_exact_identifiers.py#L94) · [compare_case](../../scripts/evaluate_exact_identifiers.py#L113) | Trace receipt, candidate reconstruction and paired strict/collective evidence coverage. |
| [run](../../scripts/evaluate_exact_identifiers.py#L167) · [focused tests](../../apps/api/tests/test_exact_identifiers.py) | Snapshot binding, development isolation, the separate multi-code probe and verification fixtures. |

## Phase 5 and 5.1 excerpts for mentor review

### Phase 5 · Shared scope and lexical ranking

The generated vector and index use the original chunk text. Source offsets and document metadata remain available alongside every match. [Migration 2](../../apps/api/app/db/migrations/002_lexical_retrieval.sql)

```sql
ALTER TABLE retrieval.chunks
    ADD COLUMN search_vector tsvector GENERATED ALWAYS AS
        (to_tsvector('pg_catalog.english'::regconfig, embedding_text)) STORED;

CREATE INDEX chunks_search_vector_gin ON retrieval.chunks USING gin (search_vector);
```

The dense, lexical and exact-candidate paths share the snapshot joins. The Phase 5 statement orders its scoped matches by `ts_rank` before the candidate limit. The diagnostic reuses the membership and metadata predicates with its own exact-token query. [Shared scope](../../apps/api/app/retrieval/service.py#L119) · [Lexical SQL](../../apps/api/app/retrieval/service.py#L146)

```sql
FROM retrieval.snapshot_chunks AS m
JOIN retrieval.chunks AS c USING (chunk_id)
JOIN retrieval.snapshot_documents AS d USING (snapshot_id, document_id, sha256)
```

```sql
SELECT {EVIDENCE_COLUMNS},
       ts_rank(%(weights)s::real[], c.search_vector, query.terms, %(normalization)s) AS lexical_score
{MEMBERSHIP_SQL}
CROSS JOIN query
{SCOPE_SQL}
  AND c.search_vector @@ query.terms
ORDER BY lexical_score DESC, c.chunk_id COLLATE "C"
LIMIT %(top_k)s
```

Phase 5 deduplicates arm ranks by chunk ID and applies exact fractional RRF with a zero contribution for a missing arm. Phase 5.1 reuses this function for its two-arm replay. [Arm ranks and fusion](../../apps/api/app/retrieval/fusion.py#L36)

```python
for chunk_id in dense.keys() | lexical.keys():
    d, l = dense.get(chunk_id), lexical.get(chunk_id)
    scores.append(FusedCandidate(
        (d or l).row, d, l,
        Fraction(1, config.rrf_constant + d.rank) if d else Fraction(0),
        Fraction(1, config.rrf_constant + l.rank) if l else Fraction(0),
    ))
```

### Phase 5.1 · BM25 statistics and candidate union

Phase 5.1 first compares normalized dictionary emissions with stored vector position counts. That gives document lengths from term occurrences and document frequency from the keys in each chunk's count map. Request filters constrain ranking after those snapshot-wide statistics are built. [Occurrence verification](../../scripts/evaluation/bm25.py#L128) · [BM25 scoring](../../scripts/evaluation/bm25.py#L55) · [Scoped search](../../scripts/evaluation/bm25.py#L168)

```python
self.lengths = {chunk_id: sum(counts.values()) for chunk_id, counts in frequencies.items()}
self.dfs = Counter(term for counts in frequencies.values() for term in counts)
self.n = len(frequencies)
self.avgdl = sum(self.lengths.values()) / self.n if self.n else 0.0
```

```python
df = self.dfs[term]
return {"df": df, "idf": log1p((self.n - df + 0.5) / (df + 0.5))}
```

```python
k1, b = self.settings.k1, self.settings.b
return k1 * (1 - b + b * self.lengths[chunk_id] / self.avgdl) if self.avgdl else k1
```

```python
return idf * (tf * (self.settings.k1 + 1) / (tf + norm)) if tf else 0.0
```

The two Phase 5.1 arms pass their pre-fusion lists to the coverage scorer. The diagnostic reconstructs that same union by saved chunk ID before adding exact matches. [Phase 5.1 candidate coverage](../../scripts/evaluate_bm25.py#L118)

```python
for name, arm in (("ts_rank", "lexical"), ("bm25", "bm25")):
    d, l = pools["dense"], pools[arm]
    candidate_sets[name + "_union"] = None if d is None or l is None else d + l
```

## Reproduction and verification

Use the existing migrated PostgreSQL database and frozen files. The default inputs are `data/processed/phase5-primary.json` and `data/processed/phase51-bm25-comparison.json`, with `--phase5` and `--phase51` available for receipt-matching copies. Use a fresh output path for each run.

```powershell
& ./.venv/Scripts/python.exe -m scripts.evaluate_exact_identifiers --output data/processed/phase5-exact-identifiers-indexed.json
& ./.venv/Scripts/python.exe -m pytest -q
$env:ASK_IIITDM_LIVE_DB = '1'
$env:ASK_IIITDM_LIVE_MODEL = '1'
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m pytest -q
git diff --check
```

The final capture started at 11:15:17 UTC on 2026-12-18. It records the candidate IDs, source-anchored unit outcomes, exact-match provenance and PostgreSQL plan. Its SHA-256 is `c7211b1a4414e036ea54b49fadd6ec1731f13c04df0d091b0435bde49af62938`. The initial diagnostic was saved separately as `data/processed/phase5-exact-identifiers.json`. The receipts for the original Phase 5 primary, Phase 5.1 comparison and identifier probe, and Phase 4 traces matched. All labels remain provisional.

| Verification | Result |
| --- | --- |
| Full isolated suite | 216 passed, 8 opt-in skips |
| Full suite with PostgreSQL and cached BGE | 223 passed, 1 hosted-test skip |
| Artifact verification | All earlier Phase 5 sensitivity receipts matched. The final source hash, 30 unique development IDs, four-candidate cap and stable candidate IDs verified. |
| Workspace | `git diff --check` passed. HEAD stayed at `2a88410701715bce5723f3860d289c61fb85e97c`. |

The suites emitted the existing FastAPI telemetry deprecation warning.
