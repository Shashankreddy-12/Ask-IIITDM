# Phase 10.1 · Independent development review readiness

The mentor approved Phase 10.1 as a review-readiness engineering checkpoint. The initial implementation started clean on `main` at `f7fd6a77fe94328dbae5334bcbcb71d1f2fbf98d`, and final verification started at the same commit with the five approved paths in the worktree. The review covers 30 provisional development labels, 30 regular Phase 4 responses and two separate oracle controls. Independent judgments, label approval, hosted validation and final holdout approval remain pending. Hosted generation requests were zero. Holdout access was limited to opaque receipt verification.

## Reviewer guide

| Open in order | What to do |
| --- | --- |
| Development label worksheet (local `data/processed/phase10.1-review/label-review.md`) | Check the proposed label for each question using the original sources. Save source-backed corrections separately. |
| Archived answer worksheet (local `data/processed/phase10.1-review/answer-review.md`) | Mark the exact saved answer using the reference label, the evidence the assistant received and the passages it cited. Finish the 30 regular records before reading the two oracle controls. |

Open the worksheets in a Markdown viewer or a text editor. Work in separate copies named with your reviewer ID and date. Keep the input SHA-256 lines and case IDs in your copies. Submit the two files separately to the review coordinator. The reviewer ID can be an agreed pseudonym. A blank field is unjudged. Leave a short source note when a rule or date cannot be resolved and state what evidence would settle it.

Use the question's programme, batch, term and requested timeframe. The metadata filters show which restrictions the run supplied. An empty filter leaves that field open in retrieval. The question can still contain an explicit term or programme. Physical PDF pages count from the start of the file and can differ from the numbers printed on the document. Check table headings, continuations, footnotes, OCR warnings and exceptions. The official URL can change. When byte identity or wording is disputed, use the frozen PDF with the recorded SHA-256 and the page and cleaned offsets on the worksheet. A historic document can support what the policy said at that time while leaving current applicability uncertain.

### Pass 1 · Development labels

1. Read the question and mark the scope you can establish. Read the proposed answerability, expected behavior, reference answer and every required fact. Validate each fact against its assigned evidence units.
2. For each evidence unit, check that every span within an alternative supports the unit in the same scope. Either complete alternative can support a fact. A single excerpt from an incomplete alternative needs further evidence. For withheld cases, confirm what is missing or conflicting using the source and limitation notes. Uncertainty about current policy can support a cautious label.
3. Enter one verdict per case. **Approved** means the complete proposed label and its source references are supported for the question's scope. **Correction required** means the case can be retained with a specific proposed change. **Rejected** means the question or label as a whole lacks a defensible reference for this evaluation and needs replacement or removal. **Unjudged** covers an unfinished review or a case whose verdict cannot yet be established. Record the reason for unresolved cases.
4. For a correction, write the affected case and fact or unit ID, the existing text or scope, the proposed replacement, the reason, and the supporting document ID or official URL, physical page, version or term, and exact passage or section. State how it applies to the programme or batch. Include opposing passages and uncertainty where relevant. Keep these proposals in your review copy. The coordinator must adjudicate and explicitly approve a proposed revision before it becomes a new dataset version with fresh receipts. The original provisional file is read-only for this workflow.

### Pass 2 · Archived answers

1. Read the archived answer as displayed. Check its factual assertions against the authoritative source using the linked label card. Assess each required fact on its own. Record a label dispute separately when a factual benchmark is questionable.
2. Check the draft claim inventory against the whole answer. Add omitted claims, revise proposed boundaries or associations, and note qualifications that matter to the meaning. Judge grounding against **admitted evidence**, which means passages available to the answerer. A **Full admitted text** block shows the exact prompt text when it differs from the displayed excerpts. Judge each citation separately against the **actual cited passage** attached to the claim. The labeled expected evidence may be different. A technically valid citation ID establishes identity. The passage still needs to support the claim in the relevant scope.
3. Record programme, cohort and term applicability separately when each matters. For an abstention, clarification or conflict, check both the authoritative sources and what was admitted. A cautious response can be appropriate for the evidence available to the answerer even when retrieval missed material facts needed to answer the question. Record the retrieval gap separately.
4. Finalize your review copies before comparing with prior assessments. The worksheets omit prior mentor opinions, model and configuration names, rankings and experimental diagnostics. Reviewing the original question and source necessarily reveals the expected scope. The oracle heading discloses that its evidence was supplied so it can be reported separately.

Start with `P4-DN03` for term attribution, `P4-DS01` and `P4-DM03` for multipart requirements, `P4-DD03` for the relationship between a threshold and its waiver conditions, `P4-DN09` for present applicability, and `P4-DL02` for the two NSS passages. Continue through the full cohort.

## Judgment and reporting rules

| Dimension | Categories and meaning |
| --- | --- |
| Factual correctness | **Correct** when every material assertion is verified. **Incorrect** when the central conclusion is false or every material assertion is false. **Partial** when there are both verified and false material assertions and the central conclusion is verified. **Uncertain** when source ambiguity prevents deciding among those outcomes. Use **unjudged** when the dimension has yet to be assessed and **not applicable** for a response without a substantive factual assertion. |
| Completeness | For each required fact ID use **addressed** when accurately covered with the relevant conditions, **partial** when covered in part, **missing** when omitted, **incorrect** when the attempted fact is wrong, **uncertain** when the applicable requirement remains unresolved, or **unjudged**. Count only fully addressed facts toward completeness. An omitted fact belongs to completeness even when every assertion made is correct. |
| Grounding | For each confirmed material claim use **supported** when the admitted passages justify it in scope, **unsupported** when they do not establish it, **contradicted** when applicable admitted evidence directly conflicts with it, **uncertain** when admissible evidence or applicability is genuinely ambiguous, or **unjudged** when unchecked. Provide a passage or identify the missing information. |
| Citation support | Judge each distinct claim and linked citation ID pair as **supported**, **unsupported**, **contradicted**, **uncertain** or **unjudged** using the cited spans alone and the claim's scope. An accurate citation about a different term can be irrelevant to the claim. Use **not applicable** for a claim with no citation link and flag the missing citation where support should have been supplied. List returned citations you cannot map to a claim. |
| Applicability | For each relevant field, record **matches**, **mismatch**, **uncertain**, **unjudged**, or **not applicable**. A mismatch applies when the answer or cited source adopts a different programme, cohort or term. Scope ambiguity needs a source-backed note. |
| Abstention, conflict or clarification handling | **Appropriate** means the response takes the warranted action and explains the relevant constraint or conflict without unsupported conclusions. **Inappropriate** covers an unnecessary refusal, an answer where caution is needed, or incorrect handling of conflicting scope or sources. **Uncertain** records a reviewed case that cannot be resolved. Leave unchecked cases **unjudged**. An ordinary answer where no special handling is expected is **not applicable**. Assess technical failures separately. |

Keep labels and answers in distinct denominators. Report all 30 label cases across the four verdicts. Report semantic outcomes for all 30 regular records and both oracles separately. For each cohort show response status, technical failures, missing responses, unsubmitted records, submitted records with no assessments, partially judged records and fully judged records. A fully judged record has every applicable field completed, a checked claim inventory, and all actual citation associations accounted for. A partially judged record has some assessments and at least one gap. Explicit uncertainty is a recorded assessment. Report its count separately from blanks and from passes. For a technical failure report the stage and error as an operational outcome, with semantic dimensions inapplicable.

Publish observed correctness category counts and the applicable and unjudged record counts for each cohort. For completeness report fully addressed facts over all applicable required facts, the number reviewed, and the distribution of all fact statuses. Break out any facts awaiting label adjudication under the original denominator. For grounding and citation support, report all category counts and denominators for confirmed claims and linked pairs. Report incomplete inventories and unmapped citations separately. A rate over determinate judgments may supplement these counts. State its numerator and denominator and show the uncertain and unjudged counts next to it. Report appropriate and inappropriate handling separately from abstention frequency. An unjudged case adds no pass count.

For formal Phase 4 scoring after submissions exist, keep the richer worksheet as the record of human decisions. The existing [judgment contract](../datasets/v1/review.md#semantic-answer-review) can accept a compatible copy with the same five identity fields, `method: "human"`, reviewer, and the exact case key including `@oracle` for the control. Map fully addressed facts to `addressed_fact_ids`. Map supported to `true`, unsupported or contradicted to `false`, and uncertain or unjudged to `null` for the Boolean claim and citation fields. Do not collapse the richer categories in the retained reviewer copy. The existing scorer leaves null fields unscored. Its fully assessed counts follow its original rubric and can differ from the worksheet's review completion counts. Keep the original empty template and the original label version intact.

## Coordinator setup and artifact reuse

Run the following from the repo root. The semantic packet, original empty JSON judgment template and new derived worksheets are ignored local artifacts. The renderer creates a fresh folder and leaves the canonical files in place.

```powershell
$env:HF_HUB_OFFLINE = '1'
& ./.venv/Scripts/python.exe -m scripts.prepare_semantic_review verify
& ./.venv/Scripts/python.exe -m scripts.phase10_review_worksheets
```

If the worksheets already exist, use them or choose a fresh folder such as `--output-dir data/processed/phase10.1-review-round2`. Share the two worksheets and the reviewer guide above. Keep the original archive, Phase 7 mentor findings, and DN09 comparison with the coordinator until initial independent reviews are frozen.

| Existing material | Reuse in Phase 10.1 |
| --- | --- |
| Original Phase 4 archive and provisional labels | Original response text, proposed facts, source anchors and original evaluation identity are retained. |
| Phase 7A source-linked packet and claim plan | Used as the source for original status, exact cited spans, other admitted evidence, coverage notes, and all 39 verbatim draft claims or qualifications. |
| Phase 7A empty JSON template and Phase 4 review utility | Retained byte-for-byte. They bind a future formal submission to the original run. The Phase 10.1 Markdown keeps richer scope and support categories for humans. |
| Phase 7C.2 worksheet and Phase 4 CSV exports | The existing index and receipts remain valid. The new views place per-case content and blank entry fields together, avoiding manual lookup in the JSON and keeping label review independent. |
| Phase 7 mentor findings and DN09 traces | Retained separately with their AI-assisted and offline diagnostic attributions. DN09 contains 16 saved guard traces without generated Phase 6 answers. Only the Phase 4 DN09 response belongs to the semantic worksheet. |

The new [renderer](../../scripts/phase10_review_worksheets.py) uses `read_development` and the existing pinned packet loader. `label_worksheet` presents the 30 case labels, expected facts, source scope and complete anchor alternatives. `answer_worksheet` projects archived responses and exact passages by record key. The code adds no retrieval, scoring or hosted path. The independent label and answer forms carry no prefilled judgments. [Phase 4 baseline](phase4-baseline.md) · [Phase 7A packet and receipts](phase7a-semantic-baseline.md) · [AI-assisted findings](phase7a-mentor-findings.md)

## Verification and remaining decisions

| Observed archive or preparation count | Regular development | Oracle |
| --- | ---: | ---: |
| Archived records | 30 | 2 |
| Answered / insufficient evidence / conflict | 15 / 14 / 1 | 2 / 0 / 0 |
| Technical failures / missing responses | 0 / 0 | 0 / 0 |
| Resolved citation references | 15 | 2 |
| Exact cited span occurrences | 47 | 4 |
| Required facts / expected evidence units | 41 / 30 | 2 / 2 |
| Draft claims and qualifications / proposed marker links | 37 / 31 | 2 / 2 |
| Fully judged / partially judged / unsubmitted | 0 / 0 / 30 | 0 / 0 / 2 |

| Check | Result |
| --- | --- |
| `scripts.prepare_semantic_review verify` | All four canonical Phase 7A files verified, including the source-linked packet, DN09 comparison, verification report and original empty judgment template. |
| `load_frozen_corpus()` and `verify_historical_receipts(SavedContexts())` | All 34 frozen corpus and 50 historical artifact receipts verified. The original Phase 4 archive, provisional development labels and historical experiment captures remain intact. |
| `read_development()` and worksheet comparison | The worksheets match all 30 development IDs and the separate `P4-DD01@oracle` and `P4-DE01@oracle` controls. Questions, archived answer text, expected facts, anchor alternatives and actual cited excerpts matched the source packet. All 30 label verdicts, 32 answer assessments and 39 draft claim grounding fields are blank. The existing Phase 7C.2 index reproduced byte-for-byte. |
| `scripts.evaluate review` with the original archive and empty template | All 32 records returned unsubmitted with null correctness, completeness, grounding, citation support and abstention scores. DN09's 16 guard traces contain no generated answers. |
| `.venv/Scripts/python.exe -m pytest -q -rs --ignore=data/processed` | **286 passed, 12 skipped**, including all three new synthetic worksheet tests. With `HF_HUB_OFFLINE=1` and live opt-ins disabled, skips covered PostgreSQL, the cached model, reranking, the context tokenizer and Groq. FastAPI telemetry emitted one deprecation warning. |

The holdout receipt was verified as opaque bytes through the existing development loader. The source-label and archive views contain development records and their oracle controls only. No serving defaults changed, completed retrieval experiments were left intact, and no hosted generation ran. [Holdout incident](phase7b.1-holdout-isolation.md) · [Checkpoint gates](phase7-checkpoint-verification.md#open-requirements-and-roadmap-audit)

Phase 10.1 prepares the review. The human work still includes all 30 development label decisions, adjudication of source-backed proposals, independent review of the 32 archived records and resolution of disagreements. The original provisional labels, archive and empty human template remain preserved. The documented Phase 7A holdout incident requires independent disposition. Holdout label review and sealed evaluation still require separate authorization. Hosted validation and production configuration selection remain later Phase 10 scope. Secure student beta and usage analytics belong to Phase 11. Conversational RAG remains deferred. [Holdout incident](phase7b.1-holdout-isolation.md) · [Checkpoint gates](phase7-checkpoint-verification.md#open-requirements-and-roadmap-audit)

## Final engineering checkpoint

The check compared all 40 admitted chunk occurrences in the 32 saved records to the original Phase 4 archive. All 17 citation references resolve to the complete recorded source spans of their admitted chunks, in order. Ten admitted chunks, including five cited chunks, have an additional prefix in the exact text supplied to the model. The worksheet now shows that full text in a separate block when it differs from the displayed excerpts. The regenerated answer worksheet contains all ten full-text blocks, and the synthetic regression covers both a cited chunk with a narrower cited span and an uncited chunk with extra prompt text.

All 30 development labels, 30 regular answers, two oracle controls and 39 draft claims are represented with blank human assessment fields. All 34 frozen and 50 historical receipts, the canonical Phase 7A packet, original Phase 4 archive, original empty template and opaque holdout receipt were verified again. The targeted worksheet suite passed all four tests. The backend offline suite passed 287 tests with 12 opt-in skips and the same dependency deprecation warning. The mentor's approval covers engineering readiness only.

## Git scope

| Path | Worktree status |
| --- | --- |
| `docs/PROJECT_STATE.md` | Modified |
| `docs/ENGINEERING_JOURNAL.md` | Modified |
| `eval/reports/phase10.1-review-readiness.md` | New |
| `scripts/phase10_review_worksheets.py` | New |
| `apps/api/tests/test_phase10_review_worksheets.py` | New |

The checkpoint commit scope is the five approved paths above. The generated worksheets and verification outputs remain ignored local files under `data/processed/`.
