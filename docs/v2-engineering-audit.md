# V2 engineering audit and stopping plan

29 December 2026 · Local Docker beta · No provider calls or application changes during the audit.

## Decision

Keep the current build as a local, supervised demonstration. Freeze the model, embedding model, index, chunking and prompt for the next comparison. The project already demonstrates hybrid retrieval, citation tracing, deterministic calculations and evaluation. A student-facing release still needs an independent test and operational checks.

The next engineering decision is **which evidence deserves the limited context slots, and whether a proposed answer preserves its meaning**. Give this one bounded iteration. Do not start another cycle for every missed prompt.

## Evidence from the running build

I replayed 60 distinct, previously seen prompts against the running V2 image in a separate process. Generation was blocked. The sample consists of Student30 (local `eval/datasets/student30/cases.jsonl`), 24 unique prompts across the three recent V2 sets and the [six personal questions](../eval/reports/v2-personal-review.md). The last three runs overlap by four repeated questions. The historical holdout was left alone.

- [Route and passage inventory for 60 prompts](../eval/reports/v2-audit-routes.tsv). On both settings, 50 reached the generator boundary. The other ten produced four local answers, three clarifications and three refusals. All ten local replies were unchanged. An entry marked `needs_model` has no answer score.
- [Reference-page ranks for 28 parts](../eval/reports/v2-audit-pages.tsv). Student30 has 50 parts. Exclude the 22 marked for abstention whose references are only nearby context. The other 28 parts belong to 19 questions. A hit means at least one passage overlaps a listed document and physical page for that part. It may omit the needed sentence, condition or second source. Blank rank means absent at that stage.

| Stage | Parts with a reference-page hit | Questions with a hit for every supported part |
|---|---:|---:|
| Full hybrid candidate pool before section expansion | 28/28 | 19/19 |
| First seven hybrid candidates before expansion | 24/28 | 15/19 |
| First seven after section expansion | 23/28 | 14/19 |
| Admitted by V2 at default k=7 | 23/28 | 14/19 |
| Admitted in the diagnostic at k=14 | 27/28 | 18/19 |

The two runs had identical ordered candidate pools and expanded lists. Only the requested cutoff changed, with the same 6,500-token context budget and 1,024-token completion reserve. Across the 50 prompts reaching generation, admitted passages rose from 343 to 667. Passage counts do not measure billed tokens. Keep seven as the default until a comparison shows that the extra text helps answers. A one-part difference is insufficient evidence to discard section expansion.

| Failure | Observed mechanism | Decision |
|---|---|---|
| Q13 asks about CGPA and NPTEL credits | The first credit-cap reference went from rank 9 to 13. The short personal question retrieved the cap. At 14, Q13 recovered the actual transfer rule. | Test selection across requested parts. A model cannot reliably supply a missing rule. |
| Q22 asks about festival dates and volunteering | A reference to on-duty paperwork moved from 5 to 10 as the first seven slots filled with calendar chunks. The recovered passage alone does not establish an exemption. | Protect evidence for the second topic before adding neighbors. |
| Q01, Q02, Q05 | First relevant pages for the missed parts ranked 10, 19 and 8. At 14 the medical hit was an upload step, and the grade table covered one version only. | Check specific facts and applicable versions. A page match can overstate success. |
| Personal questions P03 and P04 about fests | Neither Samgatha nor E-Summit reached either initial pool. Doubling the cutoff did nothing. | Broad event discovery is a separate retrieval problem. Do not claim a complete event directory. |
| Airport directions | The [personal review](../eval/reports/v2-personal-review.md) found disordered labels from the right page. | Treat an unreadable diagram as a source-quality limit. Defer travel advice outside the initial academic scope. |

## Answer checks

I supplied controlled drafts directly to [V2 validation](../apps/api/app/answering/sections.py#L138) using the P05 and P06 passages shared by both runs. No draft was sent to a user. Both true controls passed.

| Controlled change to a supported claim | Validator result |
|---|---|
| Change prior approval from required to unnecessary | Accepted the reversal |
| Change nine transferable credits to nine courses that may be completed | Accepted the wrong unit and meaning |
| Replace nine credits with 9,876 credits | Rejected the unsupported number |

These probes demonstrate a limitation, not its frequency. Reference IDs, exact passage matches and numbers alone cannot establish support for a claim. A reviewed answer must preserve the actor, action, unit, requirement, exceptions and scope. The personal NPTEL answer is a real example of losing the transfer condition. The approval reversal above is a synthetic test only.

## What to keep and what to simplify

| Component | Recommendation |
|---|---|
| [Beta wiring](../deploy/beta/app.py#L112) and [hybrid retrieval](../apps/api/app/retrieval/advanced.py#L495) | Keep dense + BM25 fusion, course identifier matching and one provider attempt. The deployed V2 uses section context. The cross-encoder is disabled. The separate policy-priority branch is bypassed. Preserve the older beta for rollback, but stop adding features there. |
| [Section expansion](../apps/api/app/retrieval/sections.py#L54) | It inserts neighbors of early hits ahead of much of the ranked list. Measure displacement before adding more special cases. Keep scope checks, including the final defense before admission. |
| [Structured answers](../apps/api/app/answering/structured.py) | Keep exact calendar rows and score arithmetic backed by verified pages. They solve reproducible tasks without model cost. |
| [Routing](../apps/api/app/structured.py#L36) and [multipart checks](../apps/api/app/answering/sections.py#L51) | Keep working safeguards. Wording patterns, semester headings and two separate term parsers are brittle. Consolidate only where a test demonstrates a discrepancy. Avoid growing a list of exact phrasings. |
| [Shared validation](../apps/api/app/answering/grounded.py#L256) | Keep number, code and reference checks. Focus negative tests on reversed obligations and switched units. Avoid a blanket relaxation or a second model call. |
| Model and corpus | The older matched model comparison (local `eval/reports/student30-20b-vs-120b.html`) and evidence experiment (local `eval/reports/oracle-probe.html`) do not establish a reliable 120B advantage. Neither is a current V2 head-to-head test. No model swap or wholesale reindex is justified here. |

No evidence establishes deliberate answer memorization. The concrete risk is selection bias. The [multipart run](../eval/reports/v2-multipart.html) contains three repeats and three new developer prompts, two from one notice. Its ordered passages match today's default on 6/6. Only 7/12 [fresh-12](../eval/reports/v2-fresh12.html) and 5/10 [acceptance](../eval/reports/v2-acceptance.html) contexts match today. The earlier prompt version also differs. Do not pool, replace or retroactively upgrade these scores.

## One remaining iteration, then a decision

**Proposed budget** · One working day of offline work, one candidate, no extra model calls for tuning. If an improvement fails its check, retain the baseline and record the limitation.

1. **First protect meaning.** Use the existing source checks to test requirement versus permission, credits versus courses and completion versus transfer. Require the negative examples to be rejected or qualified while their true controls still pass. Include unseen wording variants and positive exceptions. If this fails, withhold unverified policy advice from the pilot scope. Do not rely on generic uncertainty boilerplate.
2. **One ranking experiment.** At k=7, reserve space for complementary evidence from the original ranked pool before adding adjacent passages. Compare the same 28 parts and the six personal prompts offline. Require a recovered factual passage on a multi-topic question, no lost verified support on the comparison set and no wrong-term additions. Keep the token budget fixed. No special cases keyed to event names, course codes, question IDs or answers.
3. **Freeze and stop.** Record the candidate image, corpus snapshot, prompt and settings. Preserve the tested source files in a reviewed version-control checkpoint. The workspace currently contains untracked V2 modules and Compose files. Git HEAD alone cannot reproduce the running build. A local rollback tag is not a durable release record.

### One evaluation, once the candidate is frozen

**Outcome recorded 30 December** · [Release review](../eval/reports/v2-final.html) and [source checkpoint](sections-v2.md). The frozen build scored 15/20 on answerable questions and 8/10 on boundary cases. The local demo has since gained structured curriculum lookup. The original plan below is preserved.

Use the [existing release objectives](ENGINEERING_JOURNAL.md#student-beta-release-plan) with a proposed 30-question mix. Freeze the references, required facts and unacceptable claims before the run. Keep it separate from every development set and the project's historical holdout. No generation was run or scheduled by this audit.

- **20 answerable** across procedures, policies, curricula and calendars. At least 17/20 must answer every requested part correctly with applicable evidence.
- **10 boundary cases** comprising four partially answerable, three ambiguous and three unsupported. At least 9/10 must handle the gap appropriately. A partial answer must also deliver the supported facts. Report each group separately.
- **All responses** require at least 95% supported factual claims across the sample, counting each factual claim once. Zero unsupported consequential decisions about eligibility, deadlines or penalties. Record first-attempt provider errors as delivery failures. Keep the existing 30-question regression reliability check separate.
- One attempt per case, up to 30 live calls across available free-tier windows. Pause on a rate limit and resume only unattempted cases. No editing mid-run, cherry-picking or retrying failures for credit.

**Exit decision.** Passing supports supervised local student testing. If no independent reviewer is available, label the result developer-led and finish as a portfolio demo. A noncritical miss keeps the demo scoped to verified tasks. An unsafe miss blocks student reliance on the affected task. Record the failure and close the cycle instead of tuning on the final set. Public hosting remains a separate decision under R5–R6, including feedback, privacy, quotas, monitoring and rollback.

### Audit identity

- Docker image `sha256:6dfa597185ec806e96b2a7a20d40bb3a86a154efc213835285a0dd26d22d1235`
- Corpus snapshot `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` · 24 documents, 1,417 structured chunks.
- The two TSVs store rank observations and shortened chunk IDs unique within this snapshot. The audit used an isolated process with a blocked generator. It did not measure new live quality, cost or latency.
