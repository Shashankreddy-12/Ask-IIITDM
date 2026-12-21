# Phase 7A · Archived semantic baseline review packet

**Packet ready for independent mentor review.** The Phase 6 engineering checkpoint is `ab3e3affaaab65d5060c213c4334f00413704901` with message `feat: evaluate cross-encoder reranking and model-aware context admission`. The staged review covered exactly 17 Phase 6 files and kept credentials, source PDFs, weights, caches and raw captures out of the commit. Phase 7A starts from that checkpoint and prepares review evidence for the original 30 development and two oracle responses. It generated zero new answers. [Phase 6 verification](phase6-checkpoint-verification.md) · [Phase 4 baseline](phase4-baseline.md)

The subsequent AI-assisted mentor findings are recorded separately. The packet and human judgment template retain their original receipts. [Mentor findings](phase7a-mentor-findings.md) · [Holdout-isolation remediation](phase7b.1-holdout-isolation.md)

## Review materials

The local bundle is under ignored `data/processed/phase7a-semantic-baseline/`. Keep the four files together when handing off the review.

| File | Contents | SHA-256 |
| --- | --- | --- |
| `review-packet.json` | The 32 original archived response objects, provisional labels, expected anchors, admitted source chunks, resolved citations, exact excerpts, draft material claims and unfilled per-case review fields. | `97a2d0f2395fe988aa13a25bdd89ae8a703a458df11c91afd2ff3a322239a078` |
| `semantic-judgments.template.json` | Bound Phase 4 identity and an empty `cases` map accepted by the existing judgment reader. | `09f91d4cd72d2e3b8a155794c54a2d2fd8974d2862d0871da6b0a09894c843c7` |
| `dn09-guard-comparison.json` | Separate Phase 6 heuristic and tokenizer guard traces, ranked inputs and admitted source excerpts for all eight order configurations. | `aa8e0fea713b64c9c9bef4f8a41032fcccd607bd20b641baa1d345b135438499` |
| `technical-verification.json` | Artifact receipts, validation steps, review denominators and DN09 guard transition IDs. | `6eeef55cce5caab30157fda3ff14b991e6eb092a4e36e754ee1036095283ab1f` |

Every review record has the case ID, query, filters, provisional answerability, expected behavior and required facts. Expected evidence is grouped by alternative anchor sets with excerpts even when the archived context missed them. The response object retains its original status, exact text, citations, qualifications and provider/runtime metadata. The packet also includes archived exclusions, archived top-five provenance, and the frozen coverage registry for cases with withheld evidence. A technical failure has its own error, outcome and denominator. Missing responses that carry no technical error have their own count. An archived abstention remains a successful response whose appropriateness requires review.

Resolved citations carry the document ID, digest, official URL, physical pages, programme, cohort, version, academic term and date scope where present. The excerpt fields are exact half-open character slices of the frozen cleaned segment. A cited span is the span the archived citation resolved to. Deciding which part supports a particular claim remains the mentor's judgment. The technical check matched all 17 resolved references and 51 cited span occurrences, and exposed 37 provisional expected anchor occurrences across the two cohorts. Overlapping or repeated source spans remain traceable to their separate response records.

The draft inventory has 39 verbatim claim or qualification excerpts and 33 proposed claim-to-marker links. For each marker occurrence, the packet records its exact character offsets in the archived answer. Multiple clauses can share one trailing marker. Repeated `[S1]` markers remain separate occurrences. Historical qualifiers and source-related local guard statements are identified separately. Generic abstention wording can have zero draft claims. Reviewers can revise the inventory and its associations before marking it complete. All claim grounding and citation support fields are null.

## Cohorts and judgment denominators

| Archived outcome | Regular development | Oracle |
| --- | ---: | ---: |
| Response records | 30 | 2 |
| Answered | 15 | 2 |
| Insufficient evidence | 14 | 0 |
| Conflicting evidence | 1 | 0 |
| Clarification | 0 | 0 |
| Technical failures | 0 | 0 |
| Archived local responses | 4 | 0 |
| Archived hosted responses | 26 | 2 |
| Resolved citation references | 15 | 2 |
| Draft claims or qualifications / proposed citation links | 37 / 31 | 2 / 2 |
| Independent judgments submitted | 0 | 0 |

The two oracle keys are `P4-DD01@oracle` and `P4-DE01@oracle`. Review them in the oracle cohort and keep their ordinary counterparts in the regular cohort. The existing rubric identifies 16 regular and two oracle cases initially applicable for correctness and faithfulness, 25 regular and two oracle for required-fact completeness, 15 regular and two oracle for citation support, and 15 regular and zero oracle for abstention appropriateness. Draft claim and link counts are preparation totals. The scorer's judged denominators stay at zero until substantive human judgments are supplied. Technical failures would contribute to the failure count and have no abstention judgment. [Phase 4 rubric and judgment contract](../datasets/v1/review.md#semantic-answer-review)

## Priority review cases

- **S01 · multipart credit transfer.** The question asks about NPTEL and partner institutions. The archive mentions NPTEL and a nine-credit cap, with `S1` resolving to the FAQ on pages 3–4. The provisional packet includes separate required facts for NPTEL and applicable courses at institutions with an MoU. Review completeness for each path and examine the cap against the cited span and scope.
- **DN03 · academic term.** The query names Jul–Nov 2026. The archive's `S1` resolves to the Jan–May 2026 notice on pages 1–2. The expected source is the Jul–Nov 2026 notice, page 1, with the labeled passage about prior approval, Form E7, supporting documents and portal submission. Both excerpts are available for independent scope, grounding and citation review.
- **L02 · NSS conflict.** The archived local response flags the conflict and returns zero citations. The label includes both historical statements on pages 27–28, including four NSO classes and two classes per missed class. Assess how the response handles the conflict and whether its caution is appropriate. Archived admitted sources and labeled expected spans remain separate in the packet.
- **DN09 · current-cohort scope.** The original Phase 4 record is a local historical-applicability abstention. The separate Phase 6 bundle includes 16 traces. All eight heuristic traces show `insufficient_evidence`. The tokenizer produces no local decision in original A–D and BGE A after additional sources are admitted. BGE B–D retain `insufficient_evidence`. The packet preserves the actual guard decisions, qualifiers and full admitted chunks. Every Phase 6 `generated_answer` is null.

## Independent review procedure

Open the response and its provisional facts, then compare the archived admitted spans with the labeled source and scope. Review every material claim and citation association. Copy the empty submission template to a working judgment file and add only completed or partially completed judgments under `cases`, keyed by the packet's exact review ID. Each record's `judgment_template` can be copied as a scaffold. Set `reviewer` to an independent reviewer identifier before submission. Use null for unjudged fields and an empty addressed-fact list when you explicitly found that none were addressed. Leave `claims_complete` false until the inventory and citation associations have been independently checked. [Rubric and submission fields](../datasets/v1/review.md#semantic-answer-review)

The receipt binds the original hosted archive (`8542cfcd808133cfabd25b2f6ee64063e6aad9023012b00961fc437892c27e35`), dataset `1.0.0-provisional`, development SHA-256 and evaluation configuration SHA-256. The DN09 packet additionally binds the Phase 6B.1 capture (`3a6becd3ec638470e236d02230b959f747870af4f63fae7294ce94969556ece3`). The batch preserves the original responses and provisional labels. Independent review and personal exercises remain open.

## Technical verification and reproduction

`build_bundle` uses the receipt-aware archived-run loader and development-only reader, then validates the frozen corpus and provisional source anchors. `source_span` checks eligible physical source offsets and extracts exact slices. `response_record` verifies full admitted identity and citation resolution. `claims_for` validates exact answer offsets and accounts for every archived citation marker. `review_counts` uses the existing review contract with no submitted judgments, separately for regular and oracle records. The DN09 comparison only reads the receipt-verified Phase 6B.1 trace. [Packet implementation](../../scripts/prepare_semantic_review.py) · [Claim offset inventory](../configs/phase7a-claim-inventory.json) · [Focused tests](../../apps/api/tests/test_semantic_review_packet.py)

```powershell
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review verify
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review build --output-dir data/processed/phase7a-mentor-reproduction
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review verify --output-dir data/processed/phase7a-mentor-reproduction
& ./.venv/Scripts/python.exe -m pip check
& ./.venv/Scripts/python.exe -m pytest -q --ignore=data/processed --deselect=apps/api/tests/test_evaluation.py::test_dataset_artifact_pins_and_split_gate --deselect=apps/api/tests/test_evaluation.py::test_cli_rejects_holdout_before_opening_runtime --deselect=apps/api/tests/test_evaluation.py::test_saved_review_checks_exact_trace_and_all_binding_fields
git diff --check
```

The bundle rebuild matched byte for byte. The existing review scorer accepted the empty template using the development-only reader and reported 32 unsubmitted records and null scores in both cohorts. Dependency and Git checks passed. In the first broad regression attempt, three legacy tests used the full dataset loader and parsed holdout labels during fixture and gate checks. That run performed no holdout retrieval, generation or semantic scoring. The scoped rerun passed 242 tests, skipped 12 opt-in tests and deselected those three legacy tests. It included a fixture demonstrating that the Phase 7A reader accepts a hash-matching opaque holdout file without parsing it. The Phase 7A packet build and verification read the actual holdout only to verify its checksum.

Phase 7A changes comprise the packet builder, draft claim offset inventory, verification tests, this report and the two handoff documents. The generated local bundle and empty scoring check stay ignored. The Phase 6 checkpoint remains HEAD. Production prompts, citation validation, retrieval defaults and context estimation retain their existing behavior.
