# Phase 7B.1 · Experimental answer reliability

**Verified offline and awaiting mentor review.** Phase 7A's AI-assisted findings are recorded separately from human judgments. Phase 7B.1 adds a candidate callable with an injected completion generator and a read-only replay of saved development guards. The production answer service and its Phase 4 response contract remain in use. No hosted generation, new retrieval rankings, holdout evaluation or commit occurred in this phase. [AI-assisted findings](phase7a-mentor-findings.md) · [Holdout incident and remediation](phase7b.1-holdout-isolation.md)

## Candidate contract

`run_candidate` in `scripts/evaluation/reliable_answer.py` is the explicit opt-in entry point. It takes an answer request, the existing retrieval result, the already admitted evidence in order, verified frozen source data, and a caller-owned generator. The program has no route or provider factory. The saved-context runner injects a generator that fails if called. Tests use controlled mock completions. The candidate does not change candidate membership, ranking, context admission or the underlying frozen documents.

The model supplies a `CandidateDraft`. It can select source excerpts or mark parts missing. It has no free-form answer field. For example:

```json
{
  "disposition": "respond",
  "claims": [
    {
      "part_id": "P1",
      "text": "Applications close on 12 March.",
      "support": {
        "evidence_id": "S1",
        "excerpt_id": "E1",
        "quote": "Applications close on 12 March."
      }
    }
  ],
  "missing_parts": ["P2"]
}
```

The application resolves `S1` to its admitted chunk and `E1` to a complete indexed excerpt inside that chunk. The claimed text and supplied quote must both equal the verified excerpt byte-for-byte as decoded text. The output `CandidateAnswer` contains the server-rendered text, verified claims with document hashes and exact page/segment/character offsets, normal resolved citations, registry qualifications, missing parts and a decision code. Partial replies explicitly name the missing question fragments. Controlled guard messages explain abstention or conflict. Unsupported extra model prose has no rendering path. [Schema and validation](../../scripts/evaluation/reliable_answer.py#L39)

| Source | Responsibility |
| --- | --- |
| `FrozenSources.excerpts` | Checks the frozen cleaned-source hash, snapshot, registry, strategy, filters and requested embedding configuration. Requires ordered admitted IDs and retrieval membership with full chunk provenance equality. Catalogs complete cleaned prose units or table rows whose offsets fit inside admitted spans. [Source catalog](../../scripts/evaluation/reliable_answer.py#L174) |
| `question_parts`, `parse_draft` | Assigns stable part IDs to exact caller-declared question fragments, with one whole-query part by default. Rejects incomplete completion envelopes, malformed structures, duplicate JSON fields and extra fields. [Part and draft contracts](../../scripts/evaluation/reliable_answer.py#L217) |
| `validate_draft` | Requires explicit answered or missing disposition for each part, distinct selections, admitted IDs, an exact quote, and an extractive claim. Checks authoritative request filters and known term, programme and cohort incompatibilities. For recognized course identifiers, checks the cited excerpt itself for an identifier requested by that part. [Claim validation](../../scripts/evaluation/reliable_answer.py#L236) |
| `establishes_current_scope`, `nss_conflict_claims` | Current claims require explicit cohort support, verified nonhistorical metadata and an effective interval covering a caller-supplied reference date. Explicit questions about whether a historical rule still applies remain unresolved in this candidate. The NSS guard only attaches exact supporting offsets when both competing statements are admitted from the registry's source scope. [Applicability](../../scripts/evaluation/reliable_answer.py#L155) · [Conflict support](../../scripts/evaluation/reliable_answer.py#L271) |
| `render`, `run_candidate` | Reuses the existing coverage guard, handles the historical applicability and NSS cases, and renders the validated original quotes alongside resolved citations and qualifiers. The candidate prompt asks for each answerable part, relevant exceptions and qualifications, and an explicit account of missing evidence. [Orchestration](../../scripts/evaluation/reliable_answer.py#L291) · [Experimental prompt](../../scripts/evaluation/reliable_answer_prompt.txt) |

## Offline verification

The tests combine synthetic completions with receipt-verified Phase 4 and Phase 6B.1 development contexts. The prototype receives the question, applicable filters and admitted evidence. The test harness constructs expected behavior. Provisional facts and case IDs never enter the candidate's decision rules.

| Scenario | Offline check | Interpretation |
| --- | --- | --- |
| DD03 · numerical misinterpretation | An invented claim that the waiver sets a 75% threshold is rejected when attached to an authentic waiver excerpt. The exact excerpt stating the usual 85% threshold renders successfully. | Extractive validation disallows the inserted inference. It cannot generally judge a model's choice among several authentic but differently qualified percentages. |
| DS01 · multipart credit transfer | A draft covering only NPTEL fails when it silently omits the declared partner-institution part. Explicitly marking that part missing returns a partial result. The saved context with the MoU/NPTEL passage supports both parts. | The check requires bookkeeping for each declared part. The caller or reviewer still has to establish the right decomposition and verify that the selected excerpt answers it. |
| DM03 · grade revision | A missing declared part and a shortened quotation dropping the justification both fail. A positive draft includes the contact window, revision path and the cross-page continuation with justification. | A valid copied passage preserves the qualification present in that excerpt. Choosing an independently valid but incomplete set of excerpts remains possible. |
| DN03 · term scope | The original January–May excerpt fails scope validation even when copied exactly. The July–November excerpts in the saved BGE D context render with citations to that term. | Known incompatible academic terms are detectable. Scope metadata that is incomplete or outside the recognized patterns still needs review. |
| DN09 · historical applicability | All 16 saved candidate contexts abstain locally, including the five tokenizer contexts where the old guard produced no decision. A synthetic positive fixture verifies a current, explicitly scoped cohort with verified dated evidence. | A newer FAQ's presence cannot establish that the cited historical rule applies to the current cohort. |
| DL02 · NSS conflict | The candidate retains a conflict warning with zero citations when both passages are unavailable. With both present, it displays two exact excerpts and resolves their citation to the admitted ordinance. | The registry safeguard remains active and the candidate gives neither rate as authoritative. |
| DE01 and DN04 · course rows | The saved BGE D contexts supply the exact page 3 rows for `25CS3001` and `25CS3005`. Citing an authentic neighboring course row fails the identifier check. | Literal codes are checked independently of the model's selected title or row. |
| Invalid and valid controls | Mock tests cover invented evidence and excerpt IDs, incorrect quotations, the wrong programme and cohort, malformed or incomplete output, missing citations, altered provenance and a valid supported answer. | An authentic quote attached to a different proposed claim fails. The explicit unrelated-quote control also demonstrates that an intact extractive claim can still be irrelevant to the question. |

### Paired guard replay

| Saved context group | Baseline local outcome | Candidate local outcome |
| --- | --- | --- |
| DN09 · eight heuristic contexts | Eight `insufficient_evidence` decisions | Eight `insufficient_evidence` decisions |
| DN09 · eight tokenizer contexts | Three `insufficient_evidence` decisions and five with no local decision | Eight `insufficient_evidence` decisions |
| DL02 · original admitted chunks | Registry conflict warning with no cited passage | Registry conflict warning with no cited passage |
| DL02 · BGE D tokenizer context | Registry conflict with the admitted ordinance cited | Registry conflict with two precise passage excerpts from the admitted ordinance |

The paired file keeps each baseline decision, candidate guard output, document IDs and a zero generation-attempt flag. DN09's earlier transitions were original A–D and BGE A. Both DN09 and DL02 use the original saved admissions. [Replay function](../../scripts/audit_reliable_answer.py#L65)

## Limits and review notes

The candidate is extractive. Exact quotation and trustworthy locations establish provenance. Relevance, semantic entailment, interpretation of numbers, whether adjacent evidence changes the meaning, and multipart sufficiency are separate questions for independent review. A correct-looking excerpt can still answer the wrong question. Full-unit selection reduces clipping of conditions inside one excerpt, while exceptions may live in a different paragraph or page. Some prose boundaries are inferred from cleaned punctuation, and the result may be conservative near chunk boundaries. The scope check recognizes the frozen term forms, explicit metadata filters and a small set of programme/cohort labels. Conflicting aliases, unknown metadata and supersession remain unresolved. A current approval also requires evidence about the rule itself, beyond a matching date or cohort.

The experimental prompt serializes the already admitted excerpts and does not recompute the serving context budget. Hosted provider schema compatibility, prompt costs, generation adherence, answer quality and refusal behavior remain unmeasured. The existing human template and provisional labels remain open. The mentor should review the candidate's extractive trade-off and the four case families before authorizing hosted evaluation. [Empty human review workflow](../datasets/v1/review.md#semantic-answer-review)

## Reproduction and receipts

```powershell
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m scripts.audit_reliable_answer --output data/processed/phase7b1-mentor-guard-replay.json
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review verify
& ./.venv/Scripts/python.exe -m scripts.evaluate validate
& ./.venv/Scripts/python.exe -m pytest -q --ignore=data/processed
& ./.venv/Scripts/python.exe -m pip check
git diff --check
```

The full offline suite passed **260 tests with 12 opt-in skips** and no deselections. It reported the existing FastAPI telemetry deprecation warning. The dependency check passed. Development validation parsed 30 provisional development records and checked the holdout only by hash. The existing Phase 7A bundle rebuilt byte for byte, including the empty human judgment template. The Phase 6B.1 and Phase 4 input receipts matched. The paired guard replay reproduced byte for byte. The original Phase 6 checkpoint remains HEAD and the production source files and dataset label files match it. The historical Phase 5 source seal remains pinned to the earlier CLI. Run a historical reproduction that needs that seal from the approved Phase 6 checkout. [Holdout incident](phase7b.1-holdout-isolation.md#development-boundary)

| Ignored local artifact under `data/processed` | SHA-256 |
| --- | --- |
| `phase7b1-paired-guards.json` and `phase7b1-paired-guards-replay.json` | `e65fe75124925e4468cd95cdda8abbd5bfc5b3b4f1aeb467e948581b0572e3f8` |
| `phase7b1-answer.schema.json` | `e515aa5e06011371343fc209b5b16a73f9b9cdca9473dd25c69ff18b62bd9f17` |

The schema artifact is generated from `CandidateDraft.model_json_schema()`. The result contract is `CandidateAnswer`. Personal exercises, teach-back, label approval and independent semantic judgments remain open.
