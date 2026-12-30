# Ask-IIITDM engineering journal

## 30 December 2026 · Admission year and curriculum edition

On the [Azure demo](https://ask-iiitdm.centralindia.cloudapp.azure.com/), adding “batch” to a CSE semester request sent the question to GPT-OSS 20B. It returned insufficient evidence. The PDF identifies the curriculum year but does not establish which admission cohorts it covers.

In `1ff1c41`, [curriculum lookup](../apps/api/app/retrieval/curriculum.py) and [section selection](../apps/api/app/retrieval/sections.py) share a parser for admission years. For a supported course or semester request, an admission year alone now triggers clarification using the editions available after filtering. An explicit curriculum year still selects the matching table. Questions about policies and comparisons stay outside the simple table lookup.

The [offline suite](../apps/api/tests/test_curriculum.py) checked explicit editions and batch wording for all 88 semester tables. The API suite had 573 passes and 13 skips. All 59 frontend tests and TypeScript checks passed. After the API rollout, four HTTPS checks used zero model calls. The CSE request asked which edition applied, the explicit 2025 edition returned eight entries from page 3, and an Engineering Physics request and reverse course lookup both asked for clarification. These checks do not rescore the frozen evaluation.

## 30 December 2026 · Final three first attempts

The [frozen V2 evaluation](../eval/reports/v2-final.html) is complete. The pinned image ran T22–T24 on GPT-OSS 20B. The original 27 ledger rows remained byte-identical. The runner now reports all cases finished. No retries or runtime changes.

| Case | Review against the frozen criteria |
|---|---|
| T22 · Miss | Correctly declined personal approval access. The seven selected passages missed the upload instruction on p4 of the Jan–May 2026 attendance circular. The answer should also have given Institute Login → Academics → Student Leave. |
| T23 · Delivery failure | Groq returned HTTP 400 with a structured-output validation failure. The app displayed an evidence fallback. The context also omitted item 29 on FAQ p6, which permits repeating a failed NPTEL elective or registering for a new course. Future department offerings were unknown. |
| T24 · Appropriate | The Oct 30 and Nov 1 dates agree with the returning-student calendar p1. The assistant withheld the price. It could have named the price explicitly and omitted the redundant new-intake citations. |

Final outcome was 15/20 complete answers and 8/10 appropriate boundary responses (2/4 partial, 3/3 clarification, 3/3 abstention). Both thresholds were missed. The source check supported 50/51 claims (98.0%). Requiring visible citation coverage as well gives 48/51 (94.1%). All 27 quoted spans across 25 citations matched the indexed chunks. No unsupported eligibility, academic deadline or penalty outcome was observed.

Of 30 prompts, 13 were local and 17 went to Groq. The 16 HTTP 200 calls reported 33,138 tokens in aggregate. The HTTP 400 call had no usage data. The final header showed 53 requests remaining at that moment. The snapshot, prompt and per-case attempt counts were verified. The newer curriculum lookup was not part of this evaluation.

## 29 December 2026 · Curriculum lookup

Two student prompts exposed different failure modes. For a CSE semester list all seven retrieved passages were FAQ entries. For course placement the right table reached the model but the reply was still withheld. V2 now checks the existing filtered structured snapshot for complete semester tables before applying the hybrid cutoff. The [parser](../apps/api/app/retrieval/curriculum.py) restores split rows, keeps alternatives in one slot and separates summer headings. The [renderer](../apps/api/app/answering/sections.py) requires every selected chunk to survive scope and context checks. It cites original pages and avoids generation. Richer questions continue through the ordinary pipeline.

Offline observations on the 24-document snapshot

- All 88 scoped list prompts across 11 curricula returned their intended table. The 60 previous development prompts kept identical routes, admitted chunk IDs and local answers. Generation was blocked, so this does not measure regenerated answers.
- Systematically querying the indexed titles and individual usable codes with explicit branch and edition recovered the expected semester for 648 title occurrences and 547 code occurrences. These are catalogue consistency checks. They do not predict success on arbitrary paraphrases.
- Checked the extracted titles against the semester sections in the original PDFs. The Design Engineering 2025 semester 4 row for Design of Engineering Components has overprinted digits on PDF p2. Its merged identifier is omitted from answers. The Engineering Physics 2025 code for Classical Mechanics and Relativity is visually in semester 2 although the text layer puts the code at the end of the page.
- The full API run passed 556 with 13 skips. After refining title matching, 99 focused tests passed, including four new title/scope regressions. The installed FastAPI service returned HTTP 200 with zero model attempts for both reported questions and both year-specific CSE lists. The 2020 CSE semester 5 citation includes the heading on p2 and the rows on p3.

The demo API uses image `sha256:95a1acde947ab01f01c74f237716b423418219fcb6a05f359be00d61df813245`. Rollback is tagged `ask-iiitdm-beta-api:sections-v2-before-curriculum`. The evaluation image remains pinned separately. No Groq calls, model changes, reindexing or result rescoring.

## 29 December 2026 · Simplified question entry

Removed the five student-facing selectors. They required exact manifest labels, and picking one could exclude relevant shared documents. The web client sends the trimmed question and an empty filters object. API consumers retain the same metadata filtering options. The original query can be edited and resubmitted, with no conversation history sent to the model. The example buttons populate the text area without sending a request. Public Sans and the campus illustration ship with the web app. No external font requests are required.

This is a frontend change. The previous local web image is tagged `ask-iiitdm-beta-web:sections-v2-before-ui`. The evaluation candidate API, source corpus and 27 recorded first responses remain frozen.

TypeScript checks, 54 frontend tests and the production build passed. Browser checks covered desktop and mobile, mock conflicts, citation navigation, editing and error recovery. The V2 web-only update preserved the API container ID. Both local homepages and readiness endpoints returned HTTP 200. No live answer requests were sent.

## 29 December 2026 · V2 portfolio release, source 87157dc

Kept GPT-OSS 20B, the index, k=7 and the 6,500-token budget fixed. The selector can reserve a passage for the last part of a question before taking more neighboring passages. Added sentence-level checks for reversed permissions, courses versus credits and credit transfer versus completion. These checks cover particular wording and cannot establish general entailment. The new tests reject inverted approval and incorrect unit examples and retain the valid controls.

The same 60 offline prompts had identical raw pools and routing counts (10 local and 50 needing generation). The [28 supported parts](../eval/reports/v2-final-retrieval.tsv) gained FAQ p4 on Q13.2 and attendance p4 on Q22.2, with no prior page hits lost. The latter still lacked the full exemption. Q29 changed order. F08 retained the target row but added unrelated FAQ material. The six personal prompts were unchanged. Broader event discovery remains weak. API tests passed 539 with 13 opt-in skips. The web typecheck and 51 tests passed.

The [release review](../eval/reports/v2-final.html) is developer-led. The 30 questions and criteria were frozen before execution. No exact repeats were found across 142 prior prompts, though subject matter overlaps. Thirteen replies used local logic and 14 calls returned HTTP 200 without retries (29,375 reported tokens). The last response reported one request left. The runner paused before T22–T24. Only the evaluation harness gained guarded resume support after that pause. The source image and criteria stayed fixed.

Fifteen of 20 answerable questions met all criteria. T02 asked for unnecessary scope despite sufficient evidence. T05, T06 and T18 lacked decisive passages. T13 lost a festival day on a row shared with a holiday. Boundary results are 1/1 partial, 3/3 clarification and 3/3 abstention so far. All 23 quoted spans matched indexed text across 21 citations. Source review supported 48/49 distinct facts. Requiring visible citation coverage as well gives 46/49 because T27 stated two correct grading scales without a source. No unsupported eligibility, academic deadline or penalty decisions were observed. This first-attempt sample is separate from the historical 30-question regression and cannot establish student readiness.

The 17/20 requirement failed, so the build stays a local portfolio demo. See the [runbook and frozen identities](sections-v2.md) for resumption and rollback. Avoid further changes based on these questions.

## 29 December 2026 · [V2 engineering audit and stopping plan](v2-engineering-audit.md)

Replayed [60 distinct development prompts](../eval/reports/v2-audit-routes.tsv) with generation blocked in separate processes on the current image. Compared default k=7 with k=14 under the same token budget. Both produced ten local decisions and reached the model boundary on 50 cases. [Student30 page overlap](../eval/reports/v2-audit-pages.tsv) reached 28/28 supported or conditional parts somewhere in the original pool, 24/28 in the first seven hybrid results, 23/28 in admitted V2 context, and 27/28 with the larger cutoff. Reference-page matches do not establish complete support. The same broad event names were absent from both candidate pools.

The standalone validator accepted synthetic reversals of prior approval and a change from transferable credits to completed courses. It rejected a fabricated numeric value. These are controlled checks, not live model failures. Left the deployed system, model and frozen scores unchanged. Proposed one offline iteration and one independent evaluation, with a portfolio-demo stopping point if independent review remains unavailable.

## 29 December 2026 · [Multipart live comparison](../eval/reports/v2-multipart.html)

Kept the model, index and request limit fixed. V2 separates recognizable private and live-availability questions before document retrieval, adds the appropriate local limitation and keeps the supported reply. The prompt asks for each fact's subject. For course codes in a cited semester list, V2 can restore a missing group label or reject inconsistent groups. The rules depend on recognizable wording and headings. They cannot verify arbitrary relationships in prose.

Froze [six criteria](../eval/datasets/v2-multipart/cases.tsv) before editing. The three new prompts have no exact duplicates among 133 earlier questions. The candidate run (local `eval/datasets/v2-multipart/run.ps1`) used six successful 20B requests, zero retries, 13,018 tokens and no external judge. The last header showed six remaining. Raw results are in `data/processed/v2-multipart.jsonl`. See [row export](../eval/reports/v2-multipart.tsv). A02, A05 and A06 all recovered the expected facts. Earlier term filtering helped A06. The three new cases met their criteria, with two covering the same registration notice. A05 and A06 appended unnecessary uncertainty and M01 used overly broad transaction wording. Reviewed citations and checked all seven spans against their indexed chunks.

Focused suite passed 154 tests with two skips. Full API suite passed 530 with 13 skips, including the focused tests. No further model calls. Switched only the local V2 image and confirmed HTTP 200 in sections mode. Rollback tag `ask-iiitdm-beta-api:sections-v2-before-multipart`. Next collect independent student feedback before tuning again.

## 29 December 2026 · [V2 acceptance run](../eval/reports/v2-acceptance.html)

Froze [nine new cases and one follow-up](../eval/datasets/v2-acceptance/cases.tsv). The input file hash is checked by the runner (local `eval/datasets/v2-acceptance/run.ps1`). The service received only question text. Four responses ran locally and six 20B requests succeeded on the first attempt, using 12,818 reported tokens. Live request headers declined from 14 after the first request to nine after the last. Raw data in `data/processed/v2-acceptance.jsonl`. The misconduct follow-up passed separately. No exact repetition among the nine new questions against 124 prior prompts. Developer review only, with topic overlap.

Five fresh cases met the criteria, including three of six answerable cases. A02 had shared appliances in context but no claim reached validation. A05 omitted the correspondence between two courses and semesters. A04 cited December 18 for midterm results. The matching passage was real, but the October 21 event was missing from context. A06 was local. A relevant notice fell from rank 9 to 13 after expansion. All seven retained passages were then excluded by term.

After freezing these outputs, filtered dated notices before truncation and routed dated midterm results and slots through the page-verified calendar lookup. Added a check against citing general results for a midterm claim. Offline tests passed 145 with two opt-in skips. The local candidate returned September 26 and October 21 for A04, February 23 and March 9 for O1, preserved O4's conflict and retrieved the July–November E7 rule for A06. No new Groq calls or rescore. Switched only local V2 to the checked build, saved `ask-iiitdm-beta-api:sections-v2-before-acceptance` for rollback and verified readiness HTTP 200. Remaining release risks include partial answers, missing pair labels and unreviewed procedural advice.

## 29 December 2026 · V2 offline corrections and local pilot build

Applied curriculum restrictions before the hybrid top-k, preserved explicitly compared branches and versions, and recognized older CSE AI specialization labels. Verified handbook editions can identify a source without licensing numeric claims. Clarifications ask for the missing exam only. Personal transaction and unavailable-calendar replies now explain the specific limitation. Added alternate examples, negative numeric cases and multi-source checks. No answer key, course-specific answer, new model or reindexing in the application.

The full suite exposed a historical contract mismatch. The optional disposition field on the baseline ModelAnswer changed the frozen request bytes. Restored that model's three-field schema while keeping disposition on AnswerResult and the separate grounded plans. The original manifest and payload checks then passed without changing any receipts. Full API run 512 passed and 13 skipped. Following the single-attempt change for the V2 Docker beta, the focused suite passed 139 and skipped two, including mocked HTTP 429, timeout and outage checks among the passes. Web tests passed 51/51. Zero live generation requests.

The normal offline build lacked the PyTorch install layer. Reused the installed image and copied in the API package and beta entrypoint without downloading dependencies. Saved the old V2 tag as `ask-iiitdm-beta-api:sections-v2-before-offline`. Both readiness endpoints and the V2 homepage returned HTTP 200. Verified retry configuration in the running image with generation blocked in a separate process. [Detailed checks and limits](sections-v2.md#offline-regression--29-december-2026).

## 29 December 2026 · [V2 fresh 12](../eval/reports/v2-fresh12.html)

Froze [questions and criteria](../eval/datasets/v2-fresh12/cases.tsv) before running the section service inside the V2 container. Only IDs and questions went to the harness. No exact match among 112 earlier prompts, with topic overlap. Developer-authored and scored. No production code changes during scoring. [Row export](../eval/reports/v2-fresh12.tsv). Raw results are local in `data/processed/v2-fresh12.jsonl`.

Five local decisions, seven GPT-OSS 20B requests, six completions with 13,652 reported tokens, zero retries. Stopped on the F08 rate limit, then ran only the unattempted F09 when resuming. F08 had the correct misconduct row in S1. Its HTTP 429 counts against delivery, with no content judgment. Overall 9/12 met the criteria, or 9/11 among returned responses. Fully answerable 6/8, mixed 0/1, clarification 1/1 and abstention 2/2. F10 asked again for known marks. F11 mentioned an irrelevant ordinance when it should explain lack of portal access. All ten quote spans matched the structured snapshot after whitespace normalization.

Offline replay through `_verified_claim` reproduced both missed answers. In F06 the model paired the correct Mechanical Engineering row with Smart Manufacturing. Using only the Mechanical Engineering row validated both claims. In F09 the cited handbook pages supported Arjuna but omitted the edition year. Removing the repeated year validated the name. Injecting an unsupported number still failed in both experiments. These checks isolate rejection causes only. They do not rescore V2. Use these cases for offline tests and keep live evaluation separate.

## 29 December 2026 · V2 section retrieval (local `eval/reports/sections-v2.html`)

Reused the installed 1,417 structured chunks with same-document neighbors and complete table rows under the existing token budget. V2 defaults to seven candidates, preserves explicit request options and uses independent claim validation. Course credit conflicts use source rows locally. No model change or reindexing. [Deployment and limitations](sections-v2.md).

The scored run used 10 GPT-OSS 20B calls, 19,378 reported tokens, zero retries and one local decision. On seven paired questions the original used 18,584 tokens and V2 used 13,742. O3 and O7 improved to complete. O1 regressed by importing an October date into the January–May calendar. O2 still missed the physical submission, and O5 left the 30-day total implicit. The remaining four prompts were three new developer checks plus the disputed course table. All 18 quote spans matched the structured snapshot. The source conflict was explicitly identified. No release claim.

After scoring, reused the scope compatibility check before admission. Offline verification used a stub generator on all 11 prompts. Six contexts changed. Only five were identical to the live inputs. HTTP verification over port 8090 confirmed the local conflict response with zero model attempts. The unchanged original service reported grounded mode on port 8089. Local files under data/processed are v2-sections.jsonl, v2-live.jsonl and v2-verified.jsonl.

## 29 December 2026 · Model and evidence comparison (local `eval/reports/oracle-probe.html`)

Isolated the 20B and 120B generators with the same prompt and verified excerpt pairs, then with matching top-five hybrid chunks. The fifth condition was the existing 20B beta. Recorded 40 responses with 67,153 total tokens. The initial reserve check paused at 22 calls. The distinct model headers allowed finishing the remaining 18 within the agreed total cap. Final observed balances were 13 on 20B and 84 on 120B. No live pipeline changes.

Both models produced the requested facts in all seven comparable oracle cases but added unsupported content in three. With ordinary evidence the written notification row fell outside retrieval, and both simple models covered six, with three fully supported. The beta had three supported complete answers. Trace review showed a correctly cited advisor signature dropped by validation and accepted historical HTTA facts replaced by a clarification. The new 2025 CSE question exposed a PDF conflict between pages 3 and 33. It is retained in the report but excluded from the main score. See criteria, artifact links and protocol (local `eval/datasets/oracle-probe/README.md`). Keep these prompts for regression only.

## 29 December 2026 · Frozen evaluation (local `eval/reports/blind-release.html`) and follow-up (local `eval/reports/release-followup.html`)

Resumed 22 pending questions after verifying the frozen hashes and API tag. The previous eight cases were left untouched. Across both days the pipeline issued 28 provider requests and two local responses. B06 was rate-limited and B22 fell back to a lecture excerpt after schema rejection. The key stayed outside the pipeline. Row review (local `eval/reports/blind-release.tsv`) retains NotebookLM labels. Its missing calendar made B28 a false abstention. The signed-off targets remain unmet even after correcting that case. Original key gave 3/18 complete and 4/10 appropriate withholding. Corrected counts were 4/19 and 4/9. Neither partial case was handled fully. This is developer assessment against local sources, without independent human review.

After collecting responses, added calendar result rows, preserved wrapped clauses and workflow sequences, kept combined questions from selecting just a minor table, checked lecture totals against semester sums and separated exam materials from answer scripts. The ten-case comparison used eight Groq calls and two local decisions. B01, B05, B20 and B22 recovered requested facts. B10 improved partially. B15 and B17 remained unresolved. B12, B25 and B28 retained correct answers. Added bounded date and Roman semester validation afterward. Offline reconstruction from saved claim text and references recovered B10's deadline and part of B17. The rebuilt API returned ready. Artifacts under data/processed are blind-release.jsonl, release-candidate.jsonl and release-validation.jsonl. These selected checks do not supersede the original benchmark.

## 28 December 2026 · Blind release checkpoint (local `eval/datasets/blind-release/checkpoint.md`)

NotebookLM reported readable excerpts for 19 of 24 sources. Separated 30 questions and provisional labels. Frozen hashes and prior prompt version matched. Two local answers, five successful Groq calls, then B06 returned HTTP 429. No retries or tuning. Verify scope and possible false negatives against original PDFs before scoring. The incoming cohort calendar, for example, contains both date ranges requested by B28.

## 28 December 2026 · Transfer check and prompt rejection (local `eval/reports/policy-transfer.html`)

Froze five developer probes (local `eval/datasets/policy-transfer.tsv`) with minimum evidence before changing the prompt. The isolated candidate used ten GPT-OSS 20B calls, 16,096 tokens and one local lookup. No retries. Four requests remained on the final header. All 15 cited quotations matched indexed text. The five FAQ probes produced two complete, two partial and one missed response. Six development questions produced one complete, four partial and one misleading response. The model overstated a disciplinary outcome despite referring to a recommendation. One live sample per question cannot isolate prompt effects from generation variability.

Restored the previous prompt. Kept scoped handling of repeated personal credit balances, comparison against each cited progression threshold, a stricter penalty check and removal of irrelevant transcript disclaimers. No additional document patterns, retrieval changes or model training. Focused suite passed 118 with two skips. Rebuilt policy-guard-20b and verified readiness. Replayed 16 prior cases with matching selected evidence for saved drafts. Only U08 and U14 changed. The company list remains unverified. Local traces are transfer-cycle.jsonl and guard-verified.jsonl under data/processed. No independent validation yet.

## Policy beta · Before, first pass and replay (local `eval/reports/policy-cycle.html`)

Kept the snapshot, structured lookups and GPT-OSS 20B. Prioritized complete provisions within the filtered corpus and read explicit table entries locally. Preserve disagreement across historical and newer rules. When synthesis fails, show bounded excerpts for supported topics. Source-specific patterns need rechecking if the PDFs change.

Selected 12 prior failures (4 misleading, 6 misses and 2 errors) plus 4 new probes. First pass used 9 Groq requests, 9,658 tokens and no retries. The final header showed 13 remaining. U22 turned discretionary permission into a denial. V1 confused the offering department with eligible departments. Tightened validation and minor matching, then rebuilt policy-20b. Offline replay used 8 local decisions and 8 saved drafts with identical selected evidence. U13, U22 and U24 used excerpt fallback. All 27 quotes matched admitted text after whitespace normalization. Focused tests passed 113 with 2 skips. Readiness passed.

Developer assessment after replay was 6 complete and 6 partial among the selected failures and 4 complete probes. U08 and U09 omitted available evidence. U14 left the numerical comparison to the student. Three excerpt responses still need clearer synthesis. No independent scoring or new overall accuracy estimate. Local traces are data/processed/policy-cycle.jsonl and data/processed/policy-verified.jsonl.

## 28 December 2026 · Structured beta regression (local `eval/reports/unseen30-structured.html`)

First attempts on the same 30 questions (local `eval/datasets/unseen30/questions.jsonl`) with the frozen snapshot and prompt. Local cases ran first. No application, model, index or deployment changes during evaluation. Per-question results (local `eval/reports/unseen30-structured.tsv`) compare earlier and current answers. Raw diagnostic traces remain under data/processed/unseen30-structured.jsonl.

Manual AI assessment gave 11 complete, 2 partial, 6 missed, 4 misleading, 5 safe withholdings and 2 errors. Eight grades improved and three regressed. The four misleading cases were E grade attribution (U07), disciplinary consequences (U09), departmental eligibility (U26) and backlog history (U27). U08 and U24 failed structured output. All 27 excerpts across 23 citations matched the indexed text and metadata. This does not establish support for every claim.

11 local replies, 17 successful generations, two provider rejections. Recorded tokens fell from 81,863 to 49,020. Median and nearest-rank P95 were 0.84 and 1.57 seconds on completed service calls, excluding quota waits. This reused development set measures regression performance only. No student acceptance estimate.

## 28 December 2026 · Structured routing and local arithmetic (local `eval/reports/structured-routing.html`)

Kept the index and model. Queries for supported events use dated and batch-labelled calendar rows. Select boundary rows from the eligible snapshot, verify extrema on the full matching single-page calendar and require the cited rows in admitted evidence. The calculation path requires labelled mid-sem and end-sem scores and a standard grading notice with a documented weighting and threshold. Compare exact decimals before rounding the displayed percentage. Uncertain scales require clarification. Neither attendance eligibility nor final grades are computed here.

For split curriculum tables, resolve the semester and credit column on the ready table segment with the matching source hash and span. The quoted row remains in the admitted chunk. This recovered both versions of CSE Operating Systems and Smart Manufacturing Electrical Drives.

Focused suite passed 108 tests with two skips. In 18 targeted HTTP checks through the web proxy, 17 used no generation, with median service time 95 ms. One grounded SIDI query used 1,335 Groq tokens. All 25 excerpts matched their indexed chunks and citation locations. Seven prompts were fresh technical checks. Saved responses are in data/processed/structured-smoke.jsonl. The sample includes two clarification requests and a withheld 2027 calendar date. These checks do not test arbitrary policy combinations or establish student satisfaction. The prior misleading policy responses remain release blockers.

## 28 December 2026 · Controlled generation diagnostic (local `eval/reports/unseen30-abc.html`)

Fixed 14 development questions including U29 as the unsupported control. A used saved student replies. B checked exact selected passage equality against A before every call. C used manually selected physical page excerpts, including table headers and event rows. Both experimental arms used plain generation with GPT-OSS 20B, low effort, temperature zero and 1,024 completion tokens. See input preparation (local `eval/datasets/unseen30/prepare_arms.py`) and experimental runner (local `eval/datasets/unseen30/experiment.py`). Private raw outputs live under data/processed/unseen30-B.jsonl and unseen30-C.jsonl. A to B changes generation and validation together. C approximates better evidence and cannot establish a model ceiling.

Useful content on 13 questions with evidence was 2 / 7 / 8 for A / B / C, with 4 / 5 / 5 misleading answers. All withheld the unsupported curfew. The raw outputs often omitted exact citation keys. Both experimental approaches were rejected for release. B and C used 37,956 and 12,921 tokens. U20 still read practical hours as credits in C. U27 copied personal history from an FAQ example.

Retained production safeguards. Scoped metadata validation, intact curriculum table reading and ISO examination row checks passed 90 focused tests with 2 skips. Offline replay suppressed U11's incorrect November 27 claim. U24 had no saved draft. Rebuilt the local API and checked eight selected prompts through the proxy. Four ran locally and four used 8,649 tokens. U11 returned both correct exam dates live. U02 remained unanswered and U24 omitted the mandatory parent meeting detail. Manual AI review only, no claim of student acceptance.

## 28 December 2026 · Frozen 30-question run (local `eval/reports/unseen30.html`)

See dataset, source checks and rubric (local `eval/datasets/unseen30/README.md`), per-question review (local `eval/reports/unseen30.tsv`) and ungraded replies for a separate reviewer (local `eval/reports/unseen30-blind.json`). No changes to production code, model, prompts or corpus. The run used the existing cycle-20b Docker image. The service received 30 question strings. U23 resolved locally. Of 29 Groq requests, 27 succeeded with 81,863 recorded tokens. U19 returned HTTP 400 and U24 failed structured output. Resumed at U20 after U19. Neither error was retried. No 429. Median/P95 service times for 28 completed responses were 1.09/3.23 seconds excluding pacing. Raw traces stay in data/processed/unseen30-live.jsonl.

Manual AI review found 3 complete, 4 partial, 12 missed, 4 misleading, 5 safely withheld and 2 errors. Useful coverage was 7/25, or 6/24 excluding the U25 paraphrase. Unsupported questions did not receive fabricated specifics, although some clarifications were unhelpful. These results do not measure human satisfaction. The previous 12/15 diagnostic result used selected development questions and replay after fixes, so the difference is not a measured regression.

All 14 excerpts across 13 citations matched indexed chunks and page metadata. The claims still confused E with W (U07), instruction with exams (U11), ECE with Mechanical and practical hours with credits (U20), and general eligibility with department-specific ML restrictions (U26). All reference phrases were present in selected context for 8 of 12 misses, a diagnostic signal with formatting and OCR limitations. U06 and U15 lost correct drafts over year metadata. U27 shows why simply disabling number checks is unsafe. Keep local.

## 27 December 2026 · Grounded 20B diagnostic (local `eval/reports/student-cycle.html`)

Kept the model, index and hybrid infrastructure fixed. Selected 12 originals and three follow-ups with prior 20B replies for a targeted comparison. F06 had no successful baseline. Three new authored probes covered minors, honours credits and an unknown current price. This was a combined intervention with manual grading, without an independent ideal-evidence arm. No causal effect per component can be inferred.

Shortened the generation instructions, narrowed explicit FAQ requests, promoted calendar evidence and kept attendance clauses together. Added checks for unsupported roles, procedures and exam types. Preserved dated add/drop evidence and separated table totals from shortage guidance. A provider schema experiment failed once and was removed. Paced live calls with SDK retries disabled for the evaluation. Reused captured drafts when selected passages were unchanged, then replayed all 19 locally with new generation disabled. All 22 revised quotes matched indexed texts, document IDs and page metadata. Private traces remain under data/processed/student-{cycle,final,reviewed}.jsonl.

Matched grades moved from 2 complete, 4 partial, 3 misleading and 6 missed to 6 complete, 6 partial, 1 safe withholding and 2 missed. The weaker Q03 answer retains an upload deadline alone. Q24 reports registration week but its disclaimer is ambiguous. F06 and N3 withheld prices, N1 and N2 answered the requested facts. An independent HTTP repeat of F02 added unverified acronym expansions. No student acceptance or P95 estimate. Keep the beta local.

Final focused tests passed 83 with 2 skipped. The earlier full API run had 385 passed, 13 skipped, 25 failures and 24 setup errors in the same historical replay and manifest checks documented below. No authorization records or frozen manifests changed. Rebuilt the API as cycle-20b and verified web HTTP 200, readiness and a grounded GPT-OSS 20B answer through the proxy.

## 26 December 2026 · Matched model evaluation (local `eval/reports/student30-20b-vs-120b.html`)

Reused the successful 20B baseline and ran 35 paced Groq requests with a process-only 120B override. F06 had no successful baseline and was excluded. Verified model IDs and matched question text, snapshot, embedding configuration, retrieval strategy, prompt version, generation settings, context budget, admitted counts and estimated input sizes. One run per model at different times. No API failures in the matched set.

Manual review of student-visible replies gave 20B / 120B counts of 4 / 3 complete, 7 / 5 partial, 3 / 4 misleading, 10 / 10 justified withholding and 11 / 13 missed help. Twenty grades matched. Total tokens were 108,585 / 112,635 and median generation was 0.90 / 1.05 seconds. All 33 / 34 quotes matched the corresponding chunks and page metadata. The 120B hostel procedure on Q17 shows how genuine citations can still accompany invented instructions. Q08 improved with the extra-semester remedy. Q24 lost dates over zero padding. F02 failed for both models.

Keep the beta on 20B. Test role and procedure support, date normalization and per-claim recovery offline before another replay. These are engineering judgments on a development set and five authored probes. Student acceptance remains unmeasured. Local 120B artifacts are data/processed/student30-full-120b.jsonl and data/processed/student30-grades-120b.json.

## 26 December 2026 · Full reduced-context evaluation

Paired review (local `eval/reports/student30-full-reduced.html`) against the last full R2 run. GPT-OSS 20B with retries disabled. R2 had 8 errors, 19 insufficient-evidence replies and 3 answers. The new run had 0 errors, 6 insufficient-evidence replies, 14 clarifications and 10 answers. The ten answers included two complete scoped replies, six partial and two misleading. Ten unsupported requests were safely withheld, including eight clarification replies. This measures withholding separately from conversational quality.

The six new prompts and expectations (local `eval/datasets/student30/fresh-check.jsonl`) were fixed before generation. Two complete, one partial, one missed answer after rejection of a nonexistent ID, one misleading combination of FAQ and circular, one provider 429. No retries. Totals were 92,692 tokens for the 30 and 15,893 for five fresh responses. The earlier R2 total omitted failed calls. Across 35 model responses all 33 quotes matched the indexed text for their 22 citations. Q11, Q20 and F03 show why source presence alone cannot establish entailment. Manual grades are development judgments. Raw responses are local in data/processed/student30-full-reduced.jsonl.

## Paired reduced-context check

Added separate NPTEL grade and limit retrieval, verified semester sums, and kept approval and attendance thresholds together. Live drafts and final offline replay (local `eval/reports/student30-pair.md`) show a 120B advantage on raw omissions. Model-independent corrections narrowed the gap. The focused suite passed 62 tests with one skip.

## Evidence selection before generation

Separated local passage selection from model writing and checked references against the selected excerpts. Four verified probes (local `eval/reports/student30-scoped.md`) used 4,703 tokens versus 11,113 previously. Only the dated transcript response met all criteria. The result supports improving completeness checks and investigating the missing NPTEL FAQ page before pilot expansion.

## Grounded draft diagnostics

Added opt-in GroundedTrace for evaluation. Replay on identical chunks (local `eval/reports/student30-scoped.md`) isolated a false rejection of a curriculum year, a correct rejection of a student percentage used as policy, and a pre-generation guard. Three live calls, four offline checks. Focused suite passed 55 tests with one skip.

## 26 December 2026 · Scoped claims

Kept GPT-OSS 20B and existing retrieval. Added per-claim validation, source scope labels and explicit missing information. Four paraphrases (local `eval/reports/student30-scoped.md`) yielded three safe but incomplete replies and one incorrect grade claim. Added a regression for the NPTEL mix-up after scoring. The focused suite passed 53 tests with one skip.

## 26 December 2026 · Model and context comparison

The four-way experiment (local `eval/reports/student30-ablation.md`) compared ten development questions with 31 new generations and nine reused replies. The larger model recovered both Smart Manufacturing credit totals but extended one curriculum's remedy to another. Both models made attendance errors with selected passages. The grounded beta withheld six replies and still admitted two misleading ones. Keep 20B for the next scoped-answer experiment. Review fresh phrasings before pilot decisions.

## Student beta release plan

### R2 · First matched hosted replay · Gate still open

Side-by-side prompts, answers, source quotes and expected facts (local `eval/reports/student30-r2.html`). Rebuilt local API and web using Compose. Reused database and advanced retrieval. All 30 prompt strings matched the old grounded replay exactly. Served on localhost:8089. The API stayed fixed throughout the run. Rolled out the browser error copy separately afterwards. No change to index, evidence cutoffs, model or generation settings. Old and new response metadata match on snapshot and embedding configuration. All 22 new successful calls reported openai/gpt-oss-20b. HTTP failures lack returned-model metadata. No claim that an HTTP 200 proves correctness.

| Outcome | Previous | R2 |
|---|---:|---:|
| Answer | 1 | 3 |
| Insufficient evidence | 17 | 19 |
| Citation ID mismatch | 7 | 1 |
| Quote mismatch | 2 | 2 |
| Unsupported number | 1 | 1 |
| Unsupported course code | 0 | 1 |
| Invalid generation | 0 | 1 |
| Provider rejected | 2 | 2 |
| All errors | 12 | 8 |

The errors remained on Q01, Q03, Q04, Q08, Q10, Q11, Q12 and Q22. Five prior errors became two abstentions (Q16/17) and three answers (Q02/15/20). Q11 regressed to a citation mismatch from a flawed answer. First attempts only in the scoring table. The API may retry transient faults under its own bounded rules. No second hosted benchmark or forced replacement of rejected drafts. Groq free-tier confirmation active, sequential requests at 122 reported tokens/sec with an eight-second minimum and a 53-second delay on missing usage after errors. No HTTP 429 observed. Reported tokens across successful responses only: 55,609 before vs 69,442 now. Failed-call token costs and organization-wide remaining balance unknown. No claim of total billable usage from successful responses.

**Evidence check.** The narrower citation failure count did not establish accuracy. Q02 handles the student number but never settles rounding and omits the newer exception. Q15 incorrectly assigns a payment role from a leave form. Q20 names clubs without documenting recruitment. Ten of eleven unsupported turns withheld, while nine of nineteen with useful evidence also withheld. No complete, fully supported positive answer observed in this run. Keep provider errors separate from failures to verify a quote and from genuine gaps. For the next controlled check, first inspect finish reason and safe error codes, and test evidence-to-claim mapping without changing retrieval or the frozen labels.

**Local checks.** Grounded tests passed 23/23 including grouped tags. Browser tests passed 51/51. Both containers healthy after deployment. The earlier historical digest failures below are separate. No public pilot or deployment.


**Earlier offline R2 verification.** Grounded tests: 22 passed offline. Full API suite: 353 passed, 13 skipped, 25 failures and 24 setup errors in pinned evaluation and historical provider-replay checks. Loading the unmodified grounded module from Git HEAD in memory reproduced the same failure and setup-error counts on those three test files. Neither the frozen manifests nor stored provider receipts were regenerated. Investigate the legacy digest differences separately. The gated 30-question hosted replay has not run.

### R1 reconciliation and R2 first changes

The submitted blind worksheet suggested 3 answer, 16 clarify, 10 partial and 21 abstain actions. The second model matched the draft on 35 of 50 actions. We adopted nine changes and retained six draft choices. Reasons by part (local `eval/datasets/student30/reconciliation.md`) and scoring guide (local `eval/datasets/student30/README.md`) supersede the earlier counts. The supplied form identifies the reviewer as a model. It is not student feedback. Recheck the conflicting scholarship language, grade scales, load, attendance, degree eligibility and deadlines with a qualified human before R5.

Development freeze: cases SHA-256 7aedd75d91d2653ae9a7ec83e4d51710e62587a2064833c6e1fb54c544d9cb45. The submitted workbook stayed in Downloads. Its SHA-256, previous case hash and source receipts are in sources.json (local `eval/datasets/student30/sources.json`). The original blind packet remains local. The draft observations below are preserved for traceability.

**R2 local change.** [Grounded validation](../apps/api/app/answering/grounded.py) now separates a narrowly formatted student percentage from a policy statement and emits one source tag when only one quote-verified source was supplied without markup. Check all policy numbers independently. Keep unknown sources, unmatched quotes, mismatched IDs and ambiguous multi-source replies fail-closed. No extra generation attempts. [Regression tests](../apps/api/tests/test_grounded_answer.py) use stubs. The original failed drafts were not saved, so a reduction in errors cannot be inferred. No new hosted call, container replacement or deployment. The R2 exit gate is open.

### Historical R1 · Source check and draft labels · 2026-12-25

**Follow-up evidence check.** Q03 now distinguishes R18.3's historical sitting window from filing deadlines. Q04 ties the 2025 FAQ's F to supplementary registration and distinguishes historical U. Q12 separates R25.1 grade-card fields, exchange transcripts and attendance-related W from an unknown late-drop notation. Q13 explicitly separates transcript notation from CGPA. No action labels changed. The SHA-256 of cases.jsonl changed from `8547f93fbb4d04f8573147f8a29cf99ff723c509915eee16afff89500c485bba` to `75c3144e1e5b5dda8d0c1f9dcef8db11ec0f9fe4b8b29151b78988d975c09cc3`. The prompt and baseline hashes stayed fixed.

Verified the 30 query and baseline IDs, 50 worksheet parts, 104 page links, 24 source hashes and rendered answer consistency. Prepared a local blind packet (`data/processed/Student30-blind-review.zip`) containing only START.md, review.tsv and the original 24 PDFs. A self-check cannot supply the required second opinion. The worksheet was unsigned at this earlier checkpoint. No provider calls.

The roadmap was entered first. Student30 (local `eval/datasets/student30/README.md`) now covers 30 original student prompts and 50 separately assessed tasks. All 24 PDF hashes matched the page records. Of 581 pages, 492 were marked ready. Search covered extracted text and available OCR, with selected visual checks of calendars, regulations, tables and handbook graphics. The inventory (local `eval/datasets/student30/inventory.md`) records coverage and search notes (local `eval/datasets/student30/search.md`) document missing evidence and false matches. The local question PDF and originals stay outside version control.

**Draft finding.** One direct core response, eight requiring clarification, five partial and sixteen requiring a specific abstention. Among the fourteen with useful evidence, the saved grounded run delivered eight errors, five insufficient-evidence replies and one answer citing the wrong FAQ question. Calendar page hits missed the actual event row. PPO and Gymnasium also appear in software syllabi. These labels describe corpus coverage. The retrieved lists came from a separate replay. No model or runtime change, fresh provider request, additional token spend or public operation in R1.

**Next review.** Read the query-only file and applicable pages independently, then compare with the draft answers (local `eval/datasets/student30/answers.md`). Check regulation applicability, the two medical clocks, grade scales, degree direction, transcript consequences, the exact scope of the NPTEL answer and the calendar year. Record page-backed corrections in the review form (local `eval/datasets/student30/review.tsv`). All 50 part decisions await independent signoff. Keep this set separate from any future pilot or holdout.

**2026-12-25 · Local beta → limited public release.** Follow the [six release steps and acceptance criteria](PROJECT_STATE.md#current-handoff--student-beta-roadmap--2026-12-25) in order. Current work is R1, the student-question benchmark. Preserve historical phase numbering and keep the 30 PDF prompts separate from the sealed holdout.

The grounded replay produced ten application validation failures, two provider rejections, seventeen abstentions and one fluent response that misapplied an FAQ. Q1 treated a student input as a policy value. Q11 used a design-elective answer for cross-department eligibility. These are distinct failure mechanisms. Establish page-level labels first, then repair the response contract before measuring indexing changes. Compare models with the same verified sources to isolate reasoning errors from retrieval misses.

For each R1–R6 handoff record the configuration, evidence, counts, regressions, cost, timing, decision and next unresolved action. R1 requires a second reviewer. R2 targets usable responses. R3 tests evidence coverage and multi-part completeness. R4 selects the model. R5 tests frozen behaviour with students. R6 verifies public operations and rollback. Keep prior approvals scoped to their original checkpoints.

This guide supports personal ownership of an AI-assisted implementation. Use it to trace code, explain trade-offs, reproduce checks, and practise debugging before explaining the design in your own words. The mentor and developer approved the Phase 7 offline engineering checkpoint for a local commit. They approved the verified Phase 8.1–8.3 checkpoint for continued development and authorized its 25-file local commit. Earlier phase sections preserve historical handoffs, including the Phase 5 and Phase 6 instructions. The approved Phase 3 production baseline is `0978ede8c814a9617dd76eb209b0d7016bdc1c30`, built on the Phase 2 checkpoint `d6a4efcac2c3b2d561aa7f2d8c0df4db496be074`. The historical Phase 1 freeze remains `7ec56ee` with limited-development approval. [Current project state](PROJECT_STATE.md)

**Evidence labels.** *Verified code* means the behaviour is visible in the checkout. *Reported* means a test or run was recorded. *Theoretical alternative* means the repository contains no comparison experiment. Decision origins identify documented confirmations or implementation discoveries. Where the chooser is unknown, the origin is marked unresolved. Git authorship alone cannot establish who designed a feature.

**Personal mastery · partially demonstrated.** Record attempts, review corrections and verified completion separately. Exercise checkboxes require evidence of successful completion.

## Phase 0A · Environment and Git

### A–C. Objective, build and flow

Create a reproducible local starting point. Git preserves source and configuration templates. The README describes project-local Python on Windows and installs pinned dependencies using the environment's interpreter. Git ignore rules separate local credentials, downloaded files, generated artifacts and caches from the repository. The checkpoint includes these foundations alongside Phase 0B and 0C. No separate Phase 0A execution report or commit is available. [Setup](../README.md) · [Build log](build-log.md)

### D. Important components

| Component | Inputs, outputs and failure cases |
|---|---|
| [README · Windows setup](local-development.md#first-setup-on-windows) | System Python and the requirements file produce a local environment. Calling the environment interpreter explicitly keeps Python and pip aligned. Missing tools or installing into the system interpreter can make the documented commands fail. |
| [Git ignore rules](../.gitignore) and [environment template](../.env.example) | The template exposes configuration keys and placeholder values. Real settings live in an ignored local file. Ignore rules govern untracked files. A secret already in Git's index or history requires separate handling. |

### E. Decisions and alternatives

| Decision | Problem, trade-off and evidence | Origin |
|---|---|---|
| Project-local virtual environment and exact dependency pins | Helps reproduce the Windows setup and avoid system-package collisions. It creates a local recreation step. A lockfile or development container is a theoretical alternative. The pinned environment passed `pip check`, but cross-platform reproducibility was not measured. | Unresolved. The setup is recorded and the original comparison rationale is absent. |
| Track templates and source. Ignore machine-local data. | Reduces accidental disclosure and keeps large artifacts out of history. A fresh checkout needs local inputs and credentials. A private artifact store is a theoretical alternative. The freeze index was checked for excluded paths. | Developer-confirmed repository constraint. |

### F–G. Debugging and concepts

Phase 0A has no standalone recorded incident. A later setup regression demonstrates the boundary. Windows Git line-ending conversion could change SHA-256 for byte-pinned inputs. The freeze added path-specific attributes and verified the tracked bytes. Use `git status` for the worktree and staging state, `git ls-files` for tracked paths, and `git check-ignore` for the rule behind an exclusion. [Freeze log](build-log.md#2026-12-13--phase-1-limited-development-freeze) · [Git attributes](../.gitattributes)

### H. Interview questions

1. **Why use `.venv\Scripts\python.exe -m pip`?** It installs into the interpreter that runs the project's tests and commands.
2. **Why keep exact direct pins?** They make the verified dependency set easier to reproduce. The project still depends on platform and transitive dependency resolution.
3. **What does Git ignore protect?** Untracked paths matching the rules. It does not retroactively remove tracked content.
4. **Why can a Git checkout change a digest?** Line-ending conversion can change bytes without changing the displayed text.
5. **What did Phase 0A itself verify?** The available evidence is shared setup documentation and the first checkpoint. No standalone test run is recorded.

### I–K. Personal ownership

- [ ] **Exercise.** Identify the interpreter path and package location in a fresh shell. Predict whether activation changes the explicit interpreter command, then check.
- [ ] **Exercise.** Compare `git check-ignore` and `git ls-files` for the environment template, a dummy ignored filename, and an existing placeholder. Use only fabricated paths or values.
- [ ] **Teach-back.** Explain the purpose, trace setup, compare an alternative, explain the files, describe the line-ending failure, and diagnose an interpreter mismatch independently.

**My reflections.** I understand ___ · I found ___ difficult · I would change ___ · I still need to learn ___.

## Phase 0B · API and data service

### A–C. Objective, build and flow

Provide a local API and prove the vector-capable database is reachable. Compose initializes PostgreSQL with the `vector` extension and checks service readiness. Uvicorn serves FastAPI. `/health` checks process liveness. `/ready` uses a database dependency to connect and query the extension catalog. Reported verification covered five automated tests, two live 200 responses, an isolated 503, and a vector distance of 5. The database is infrastructure for later retrieval. [Build log](build-log.md#2026-12-11--phase-0b)

### D. Important code

| Component | Input → output, logic and failure cases |
|---|---|
| [`Settings`](../apps/api/app/core/config.py), line 10 | Root `.env` and environment values → typed settings. Resolves the root from the module path and masks the database URL in representations and validation errors. Missing config fails validation. |
| [`database_ready`](../apps/api/app/db/readiness.py), line 7 | Settings → boolean. Connects with a three-second timeout, sets a three-second statement timeout and checks `pg_extension`. The context manager closes the connection. Missing vector, invalid settings or psycopg errors return false. |
| [`ready`](../apps/api/app/main.py), line 20 | Dependency result → HTTP 200 `ready` or 503 `not_ready`. The API response withholds raw connection errors. `health` is independent. |
| [Compose and extension init](../docker-compose.yml) | Environment and image → loopback database, named volume and health check. The init script enables `vector` when a new data directory is initialized. Existing volumes require a separate check if initialization was incomplete. |

### E. Decisions and alternatives

| Decision | Problem, trade-off and evidence | Origin |
|---|---|---|
| Split liveness and readiness, with bounded database work | Readers can tell if the API runs while the database is unavailable. The additional probe needs monitoring. A combined endpoint or a cached DB check is theoretical. The independent health and 503 paths were tested. | Unresolved original chooser. Probe semantics and timeout settings are implemented. |
| Use Compose, a loopback bind and a named volume | Reproducible local DB and persistent data with limited network exposure. Docker must be running. Native PostgreSQL or a managed database are theoretical. A live smoke check verified the setup. | Unresolved original chooser. The documented scope is local development. |
| Mock the database in HTTP tests and run a separate SQL smoke test | Mocks make connection errors and missing extensions repeatable. A live check covers actual service wiring. Full integration-only testing is theoretical. Both layers passed recorded verification. | Implementation discovery. The build log records moving off the deprecated test client path. |

### F–G. Debugging and concepts

- **Connection refused during setup.** Docker Desktop was stopped, and sandbox access also prevented some host checks. Starting Desktop and using host access allowed the live probes and SQL smoke test to run. The smoke result validates the extension and a sample operator. It supplies no evidence about semantic retrieval quality.
- **Test client warning.** The initial client path produced an HTTPX-related deprecation warning. In-process API tests now use HTTPX ASGI transport. The separate upstream OpenTelemetry warning remains. [Build log](build-log.md#2026-12-11--phase-0b)

A connection timeout bounds connection establishment. A statement timeout bounds DB execution after connecting. An extension catalog check establishes installation in the selected database. A volume persists DB files across container recreation. [Architecture](architecture.md)

### H. Interview questions

1. **What happens if PostgreSQL stops?** The API can still return health 200. Readiness returns 503.
2. **Why query `pg_extension`?** A working SQL connection alone cannot establish that the required extension is installed.
3. **Do the two timeouts provide a single three-second deadline?** They bound separate stages.
4. **Why generic readiness errors?** They prevent credentials and driver details from leaking through an endpoint.
5. **What does the vector result of 5 verify?** The extension can execute the sample Euclidean distance operator on literal vectors.
6. **Why keep an integration check if HTTP tests pass?** The HTTP tests replace the database connection. The smoke check exercises the real stack.

### I–K. Personal ownership

- [ ] **Exercise.** Sketch what happens when `psycopg.connect` or the extension query fails. Locate the tests for each case and explain how cleanup is asserted.
- [ ] **Exercise.** Work out the smoke-check distance by hand. Then explain what changes if a persistent volume already exists without `vector`.
- [ ] **Teach-back.** Explain the objective, trace both endpoints, compare a deployment alternative, explain `database_ready`, recount a failure and diagnose a probe error safely.

**My reflections.** I understand ___ · I found ___ difficult · I would change ___ · I still need to learn ___.

## Phase 0C · Corpus collection and audit

### A–C. Objective, build and flow

Build a reproducible official-source corpus and expose its quality gaps. Pydantic validates identities, metadata, filenames and official HTTPS URLs. The downloader validates redirects and candidate bytes before publication, records status and hashes, and keeps a prior version on a successful changed refresh. The separate audit records PDF and page diagnostics without OCR or exporting page text. Reported results include 24 distinct PDFs, 581 pages, 10 OCR candidates after review, two full skips of 24 existing PDFs and 41 passing tests. [Dataset audit](dataset-audit.md) · [Build log](build-log.md#2026-12-11--phase-0c)

### D. Important code

| Component | Input → output, logic and failure cases |
|---|---|
| [`Document` and `Manifest`](../scripts/documents.py), lines 36 and 68 | JSON → validated source records. Rejects invalid official URLs, unsafe filenames and duplicate IDs or filenames. Metadata may be explicitly unknown. Valid metadata shape still requires evidence for applicability. |
| [`fetch`](../scripts/download_documents.py), line 48 | Session and official URL → validated temporary PDF or error. Validates each redirect, requires HTTP 200, caps streamed size and checks PDF signature and readability. Invalid destinations, partial bodies and oversized files fail. |
| [`download`](../scripts/download_documents.py), line 84 | Document, destination and previous report row → status with provenance. Skips a valid local copy by default, retries selected transient failures and uses atomic replacement. Failed refreshes keep the prior valid file. |
| [`audit_document` and `inspect_page`](../scripts/audit_documents.py), lines 41 and 27 | PDF plus limits and visual notes → document summary and one-based page rows. Uses extracted length and image coverage as heuristics, preserves page errors, and rejects stale hash-bound notes. A photo can resemble a scan. |

### E. Decisions and alternatives

| Decision | Problem, trade-off and evidence | Origin |
|---|---|---|
| Curated HTTPS manifest and per-hop host validation | Keeps source selection auditable and prevents accidental source drift. Public material outside the allowlist needs an explicit scope decision. A crawler is theoretical. Redirect tests validate the boundary. | Developer-confirmed official-source scope. URL rules were implemented within that scope. |
| Sequential bounded fetches, hash deduplication and local version archive | Protects existing copies and records byte changes. Exact hashes do not detect semantically equivalent rewrites. Parallel fetches and conditional HTTP requests are theoretical. Skips and preservation were verified. | Unresolved original chooser. Exact timeout, retry and size thresholds have no recorded comparative study. |
| Audit first, with hash-bound visual exceptions | Makes extraction risks visible without OCRing every page. Visual exceptions take human effort and become stale with changed bytes. Full-page OCR is a theoretical alternative to this audit stage. | Implementation discovery, motivated by actual calendar, curriculum and photo findings. |

### F–G. Debugging and concepts

- **A calendar URL returned 404.** The official listing supplied a different path. The corrected HTTPS URL returned 200, the heading matched the intended term, and the download history retained both outcomes. Public links can change again.
- **Photo flagged as a scan.** Handbook p. 20 had a large image and little text. Rendered inspection showed a photo. A hash-bound note excludes it from OCR candidates. The generic heuristic can still misclassify other layouts.
- **Dates and reading order disagreed.** Two calendar names and printed terms differed, and flat calendar text lost grid relationships. Metadata retained the printed term with the conflict recorded. The layout issue became Phase 1 work. [Audit caveats](dataset-audit.md#visual-findings-and-metadata-caveats)

**Revision terms.** A hash identifies exact bytes. A source URL points to a location that may change. An atomic file replacement limits exposure to partial writes. A scan flag indicates a candidate rather than confirming whether OCR will be useful.

### H. Interview questions

1. **Why validate redirects after validating the manifest?** A trusted initial URL can redirect elsewhere.
2. **What makes a downloaded file publishable?** An allowed destination, successful status and size checks, a PDF signature, and successful opening.
3. **What does a matching hash establish?** Byte identity, without proving completeness, relevance or official applicability.
4. **When can refresh replace a local PDF?** After the new content passes validation and a prior good version is preserved.
5. **Why can low text count be misleading?** Photos, sparse layout, damaged fonts and image-based text can all yield few characters.
6. **Why retain unknown policy fields?** A curriculum year, filename or issue date cannot establish the scope of an academic rule.

### I–K. Personal ownership

- [ ] **Exercise.** Pick `calendar-jan-may-2026` and trace its manifest identity, historical HTTP failure, replacement URL and final digest using existing reports.
- [ ] **Exercise.** Predict the audit result for a synthetic page with 30 characters and 70% image coverage. Explain how a reviewed photo exception would change its OCR candidacy.
- [ ] **Teach-back.** Explain the objective, trace a source through download and audit, compare a crawler, explain one core function, recount a real failure and design a safe mock to reproduce it.

**My reflections.** I understand ___ · I found ___ difficult · I would change ___ · I still need to learn ___.

## Phase 1 · Preprocessing, corrections and freeze

### A–C. Objective, build and flow

Turn audited PDFs into reproducible, citation-ready evidence units. The CLI checks source hashes and expected page counts. It extracts native blocks and tables, applies targeted OCR and scoped visual corrections, normalizes layout, and emits fixed and structured JSONL chunks. It records warnings, page and span references, and exact token counts. Both strategies apply the readiness gates. The frozen run reported 492 usable pages, 905 fixed chunks, 1,417 structured chunks and matching output hashes across two runs. Limited development was approved at 14/15 criteria. [Frozen baseline](../data/preprocessing_baseline.json) · [Detailed report](preprocessing-report.md)

### D. Important code

| Component | Input → output, logic and failure cases |
|---|---|
| [`run`](../scripts/preprocess_documents.py), line 56 | Manifest, PDFs, audits, review data and settings → extracted pages, cleaned pages, chunks and summary. Validates input hashes and page counts and stages outputs in temp files. Missing source, a hash mismatch or missing prerequisites can block the run. Page extraction failures are recorded. |
| [`extract_page`](../scripts/preprocessing/native.py), line 33 | A PDF page plus audit and review metadata → page segments, readiness and OCR evidence. Chooses native tables, OCR or reviewed regions. Source and OCR hashes guard the relevant corrections. Unknown reading order, stale approvals or unresolved script issues can hold the content. |
| [`fixed_chunks`](../scripts/preprocessing/chunking.py), line 95 | Ready cleaned segments → offset-based overlapping chunks. Maps tokenizer offsets back to original character slices, accounts for special tokens and retests the final text against the configured budget. Held segments break windows. |
| [`structured_chunks`](../scripts/preprocessing/chunking.py), line 160 | The same eligible segments → units keyed to headings, clauses and rows. Repeats context and splits long syllabus cells only where their labels can be recovered. Both strategies use `reviewed_chunks` to require every page for an atomic reviewed unit. Over-budget units and certain rows are held or logged. |

Supporting code worth tracing next includes [`make_chunk` and `reviewed_chunks`](../scripts/preprocessing/chunking.py), [`calendar_rows`](../scripts/preprocessing/tables.py), and the [tokenizer loader](../scripts/preprocessing/tokenization.py).

### E. Decisions and alternatives

| Decision | Problem, trade-off and evidence | Origin |
|---|---|---|
| Prefer native extraction, add targeted OCR and require reviewed evidence for release | Preserves available structure and manages OCR cost. Scanned and fragment-heavy pages still need review. OCR everywhere is theoretical. The pipeline was verified on the corpus. A formal OCR accuracy benchmark is absent. | Implementation discovery from audit and pilot defects. |
| Reconstruct calendar grids and bind corrective rows to source hashes | Flattening can move dates, cells and conditions out of context. Visual corrections require maintenance as documents change. A learned layout parser is theoretical. Calendar, table and cross-page regression tests cover the implemented rules. | Implementation discovery from overprinted calendar labels and interleaved policy columns. |
| Preserve physical-page provenance and atomic reviewed units | Avoids separating a rule from a required continuation. Complete units can exceed a small budget and be held. Unrestricted splitting is theoretical. Source-span and continuation checks passed. | Implementation discovery from Phase 1.1 and 1.2. |
| Keep both chunking strategies and a pinned tokenizer | Enables deterministic repeat runs and a future comparison. The fixed strategy overlaps windows, while structured chunks spend tokens on semantic and table context. Settings were validated for shape, bounds and reproducibility. Their retrieval quality and the choice of a primary strategy are unmeasured. | Unresolved original chooser. The recorded configuration is not a model or retrieval benchmark. |
| Freeze with known limitations and byte-pinned artifacts | Gives development a stable corpus and explicit boundary for unsupported questions. Some academic rules still lack complete evidence. Continuing the broad review or releasing all readable text are theoretical alternatives. The artifact hashes matched on repeat. | Developer-confirmed freeze. |

### F. Real debugging stories

| Symptom | Diagnosis, fix and verification | Remaining risk |
|---|---|---|
| Misconduct OCR merged remarks, sanctions and adjacent columns | Re-rendered the four physical pages, verified cells, and stored hash-bound rows. Row 5 spans pp. 3–4 and keeps its continuation and governing p. 4 discretion clause. Tests require both pages. | A changed source requires new verification. |
| Native ordinance text lost formulas or detached conditions | Compared formula crops and adjoining pages. Restored programme-specific wording and assembled the registration and attendance continuations. Tests check the GPA operators, U/W treatment and page lists. | The branch-transfer cross-reference and timing remain held. B.Tech NSS wording contains two conflicting statements. |
| Structured output contained 191 sub-20-token chunks and withheld five long rows | Traced many short chunks to branding or detached headings. Attached useful headings, filtered recurring branding, and split the five syllabus rows with context and verified source coverage. Phase 1.1 reported 17 short structured chunks and ten chunks from the five rows. | Some short layout fragments remain. A token bound does not guarantee useful content. |
| Windows OCR setup failed | The machine installer was canceled and WinGet offered no user-scope installer. Project-local conda-forge Tesseract 5.5.5 provided English and Hindi data. The offline run yielded text on all 89 attempted pages. | OCR text alone does not establish correctness. Hindi equivalence remains unverified. |

[Phase 1 build history](build-log.md#phase-1--document-preprocessing-and-chunking) · [Coverage limits](../data/coverage_limitations.json)

### G. Important concepts

- **Physical pages and offsets.** A span such as page 21, segment 0, `[0, 10)` refers to the first ten characters of a cleaned segment. The physical PDF page can differ from the printed page label.
- **Quality gates and provenance.** A readable page can contain a held region. A verified annotation tied to old bytes cannot safely apply to a newer file. A cross-page clause also needs all its source pages.
- **Token budgeting.** Special tokens and repeated context consume budget. Compare the final token count to the model limit after adding headings and table labels.
- **Reproducibility versus validity.** Matching hashes show that reruns produced the same outputs. They do not establish extraction accuracy, retrieval quality or current policy applicability.

### H. Interview questions

1. **Why check source hashes before preprocessing?** Audits and reviewed corrections describe particular PDF bytes.
2. **When does an OCR result become eligible for chunks?** The text must meet the page and segment gates. Inline OCR corrections require a matching source and OCR transcript; reviewed regions require matching source bytes.
3. **Why can a usable page still contain withheld material?** Page readiness and segment readiness are separate. B.Tech p. 21 is an example.
4. **How do you cite a rule split across pages?** Preserve every contributing page and span. Hold an atomic reviewed unit if a required page is missing or held.
5. **Why count the final prefixed text?** Adding section or table context changes the token count.
6. **Why keep a fixed baseline after adding structured chunks?** It gives a repeatable comparison. Either strategy's retrieval performance still needs measurement.
7. **What makes a chunk ID stable?** It hashes document identity and bytes, strategy, tokenizer revision, config, source spans and emitted text.
8. **How would you handle an ambiguous eligibility rule?** Preserve evidence and scope, withhold or qualify unsupported claims, and record the clarification required.
9. **What did the determinism check prove?** Matching outputs under unchanged recorded conditions. It is not an evaluation of the future assistant.

### I–K. Personal ownership

- [ ] **Exercise.** Trace the reviewed misconduct row 5 from the review registry to the local chunk's physical page references. Remove one required page only in a synthetic example. Predict which gate would hold it.
- [ ] **Exercise.** With a short made-up sentence, trace a single fixed window by hand using tokenizer offsets. Then compare the result if you increase overlap without changing the target.
- [ ] **Exercise.** Explain the retained B.Tech branch and NSS gaps aloud. Identify what claims the future assistant may safely make and what evidence would change your answer.
- [ ] **Teach-back.** Explain the phase, trace a PDF to a chunk, compare chunking choices, explain the core functions, recount one extraction failure, and diagnose a small synthetic case without assistance.

**My reflections.** I understand ___ · I found ___ difficult · I would change ___ · I still need to learn ___.

## Phase 2 · Embeddings and exact retrieval

The reviewed implementation indexes the frozen corpus and returns evidence, scope and limitations through one Python service shared by the CLI and API. Final verification on 2026-12-14 passed all 112 tests with the cached model and live database enabled. Re-ingestion reused 2,322 vectors in 42.51 seconds, keeping the active snapshot and counts stable. The mentor recommended continued development, and the developer approved the Phase 2 checkpoint for that scope. [Execution report](phase2-retrieval.md)

Phase 1 retains its limited-development status and its coverage limitations, including quarantined content, unresolved branch-transfer eligibility, conflicting NSS rules and uncertain historical applicability. The Phase 2 diagnostic labels remain provisional. Fixed led this run at Hit@10, and both strategies missed the Compiler Design row in the top ten. [Coverage registry](../data/coverage_limitations.json) · [Diagnostic results](../eval/reports/phase2-baseline.md)

| Decision | Rationale and trade-off | Origin |
| --- | --- | --- |
| BGE-small bi-encoder with local CPU inference, CLS pooling and L2-normalized float32 vectors | Fits the local setup and reuses the frozen tokenizer revision. A larger encoder would require another semantic configuration and might require different vector storage. No other encoder was measured. | Developer-approved baseline |
| Exact cosine search and explicit strategy selection | The small corpus permits a complete search within the requested strategy and scope. Approximate indexes add tuning and recall considerations. Mixed-strategy ranking and HNSW remain possible experiments. | Developer-approved baseline |
| Separate snapshot membership and configuration-specific active pointers | Embeddings can be reused across corpus versions while removed evidence stays out of active results. A single mutable chunk table would need an additional mechanism for atomic activation and historical evidence. | Developer-approved snapshot-aware ingestion, implemented with an advisory lock and a single publication transaction |
| Exact manifest labels for filters | Scope stays inspectable and unknown metadata remains unknown. Programme taxonomies and cohort expansion would require reviewed applicability rules. | Reviewed implementation choice |
| Evidence spans as benchmark labels | Both strategies can be tested against the same source. Label creation takes manual source review and may miss alternative supporting excerpts. | Developer-approved diagnostic comparison |

### Personal ownership and revision notes

The developer attempted the personal coding exercises. The retrieval exercises encountered a database connection problem, and successful exercise completion remains unverified. The teach-back was attempted and reviewed. Corrections were provided on the four topics below. Personal mastery remains partially demonstrated. The later engineering smoke tests establish local service behaviour during final verification.

| Reviewed topic | Correction and source to revisit |
| --- | --- |
| Tokenizer validation | Validate the actual unpadded token IDs sent into the model against the vendored tokenizer with special tokens included. Check the recorded document count and reject inputs beyond the window before inference. [`EmbeddingService._prepare` and `validate_tokens`](../apps/api/app/retrieval/embeddings.py) |
| Embedding configuration identity | Hash the semantic configuration, including artifact identity, pooling, normalization and input formatting. Batch size and thread count are runtime metadata. [`EmbeddingService.configuration_id` and `runtime`](../apps/api/app/retrieval/embeddings.py) |
| Snapshot publication | Inference runs outside the publication transaction. `publish_snapshot` validates membership and provenance, then commits the active pointer for that configuration in the same transaction. Failure preserves the previously active snapshot. [`reusable_embeddings` and `publish_snapshot`](../apps/api/app/retrieval/ingestion.py) |
| Hit@K and Recall@K | Hit@K is binary per question once at least one expected evidence unit is recovered. Recall@K is the fraction of that question's expected units recovered as a deduplicated union. Each measure is averaged over answerable questions. [`match_units` and `score_evidence`](../scripts/retrieval_diagnostics.py) |

- [ ] Independently complete and verify the retrieval exercises after restoring the exercise environment's database connection.
- [ ] Demonstrate the corrected explanations independently. See the [review handoff](phase2-retrieval.md#review-handoff).

## Phase 3 · Baseline end-to-end answering

Phase 3 connects the approved Phase 2 retriever to an answer service shared by Python, the CLI and FastAPI. After final repository verification, the developer approved checkpoint `0978ede8c814a9617dd76eb209b0d7016bdc1c30` for continued development on 2026-12-16. [Phase 3 execution report](phase3-answering.md)

The original local-integration run passed 164 tests, and a separate opt-in Groq test passed. The hosted diagnostic completed 20 regular and two oracle cases. Compiler Design abstained after ordinary retrieval missed the row and answered after the checked source chunk was supplied. D01 answered from the same registration statement with and without oracle context. Four answerable cases lost expected evidence at context admission. Final verification after the scope correction passed 166 isolated tests and 169 with live local PostgreSQL, pgvector and cached BGE. [Original diagnostic](../eval/reports/phase3-baseline.md) · [Final verification](phase3-answering.md#final-checkpoint-verification--2026-12-15)

| Decision | Rationale and trade-off | Origin |
| --- | --- | --- |
| Groq GPT-OSS 20B with strict schema, low reasoning and requested temperature zero | One hosted integration stays inspectable. Hosted execution can vary across calls and provider rollouts. Other providers and generation controls remain comparison candidates. | Developer-approved baseline |
| Fixed retrieval by default and top-k of five | Fixed led the small Phase 2 diagnostic at Hit@10. Structured remains selectable, and changing the default is an experiment. | Developer-approved baseline |
| Admit whole chunks under a request budget | Keeps table rows and rules intact. Whole-chunk exclusions can remove expected evidence even when the exact retriever found it. An inexpensive UTF-8 estimate and framing reserve allow offline unit testing. | Developer-approved whole-evidence policy, estimator chosen in implementation |
| Separate structured validity from source grounding | The model chooses request-local IDs. The backend checks those IDs and resolves original metadata. A valid reference alone leaves claim-level review necessary. | Developer-approved contract |
| Apply narrow coverage guards before the model | Withheld branch transfer, historical NSS conflict and certain other gaps need conservative handling. Phrase coverage is limited. More general answerability classification remains later work. | Developer-approved baseline safety |

### Targeted review · 2026-12-15

- The original heuristic excluded expected evidence at ranks 5, 4, 4 and 3 on S04, E03, P01 and P03. An offline GPT-OSS tokenizer replay held the 6,500 cap and reserves fixed and admitted all four units. Answerable-case admissions rose from 14 to 18 out of 20 labeled units. The original estimator and diagnostic are preserved pending broader calibration. [Budget replay and cost breakdown](phase3-answering.md#targeted-review--2026-12-15)
- A single Dual Degree mention previously suppressed both B.Tech safeguards. Four mixed-scope regression cases reproduced the bypass. Local decisions now preserve withheld branch transfer and the historical NSS conflict when both programmes are recognized. Dual Degree-only controls still pass. [Guard and tests](../apps/api/app/answering/coverage.py)
- S01 is a future prompt and evaluation regression for multipart completeness. The valid NPTEL reference coexisted with an omitted partner-institution subquestion. The validator checks citation agreement across the entire answer. Stronger claim-level validation remains Phase 7 work. [Diagnostic and validator](phase3-answering.md#targeted-review--2026-12-15)

### Source walkthrough and debugging

- Trace `AnswerService.answer` from the Phase 2 `RetrievalRequest` through `build_context`, `assess_coverage`, generation and citation assembly. [Answer service](../apps/api/app/answering/service.py)
- Trace `build_messages` and `estimate_input` to see the complete registry, stable evidence IDs, whole-chunk budgeting and the completion reserve. [Context builder](../apps/api/app/answering/context.py)
- Trace `GroqGenerator.generate` to see how the SDK timeout and single retry loop handle a short versus a long `Retry-After`. [Provider](../apps/api/app/answering/generation.py)
- Trace `validate_completion` and `resolve_citations`. The first live CLI smoke returned strict-schema JSON with a structured citation ID missing from the inline answer. The validator rejected it. The prompt and schema descriptions were clarified before the recorded generation diagnostic. [Validator](../apps/api/app/answering/validation.py)
- Trace `run_case` and `OracleRetriever`. The evaluator records retrieval misses and admission losses separately, and the oracle uses original frozen evidence selected from verified spans. [Diagnostic runner](../scripts/answer_diagnostics.py)

### Revision notes and interview questions

| Question | What to explain from this implementation |
| --- | --- |
| How does dependency injection help here? | `AnswerService` receives a retriever and a generator. `answer_service()` wires the production implementations, and FastAPI `Depends` supplies the service to the route. Tests pass deterministic doubles through the same constructor. |
| What does strict JSON establish? | The provider schema specifies required fields and their types. The backend still parses completion output, rejects invalid status-field combinations and checks the ordered inline IDs against admitted evidence. Truth, claim-level entailment and full question coverage require another review. |
| Why do some responses require no model? | `assess_coverage` can return a local `Decision` for empty context, withheld B.Tech branch transfer, historical NSS conflict or other explicit coverage cases. `AnswerService.answer` calls the generator only when that decision is absent. |
| What can the tokenizer replay establish? | It isolates one admission input while holding the ranking, whole chunks, cap and reserves fixed. It measures evidence units reaching the context. Hosted accounting and answer quality need their own experiments. |
| What can the Compiler Design oracle isolate? | Normal retrieval missed the pinned course row. Supplying the independently checked chunk let the same prompt and validator produce a cited answer. This comparison localizes the observed bottleneck for that question. |

Reproduce from the PowerShell repository root with Python 3.10.11, the pinned dependencies, the frozen artifacts, the cached BGE model and the existing PostgreSQL Compose volume. Run `python -m scripts.retrieval verify-corpus`, `python -m pytest -q` and `python -m pip check` using the project interpreter. Use the local integration flags recorded in the project state. Preserve earlier diagnostic outputs by assigning a fresh `--output` whenever running the diagnostic again. [Reproduction commands](PROJECT_STATE.md#5-current-technical-configuration) · [Hosted and local operation](local-development.md#run-phase-3-answering)

### Personal ownership

The developer attempted the Phase 3 coding exercises. Successful completion remains unverified, and the exercises stay open. Carry forward the Phase 2 status recorded above.

- [ ] Create a two-chunk context fixture and predict which chunks survive when the budget drops. Compare the retrieved count, admitted IDs and exclusion reason.
- [ ] Extend a fake completion test using an admitted citation and an invalid inline citation. Explain why checking only the citation list would miss the failure.
- [ ] Write a small script that prints the expected-unit counts for both Compiler Design records. Identify the first missing stage and verify the oracle citation against physical page 3 of the 2025 CSE curriculum.
The Phase 3 teach-back was attempted and reviewed. Corrections covered how constructor injection differs from FastAPI route wiring, how strict JSON shapes the response while application validation checks context-dependent rules, and how deterministic local decisions skip the hosted call. Personal mastery remains partially demonstrated.

### Next handoff

Phase 4 is Golden Dataset and RAG Evaluation. After separate authorization, agree on annotation, split and review rules and preserve both earlier diagnostics as comparison baselines. Keep S01, E01 and the four budget drops as named regressions. Planned controlled comparisons cover providers and models, prompts, chunking strategies, top-k, generation settings and calibrated token budgeting. Lexical, hybrid and reranked retrieval are later comparisons. [Project state and next action](PROJECT_STATE.md)

## Phase 4 · Golden Dataset and RAG Evaluation

The developer approved Phase 4 engineering for continued development. Phase 4 builds on verified Phase 3 checkpoint `0978ede8c814a9617dd76eb209b0d7016bdc1c30` and adds 50 source-anchored provisional cases, with 30 in development and 20 reserved for holdout. All 34 artifact hashes verify. Source transcriptions, official physical pages and the coverage registry determine the labels. Independent label and answer review remain pending, semantic quality is unscored, and the holdout remains unevaluated. [Phase 4 execution record](../eval/reports/phase4-baseline.md)

| Decision | What to explain in an interview |
| --- | --- |
| Reuse the production k=5 trace and check an expanded k=10 ranking separately | Retrieval metrics include more depths while context and hosted answering observe the original production inputs. A changed prefix is an evaluation failure. |
| Score evidence by physical offsets | Strict matching requires a complete unit in one chunk. Collective matching can stitch intervals across chunks. A shared page number does not imply supporting text. |
| Separate answer correctness, completeness and faithfulness | S01 can be faithful on the part it addresses and still be incomplete. Citation identity establishes which chunk was cited. Human claim-to-citation review checks support. |
| Keep error and abstention outcomes separate | Provider timeout and invalid model JSON are explicit failures. A local withheld-evidence answer can be an appropriate abstention when the reviewer agrees. |
| Isolate holdout and treat labels as provisional | Stable fact keys, overlapping spans and question similarity help detect leakage. Human reviewers still check semantic paraphrases, scope and label correctness before final execution. |

Follow `read_dataset`, `validate_sources` and `select_cases` for the input gates. Then trace `retrieve_rankings` and `run_case` through the production `AnswerTrace`, `score_case` and `review_case`. Use `oracle_retrieval` to see how source anchors bypass ordinary ranking for two diagnostics. `PacedGenerator` reserves each attempt before the SDK request and tracks actual token usage when returned. [Files and reproduction](../eval/reports/phase4-baseline.md#reproduce-and-review)

The development baseline hit expected evidence on 21/25 cases at k=5 and 22/25 at k=10. MRR@10 was 0.5963. Production retrieval recovered 26/30 units, and context admitted 17/30. S04, E03, P01 and P03 lost expected evidence at admission again. Strict and collective matched on the baseline. Synthetic tests demonstrate the distinction. Use `python -m scripts.evaluate validate` and then `python -m scripts.evaluate run --output data/processed/phase4-offline-rerun.json` in the project environment with local PostgreSQL and cached BGE. [Metrics and failure examples](../eval/reports/phase4-baseline.md#measured-development-retrieval-and-context)

The hosted run completed the 30 development and two oracle cases using 28 requests and 62,763 reported tokens. Four cases were decided locally. All 17 citation references resolved. S01 again omitted the partner-institution part. DN03 cited the wrong notice term, which is a separate citation-support problem. E01 answered only when its oracle supplied the course row. The original Phase 4 suites passed 179 isolated tests and 182 with local integrations. Semantic quality remains unscored pending independent review. [Hosted outcomes and review](../eval/reports/phase4-baseline.md#hosted-generation-and-independent-review)

### Final review corrections · 2026-12-17

The mentor accepted the architecture after independent synthetic checks of evidence matching and metrics. `verify_production_source` now checks working bytes against Git blobs from the configured commit. `load_config` reserves the baseline name for the approved configuration hash. `load_saved_run` checks dataset and configuration identities and checks the original trace receipt before exporting or scoring responses. The read-only hosted archive is local under ignored `data/processed/evaluation-archive/`. [Implementation and receipt](../eval/reports/phase4-baseline.md#final-review-corrections--2026-12-17)

`paired_evidence` holds the regular case cohort fixed, counts failures independently on each side and exposes cases excluded from joint measurement. The paired replay measured all 30 regular cases on both sides, with 25 positive-label pairs and zero Hit@5 delta. `review_case` separates submissions from partial and full assessment. Listed but unjudged claims and citation associations remain visible. Compare evaluation wall time, expanded retrieval and generation separately. A reconstructed production end-to-end estimate excludes the extra ranking probe and evaluator quota waits.

Final verification passed 189 isolated and 192 local integration tests. The 34 frozen hashes and `pip check` passed. The correction run used no new hosted calls. Independent label and answer review remain open. [Verification and reproduction](../eval/reports/phase4-baseline.md)

### Personal ownership

The developer attempted the Phase 4 conceptual exercises and teach-back, and both were reviewed. The review clarified four points.

- **Interval gaps.** Collective matching requires continuous coverage of each expected anchor's half-open interval in the same document, page and segment. Touching or overlapping source spans can cover an anchor together. A one-character gap inside the anchor leaves it uncovered, even when spans on either side are present.
- **Reciprocal rank.** Each eligible case contributes the inverse of its first rank with an evidence hit. A first hit at rank 4 contributes 0.25, and a measured case with no hit through rank 10 contributes zero to MRR@10. Retrieval failures and their denominators are reported separately.
- **Evidence-unit ground truth.** An expected unit consists of source-anchored evidence with one or more acceptable alternatives. Its anchors and scope come from the official sources and labels. The same unit can match different chunk IDs across strategies. The original labels remain provisional pending independent approval.
- **Evaluation and context construction.** Production context construction selects chunks and assigns evidence IDs within the token budget. The evaluator measures which labeled units reached retrieval and admission. Its oracle supplies selected source evidence for a separate diagnostic.

The separate programming exercises remain open. They use synthetic cases and can run without Docker or a hosted API.

- [ ] Extend the collective coverage test with two intervals that touch, then introduce a one-character gap and explain the result.
- [ ] Create a precision example with one relevant, one irrelevant and two unjudged results. Predict the precision and judged count before running the test.
- [ ] Add a two-fact answer fixture that addresses only one required fact. Explain how it can score full faithfulness and partial completeness.

The historical Phase 5 handoff called for dense, lexical and hybrid retrieval comparisons on the same pinned cases, with explicit candidate-pool sizes and final k. It preserved metadata filtering, the dense baseline, exact-term regressions and the holdout gate, and kept the prompt, context estimator and embedding settings fixed. Phase 5 recorded the resulting comparisons. Independent review of source labels and the original captured answers remains open. [Phase 5 prerequisites](PROJECT_STATE.md#phase-5-prerequisites--hybrid-retrieval-and-reciprocal-rank-fusion)

## Phase 5 · Hybrid retrieval and Reciprocal Rank Fusion

Implementation and offline development experiments were recorded on 2026-12-17 from the clean Phase 4 checkpoint `2a88410`. The unchanged checkout reproduced the Phase 4 baseline before changes. The primary comparison kept the 30 development labels, fixed strategy, snapshot, BGE model and production context budget pinned. Dense remains the default while lexical and hybrid are selectable. [Execution report and reproduction](../eval/reports/phase5-retrieval.md)

- Follow `RetrievalService.retrieve` from configuration-specific snapshot resolution through the common scope predicates and the two SQL statements. Lexical-only uses PostgreSQL's English parser without BGE inference. Snapshot membership keeps inactive and held evidence out of results. [Service](../apps/api/app/retrieval/service.py) · [Migration](../apps/api/app/db/migrations/002_lexical_retrieval.sql)
- Trace `unique_ranks` and `fuse` with one candidate found by both arms and one found by a single arm. Rank fusion rewards agreement and can push a high single-arm match out of the top five. DE02 and DM03 show this behavior on the provisional labels. [Fusion](../apps/api/app/retrieval/fusion.py) · [Paired analysis](../eval/reports/phase5-retrieval.md#paired-regressions)
- Hybrid moved S04 and E03 into context. DN02 reached the top five and was excluded by the context budget. The full development questions for E01 and DN04 still missed their pinned rows in the top five. S01 multipart completeness and DN03 term scope remain generation regressions for later evaluation. [Case analysis](../eval/reports/phase5-retrieval.md#named-cases)
- Test ranking depth, candidate depth and final context depth independently. The recorded runs compare k=5 and k=10 prefixes of the same retrieval call. Sensitivity runs change one RRF factor at a time. The preferred development setting remains an exploratory result. [Experiment runner](../scripts/evaluate_hybrid.py)

### Personal ownership and review

- [ ] Hand-compute an RRF tie and reproduce it with the isolated test fixture.
- [ ] Predict how the English parser handles the course-code, regulation and hyphenated examples, then compare with the saved `ts_debug` output.
- [ ] Explain how a generated search vector, a GIN index and active snapshot membership work together during publication.
- [ ] Verify independent exercise completion. The developer reported attempting the exercises, and teach-back was attempted and reviewed.

## Phase 5.1 · BM25 ranking experiment

On 2026-12-18, the development-only experiment reproduced the Phase 5 dense, lexical and hybrid control traces. The BM25 scorer reads the same PostgreSQL English lexemes, checks term occurrences against stored vector positions and uses complete fixed-strategy snapshot statistics. Dense + BM25 improved Hit@5 by two cases and context admission by four units over dense + `ts_rank`. Its fusion timing covers replay only. [Phase 5.1 execution report](../eval/reports/phase5.1-bm25.md)

Trace `SnapshotBM25.load`, `BM25Index.rank` and `candidate_coverage` to see where metadata scope, ranking and admission act. BM25 moved P4-DE01's Compiler Design row from lexical rank 99 to 18 and fusion placed it below the top ten. P4-DN04's Reinforcement Learning row improved from 360 to 58 and still missed the candidate pool. The archived Phase 5 aliases E02 and M03 correspond to P4-DE02 and P4-DM03. BM25 and exact-identifier augmentation remain offline experiments under the approved engineering checkpoint. [Candidate and identifier analysis](../eval/reports/phase5.1-bm25.md#identifier-diagnostics)

## Phase 5 checkpoint verification · 2026-12-18

The separate checkpoint runs reproduced the three Phase 5 modes, the Phase 5.1 comparison and the exact-identifier diagnostic. Start with `RetrievalService.retrieve` for snapshot scope and lexical SQL, then `fuse` for two-arm contributions. Follow `SnapshotBM25.load` and `BM25Index.rank` for the frozen term statistics, and `exact_matches`, `select_additions` and `compare_case` for the candidate-only experiment. [Verification results and reproduction](../eval/reports/phase5-checkpoint-verification.md)

BM25 followed `ts_rank` because code-only lookups proved the tokens were indexed while the original full questions ranked their expected rows poorly. Positive IDF improved their lexical ranks. Compiler Design entered BM25's candidate pool and finished at fused rank 29. Reinforcement Learning remained outside both pools, so the next diagnostic added scoped, exact-token matches capped at four additional unique candidates. The pinned Reinforcement Learning row was the only added chunk among 30 development cases, taking candidate coverage from 29/30 to 30/30. [BM25 analysis](../eval/reports/phase5.1-bm25.md#identifier-diagnostics) · [Exact-identifier diagnostic](../eval/reports/phase5-exact-identifiers.md)

The two hybrid comparisons illustrate three bottlenecks. `ts_rank` hybrid had two candidate misses, three units below rank 5 but in the top 10, and seven top-five units excluded during context admission. BM25 hybrid had one candidate miss, one fusion miss below rank 10, and six top-five units excluded during admission. It admitted 22/30 units versus 18/30 for `ts_rank` hybrid. The candidate-only diagnostic establishes a larger pool for future comparison. [Rank and context comparisons](../eval/reports/phase5-checkpoint-verification.md#rankings-and-evidence)

The developer's directions retain dense as the production default and keep BM25 and exact augmentation experimental. The developer reported attempting the exercises. Successful independent completion remains unverified. Teach-back was attempted and reviewed. The reported mentor review corrections are recorded below.

| Topic | Correction |
| --- | --- |
| BM25 | TF counts normalized lexeme occurrences in a chunk. DF counts eligible strategy chunks that contain the term across the snapshot. Document length and average length use normalized occurrences, and query scope limits eligibility after the global statistics are computed. |
| Missing RRF contributions | A missing arm contributes zero. Reciprocal ranks start at one for a candidate actually returned by that arm. |
| Evidence-unit denominators | The evaluation has 30 development cases, 25 cases with expected evidence and 30 expected units. Hit rates and macro scores use the 25 evidence-bearing cases. Pooled evidence counts use the 30 units. |
| Candidate coverage | Pool membership is measured before fusion, context admission and generation. Each downstream step has a separate outcome. |
| Production defaults | Omitting the mode selects dense. The lexical and hybrid modes are explicit options. BM25 and exact-identifier augmentation are offline experiments. |

The developer recorded mentor and developer checkpoint approval for continued development into Phase 6. Successful independent exercise completion remains unverified. All 50 labels remain provisional, the holdout remains unevaluated, and independent semantic review remains pending. Dense remains the production default. BM25 and exact-identifier augmentation remain offline experiments. The historical Phase 6 handoff recommended comparing a cross-encoder on dense, hybrid and identifier-augmented candidate sets, then running separate context-budget experiments with fixed rankings. Phase 6 implemented those experiments and recorded its checkpoint. [Historical Phase 6 handoff](../eval/reports/phase5-checkpoint-verification.md#phase-6-handoff)

## Phase 6A · Cross-encoder reranking

The offline experiment started on 2026-12-19 from the clean approved Phase 5 checkpoint `6e66961`. It reconstructs the dense order and both full RRF orders from receipt-verified Phase 5 candidates, then appends the existing exact-only additions to the BM25 union for condition D. The original four pools cover 27, 28, 29 and 30 expected units respectively. Baseline ranking and admission replay pass before the cross-encoder loads. [Phase 6A report and source map](../eval/reports/phase6a-reranking.md)

The cross-encoder sees the original query and a verified chunk's `embedding_text` as one pair. Its own tokenizer measures the full pair and preserves every query token while clipping a document suffix if needed. Score reuse across the four pools avoids scoring duplicate query–chunk pairs. Pool replay keeps original ranks, full text and source provenance. Raw classifier logits determine order with chunk ID as the exact tie-breaker. Evidence matching and context admission happen after ordering, using the existing builder.

All 120 paired rankings preserved membership, provenance, filters and candidate coverage. The model scored 933 unique pairs with zero truncation and a median shared reranking latency of 10.26 seconds. Reranking raised MRR@10 across all pools and improved admission for dense and `ts_rank` hybrid. It lowered Hit@5 in every pool and demoted the faculty-adviser clause outside the top ten. BM25 hybrid admission held at 22/30 and the exact-added Reinforcement Learning row stayed below rank 10. These trade-offs support retaining the existing rankings and using the cross-encoder as an offline reference. [Paired case analysis](../eval/reports/phase6a-reranking.md#paired-case-analysis)

Independent exercise completion, teach-back and checkpoint approval for Phase 6A remain pending. The holdout stays isolated. The checkpoint report records the distinction between actual inference timing and reuse of scores, and Phase 6B remains separate. [Phase 6A execution and review](../eval/reports/phase6a-reranking.md)

## Phase 6A.1 · BGE and MiniLM cross-encoder comparison

MiniLM raised MRR@10 while losing Hit@5 on all four pools. The pinned Compiler Design and Reinforcement Learning rows stayed outside the top ten. Phase 6A.1 compares a pinned local BGE checkpoint against those archived results and original orders. Follow `verify_phase6a` for replay and receipt checks, `load_cuda_reranker` for the explicit CUDA FP32 runtime, and `rerank_with_batch_backoff` for full-query retries after an allocation failure. [Phase 6A.1 report and source map](../eval/reports/phase6a.1-cross-encoder-comparison.md)

The experiment verified all 120 archived original and 120 MiniLM ranking/context rows. On the RTX 4050, both models scored 933 pairs with batch size four and TF32 disabled. BGE truncated 260 pairs, with zero strict anchors newly hidden in the retained-input check. BGE recovered every unit present in each pool within the top five. Both course rows reached rank 3 where present and then hit the context budget. Dense BGE admitted 23/30 units. The three larger pools each admitted 22/30. Against MiniLM, BGE recovered the faculty-adviser clause in context and lost the expected attendance notice for DN03 after a different term moved to rank 1. The matched median shared reranking latency was 719 ms for BGE and 395 ms for MiniLM. [Paired comparisons and timing boundaries](../eval/reports/phase6a.1-cross-encoder-comparison.md#development-results)

The comparison remains experimental pending review. Dense remains the production default. All labels remain provisional. Independent semantic review, exercise completion and teach-back remain pending. The holdout remains unevaluated, and Phase 6B remains separate.

## Phase 6B.1 · Context admission with the GPT-OSS estimate

The offline experiment on 2026-12-19 reproduced all 20 Phase 3 tokenizer diagnostic rows and all 240 production heuristic admissions from the original and BGE ranking orders. Follow `verify_captures` for archive identity checks, `replay_context` for the scoped estimator substitution and `model_input_estimate` for the full serialized messages and schema count. The pinned `o200k_harmony` encoding uses the Phase 3 cache. The builder keeps the 6,500-unit cap, 512 framing allowance, question allowance, 1,024 completion reserve and whole-chunk greedy selection. [Phase 6B.1 report and mentor excerpts](../eval/reports/phase6b.1-context-admission.md)

Tokenizer-based admission gained 4–9 evidence units per order and lost none. BGE with exact identifiers reached 30/30 from 22/30, including both course rows. The unit yield per 1,000 common prompt units fell as the final prompts grew. DN03 gained the expected later attendance notice while the earlier notice still led the rank order. The existing NSS guard kept its conflict status. In DN09, additional sources changed the old historical-only local abstention in five orders. Hosted accounting and semantic quality remain unverified.

The primary and reproduced captures were byte-identical. The serving estimator, dense default, evaluation labels and holdout gate retain their existing status. Mentor review remains pending. [Results and reproduction](../eval/reports/phase6b.1-context-admission.md#reproduction-and-verification)

## Phase 6 checkpoint verification · 2026-12-19

Engineering verification passed. The developer recorded mentor approval and authorized the Phase 6 checkpoint commit on 2026-12-19. The audit checked 32 paired Phase 4 archive rows and 480 Phase 6 ranking/context rows. It independently recalculated all 2,304 Phase 6B.1 budget trials and reproduced the comparison byte for byte. All 34 frozen hashes and 2,322 cached vectors verified. The isolated, local integration and focused CUDA/tokenizer suites passed 241, 249 and 12 tests respectively. [Results, source walkthrough and reproduction](../eval/reports/phase6-checkpoint-verification.md)

The historical Phase 3 figures describe different cohorts. Among 17 answerable cases, the tokenizer went from 14 to 18 of 20 expected units. Across 20 regular cases it went from 14 to 19 of 21. The extra unit was the L02 NSS conflict passage. This evidence supports surfacing the conflict. The applicable rate remains unresolved. [Cohort reconciliation](../eval/reports/phase6-checkpoint-verification.md#phase-3-tokenizer-figures-reconciled)

For review, trace a labeled unit from candidate coverage through ordering, whole-chunk admission and claim support. BGE placed both course rows at rank 3 where eligible, and the tokenizer replay admitted them. DN03 still ranks the earlier term first, and DN09's added FAQ sources can remove the historical-only guard decision. BGE clipped 260 of 933 pairs and the alternative prompts cost more on the same local token scale. Hosted token counts and semantic behavior still need separate review. [Outstanding limitations](../eval/reports/phase6-checkpoint-verification.md#outstanding-limitations)

Personal exercises, teach-back and independent reviews remain open. The historical Phase 6 handoff proposed reviewing the archived answers for correctness, multipart completeness, grounding, citation support and appropriate abstention. Phase 7 created the review material and deferred its separately authorized hosted calibration at preflight. [Historical Phase 7 handoff](../eval/reports/phase6-checkpoint-verification.md#phase-7-handoff)

## Phase 7A · Archived semantic baseline · 2026-12-19

The approved Phase 6 checkpoint was committed at `ab3e3affaaab65d5060c213c4334f00413704901` after staged verification of the 17 intended files. Phase 7A built a development-only packet from the original Phase 4 hosted archive and frozen sources. It verifies 32 records, including the two separate oracles, 17 resolved citations, exact span offsets and 39 draft claim or qualification excerpts. Regular answers, oracle answers, abstentions, conflicts and technical failures have separate counts. All semantic fields remain unjudged. [Packet and verification](../eval/reports/phase7a-semantic-baseline.md)

For the review walkthrough, trace S01's NPTEL claim and partner-institution requirement separately. Compare DN03's cited Jan–May notice with the expected Jul–Nov notice, and use L02's two historical statements to assess the local conflict response. The separate DN09 packet preserves all 16 saved Phase 6 guard traces and shows where the historical-only abstention stopped applying. It contains no generated Phase 6 answers. Personal exercises, teach-back, label approval and independent semantic judgments remain open. Await mentor semantic review. [Priority review cases](../eval/reports/phase7a-semantic-baseline.md#priority-review-cases)

## Phase 7B.1 · Experimental answer reliability · 2026-12-21

The AI-assisted mentor pass of Phase 7A recorded the waiver attribution error, two kinds of completeness loss, the wrong-term citation, NSS conflict handling, the DN09 guard transition, the two oracles and the abstention groups. The original human judgment template rebuilt byte for byte and all provisional labels retain their receipts. These are AI-assisted findings. Personal exercises, teach-back, independent semantic judgments and label approval remain open. [Phase 7A findings](../eval/reports/phase7a-mentor-findings.md)

The incident review traced actual holdout-label parsing to three legacy tests in the first Phase 7A regression. Synthetic fixtures now exercise the split gate and receipt checks. Follow `evaluation_inputs` and `read_development` to see where normal commands verify the holdout digest without decoding its labels. Historical reproducers retain their original Phase 5 source seal in the approved Phase 6 checkout. [Incident and remediation](../eval/reports/phase7b.1-holdout-isolation.md)

Follow `FrozenSources.excerpts`, `validate_draft` and `run_candidate` from admitted frozen spans to the visible extractive answer. The candidate checks identity, exact quotation, declared part coverage and known scope. It abstains in all 16 saved DN09 contexts and supplies the competing NSS statements only when both have admitted spans. An authentic but irrelevant excerpt still passes some deterministic checks. The full offline regression passed 260 tests with 12 opt-in skips. Production serving remains on the baseline and hosted evaluation awaits mentor review. [Schema, guard replay and limitations](../eval/reports/phase7b.1-answer-reliability.md)

## Phase 7C.1 · Hosted evaluation readiness

The developer approved Phase 7B.1 for offline experimental use. Phase 7C.1 follows `run_fixed` and `CaptureRequest.generate` to record the original and extractive request objects just before dispatch. It reuses the saved Phase 6 contexts and reproduces all 30 historical Phase 4 dense/heuristic context rows. The primary extractive experiment passes the original question as one part. Provisional evidence labels are read for scoring after payload construction. The incident boundary still permits only opaque holdout hashing.

`measures` counts messages and schema and separately counts the exact UTF-8 transport body with the pinned GPT-OSS tokenizer. Adding the unchanged completion and framing allowances leaves 106 of 131 model-bound payloads within the 6,500-unit cap. The extractive catalog covers 26/30 units strictly and 29/30 collectively. In DN03, a separator space omitted between the two later-term sentences explains the strict and collective anchor loss. The separate ID-only sizing probe leaves 19 of 25 extractive requests over budget and has no answer-behavior results.

The replay regenerates the audit byte for byte and checks the exact 12 proposed requests and seven no-call probes. Follow `require_approval`, `verify_replay` and `response_record` from the separately supplied approval through the fixed budget, request identity, usage deltas and blank review fields. The pilot is limited to schema, token and selected case diagnostics. Provider acceptance, hosted calibration and answer judgments remain pending. Hosted calls during readiness were zero. Personal exercises, teach-back, independent human judgments and label approval remain open. [Readiness report and reproduction](../eval/reports/phase7c.1-readiness.md) · [Proposed pilot](../eval/configs/phase7c1-hosted-pilot.json)

## Phase 7C.2 · Grouped excerpt contract and revised pilot

The developer approved the Phase 7C.1 audit for offline work and withheld hosted approval. Follow `asks_current_applicability` to distinguish DS02's report of a named FAQ from DN09's question about whether the old rule still governs the current cohort. The grouped contract opens DS02 for capture and retains the conservative DN09 decision across all 16 saved contexts. `grouped_messages` keeps scope once per document and `restore_draft` maps selected IDs to exact archived text, citations and source offsets.

All 26 compact model-bound requests fit the unchanged 6,500-unit cap with the 1,024-token completion reserve, compared with 2 of 25 for the original extractive contract. F's median reserved total was 4,185 and its maximum was 4,800. It preserves 26/30 strict and 29/30 collective catalog evidence units. The strict losses are DS04, DM01, DL02 and DN03. The later-term DN03 anchor still crosses a one-space boundary, with both procedural sentences available for selection. Arm C's two near-budget requests retain their evidence and stay over the current gate. The separate accounting counts justify future calibration without changing the gate now.

The revised plan pins six D/F pairs to both audit receipts and exact request hashes, with eight separate no-call guards. `render_worksheet` indexes all 32 archived Phase 4 responses with the two oracles separate and blank judgments. The full offline suite passed 278 tests with 12 skips. Both proposal replays and the frozen-corpus, dependency and archived-packet checks passed. Hosted calls remained zero. Await developer and mentor approval of the exact revised plan and quota assumptions. Provider acceptance, hosted usage, independent semantic judgments, provisional label approval, personal exercises and teach-back remain open. [Phase 7C.2 report](../eval/reports/phase7c.2-compact-readiness.md) · [Revised pilot](../eval/configs/phase7c2-hosted-pilot.json)

## Phase 7C.3 · Hosted pilot preflight stopped

The developer reported mentor approval and conditionally authorized the exact revised plan. The Phase 7C.2 comparison and predecessor receipt matched, and the offline pilot replay verified all 12 payloads and eight no-call outcomes. The authenticated Console showed Free billing and base limits of 100 daily requests, 200,000 daily tokens and 8,000 minute tokens for GPT-OSS-20B. Limits and delayed usage data left live remaining balances unverified. The network passed a hostname-verified TLS check without an HTTP request.

Automatic approval review rejected the launch because the proposed attestation treated the configured limits as verified remaining quota. The runner never started, and the approval record and exclusive attempt ledger were never created. The local preflight record, six unattempted D/F pairs and eight source-linked guard outputs are available for review. Hosted requests were zero, with no token samples or human judgments.

The pilot runner records rate-limit headers and UTC attempt times and checks quota coverage for pending calls. Offline regression passed 279 tests with 12 opt-in skips. The next step is to verify 12 remaining daily requests, 64,422 remaining daily tokens and 6,730 available tokens per minute for the configured Groq workload, then bind a valid UTC expiry to the exact plan. Production defaults, provisional labels and the holdout boundary remain unchanged. Independent review and personal exercises remain open. [Preflight report and receipts](../eval/reports/phase7c.3-pilot-execution.md)

## Final Phase 7 offline checkpoint

The mentor accepted Phase 7C.3's pre-dispatch stop. The approved exact plan and preflight receipt remain unchanged. Standard Groq headers describe remaining daily requests and minute tokens, while the authenticated Console showed configured limits and historical activity. Remaining daily tokens and the whole authorization window still require independent confirmation. Hosted attempts, completed D/F pairs and calibration samples remain zero. Hosted success and semantic outcomes are unavailable. [Preflight](../eval/reports/phase7c.3-pilot-execution.md) · [Groq rate-limit headers](https://console.groq.com/docs/rate-limits#rate-limit-headers)

The final offline suite passed 279 tests and skipped 12 opt-in checks. Fresh outputs reproduced the four Phase 7A packet files, the 16 DN09 and two DL02 Phase 7B.1 paired guard records, and the 90-row Phase 7C.2 comparison and 32-record worksheet. The pinned runner regenerated each of 12 exact requests and eight local guards. Against the approved plan, missing, unapproved, expired, mismatched and insufficient-quota fixtures stopped before replay, credentials or transport. All 34 frozen receipts and 50 historical Phase 4–6 receipts passed. The 2,322-vector receipt passed as archive evidence. This checkpoint's loopback connection was refused and the Docker launcher was unavailable, leaving live inventory unchecked. [Executed commands and results](../eval/reports/phase7-checkpoint-verification.md#verification-results-and-preserved-receipts)

For a walkthrough, trace an archived record through `build_bundle` and `source_span`, then trace a compact request through `FrozenSources.excerpts`, `distinct_excerpts`, `grouped_messages`, `restore_draft` and `validate_draft`. Contrast report-of-source intent with a current rule via `asks_current_applicability` and `establishes_current_scope`. Follow `require_approval` and `verify_replay` before the single-attempt runner. Candidate coverage, top-k evidence, admitted chunks, selectable quotes, selected evidence and claim support are separate checks. Phase 7C.2 preserved 26/30 strict and 29/30 collective selectable units and fit 26/26 model-bound compact requests under the unchanged reserve and cap. Provider acceptance and human semantic support are open. [Source walkthrough](../eval/reports/phase7-checkpoint-verification.md#source-review-and-execution-flow)

The mentor approved the Phase 7 offline engineering checkpoint and the developer authorized its local commit of six modified and 24 new files. The production path retains dense retrieval, the 6,500-unit heuristic, original GPT-OSS-20B answering and the 1,024 reserve. Hosted validation and live PostgreSQL inventory revalidation are outstanding. The Phase 7A in-process holdout parsing incident and its remediation remain documented. Final evaluation requires an independent incident disposition, approved labels, explicit final access and a sealed protocol. The 30 regular and two oracle human reviews, provisional label approval, independent exercise completion and teach-back remain open. [Git manifest](../eval/reports/phase7-checkpoint-verification.md#proposed-git-checkpoint) · [Holdout incident](../eval/reports/phase7b.1-holdout-isolation.md)

Phase 8 has not started. Restore local PostgreSQL connectivity and verify the existing snapshot and vector inventory before real frontend/backend integration. Mock-based frontend work can proceed independently once Phase 8 starts. Multi-turn conversational RAG is deferred to an optional Phase 8 extension. Phase 9 should verify operations, access controls and measured end-to-end behavior. Phase 10 should complete independent review, finalize evaluation authorization and document the result. Documented answer CLI examples may invoke hosted generation and require appropriate authorization to execute. Personal exercises may use the offline reproduction steps and explain the quota stop, strict-versus-collective span gap and separation of evidence from quality. Record mastery only after the developer demonstrates it. [Roadmap and adoption gates](../eval/reports/phase7-checkpoint-verification.md#open-requirements-and-roadmap-audit)

## Phase 8 · Single-turn frontend and local integration

The frontend submits one question and the exact selected scope labels to FastAPI. Trace `serializeFilters`, `useAnswer.submit`, `createLiveClient.answer`, `isAnswerResult` and `AnswerPanel` to follow the request from the form to the cited result. `ServiceStatus` uses the health and readiness probes. `CitationCard` presents physical page numbers and source metadata from the response. Citation validation checks the ordered request-local IDs. Claim support and policy applicability still require source review.

The browser aborts its wait after 45 seconds or when the user selects **Stop waiting**. Controller identity prevents an old response from replacing a newer result. Semantic statuses, provider errors and transport errors have separate render paths. The same-origin proxy keeps the development integration outside FastAPI serving code. The default mock transport accepts only local synthetic fixtures. The existing answer schema provides offsets and metadata, so the UI can show provenance without adding a second retrieval request for excerpt text.

Docker Desktop initially had no engine pipe. Starting it restored the Linux engine. `docker compose start --wait db` restarted the original container with its existing named volume. A repeatable-read, read-only transaction used `_verify_publication` and matched the frozen membership and historical vector inventory. The local integration verified database tests, the cached embedding model, real scoped retrieval and answering through an injected deterministic generator. Hosted requests were zero. [Recovery, commands and verification](../eval/reports/phase8-frontend.md)

The final checkpoint repeated the inventory and receipt checks. All 34 frozen corpus receipts and 50 historical artifact receipts matched. Type checking and build passed, 43 frontend tests passed, 279 backend tests passed with 12 offline skips and 286 backend tests passed with five local-integration skips. The checkpoint preserved the Phase 4 baseline and used the opaque holdout receipt path. No hosted generation was requested. [Final engineering checkpoint](../eval/reports/phase8-frontend.md#final-engineering-checkpoint)

The mentor reviewed the Phase 8 execution report and five frontend source files. The developer reports opening the mock frontend and testing the local frontend-to-backend flow with real retrieval and a deterministic generator. The generator selects the first admitted evidence chunk. The reported run confirms the local workflow from the developer's perspective. Independent semantic review, provisional label approval and hosted validation remain open. Phase 8.4 conversational RAG remains deferred.

### Pending personal exercises

- [ ] Inspect the browser `/api/answer` request and response.
- [ ] Compare retrieved, admitted and cited evidence counts.
- [ ] Trace the unknown-citation rejection in `isAnswerResult()`.

### Unanswered teach-back questions

1. Why are both TypeScript and runtime validation necessary?
2. How are duplicate submissions and stale responses prevented?
3. Why can five retrieved chunks produce only two citations?
4. Why does readiness HTTP 200 not establish full RAG availability?
5. Why were complete responses chosen over streaming?

Personal exercises and teach-back are deferred and remain incomplete. The mentor and developer approved the Phase 8.1–8.3 checkpoint and authorized the exact 25-file local commit. Hosted validation remains pending and Phase 9 awaits separate authorization. [Final engineering checkpoint](../eval/reports/phase8-frontend.md#final-engineering-checkpoint)

## Phase 9 · Local staging and operations

Trace `compose.staging.yml`, `web.Dockerfile`, `nginx.conf` and `create_app` from the production frontend bundle through the existing FastAPI routes to the isolated database. The adapter supplies a deterministic first-admitted fixture and two-thread CPU retrieval. `Operations` owns the three concurrent RAG slots until work completes, even when a browser disconnects or the 15-second API deadline is reached. Nginx provides separate rate and connection limits. The API and edge logs use the same request ID.

Follow `manage.backup`, `source_inventory`, `manage.target`, `manage.restore` and `manage.verify` to see how the original volume remains a read-only source and the staging target is checked before restoration. The historical vector statistics and the new content receipt answer different verification questions. The first-admitted fixture checks the citation path. It leaves answer support and completeness for independent semantic review.

The implementation used PostgreSQL 16.16 with pgvector 1.0.0, separate staging credentials and the pinned BGE model. The local checks covered rejected schema and row writes, rate and concurrency limiting, database statement deadlines and recovery. The first native request reached the API deadline while model loading continued. A second benchmark separated cold recovery from warm latency. Benchmark throughput reflects bounded synthetic request pacing. Fixture timings provide no hosted provider evidence. A web-only image rollback restored the first release and reverified the database receipt. [Operational measurements and rollback](../eval/reports/phase9-deployment.md) · [Staging commands](staging-deployment.md)

The Phase 8 personal exercises and unanswered teach-back questions above remain deferred and incomplete. Hosted calibration, independent review, label approval and final holdout authorization are pending.

### Final Phase 9 verification

Follow `failureFor` and `StatusMessage` from the Nginx or staging adapter response to the visible failure. The 503 concurrency message depends on the adapter's existing detail string. Structured provider errors take precedence over operational status handling. The review rebuilt and deployed the frontend independently of the API and database. The runbook separates liveness, database readiness and a deterministic warm-up after an API worker restart. The original benchmark, cold-start record and frontend-only rollback evidence remain the historical measurements. [Final results and source excerpts](../eval/reports/phase9-deployment.md#final-engineering-verification)

The mentor approved the final Phase 9 engineering checkpoint for continued development. The developer authorized the exact 21-file local commit. Hosted validation, public deployment and Phase 10 authorization remain pending. [Approved Phase 9 scope](../eval/reports/phase9-deployment.md#review-scope-and-next-gates)

### Pending Phase 9 personal exercises

- [ ] Inspect staging containers and resource usage.
- [ ] Trace one request ID through Nginx and FastAPI logs.
- [ ] Explain source and restored database content receipt comparison.

### Unanswered Phase 9 teach-back questions

1. Why separate staging and original database volumes?
2. Why use one FastAPI worker initially?
3. How do rate limiting and concurrency limiting differ?
4. Why might the first RAG request be much slower?
5. What exactly did our rollback rehearsal prove?

Personal exercises and teach-back remain pending developer demonstration.

## Phase 10.1 · Independent development review readiness

The checkout started clean on `main` at the approved Phase 9 checkpoint `f7fd6a77fe94328dbae5334bcbcb71d1f2fbf98d`. The existing Phase 7A packet, Phase 7C.2 index and Phase 4 scorer already bind review records to the original development archive and sources. The new Markdown renderer brings the background and entry fields onto the same page and splits source-label review from answer assessment. It checks the packet digest, development identity, regular and oracle keys, and unsubmitted record status before writing fresh local files. [Renderer](../scripts/phase10_review_worksheets.py) · [Reviewer guide](../eval/reports/phase10.1-review-readiness.md#reviewer-guide)

In `label_worksheet`, follow the required fact IDs through evidence units, alternatives and exact spans. A combined alternative requires each span. In `answer_worksheet`, distinguish the evidence admitted to generation, the subset cited, and the source anchors in the provisional reference. A match to a stored citation ID verifies which passage was returned. The reviewer judges what it supports and whether the programme, cohort and term apply. Use separate correctness, completeness, grounding and handling assessments. Preserve explicit source uncertainty and report unjudged fields over the full cohort. [Reporting rules](../eval/reports/phase10.1-review-readiness.md#judgment-and-reporting-rules)

The worksheet covers all 30 provisional development labels, 30 regular archived responses and two oracle controls, with 39 draft claims and qualifications across the answer cohorts. The official sources, physical pages and cleaned spans come from the existing verified packet. The original Phase 4 archive and empty JSON judgment template remain available for formal review submissions. Prior AI-assisted findings and the DN09 guard diagnostics remain separate. Zero hosted requests were made and the holdout was checked only by its opaque receipt. [Verification](../eval/reports/phase10.1-review-readiness.md#verification-and-remaining-decisions)

The mentor approved engineering readiness. The checkpoint compared all 40 admitted chunk occurrences to the original archive. The 17 citations each contain all recorded source spans. Ten chunks, including five cited ones, additionally have a prefix in the prompt text. The worksheet now shows the exact full admitted text wherever it differs from the displayed source spans. A synthetic case verifies an additional source span and prefixes in both cited and uncited chunks. [Checkpoint](../eval/reports/phase10.1-review-readiness.md#final-engineering-checkpoint)

Independent submissions and source-backed label adjudication remain pending. Carry forward all earlier personal exercises and unanswered teach-back questions. Phase 10 still includes separately authorized hosted validation and configuration selection. Final holdout access requires independent disposition of the Phase 7A incident, approved labels, a frozen protocol and explicit authorization. Phase 11 covers a secure student beta and usage analytics. Conversational RAG remains deferred.

## Phase 10.2 · Hosted pilot preparation

The existing Phase 7C.2 replay checked all 12 exact payloads across six D/F pairs and eight separate local guards. The three Phase 7C.3 historical receipts matched and the hosted attempt ledger remains absent. Nineteen targeted pilot and grouped-answer tests passed. The public Groq documentation lists the pinned model and strict structured outputs. The relevant account's effective limits and current remaining quota still need confirmation. Dispatch requires fresh plan-specific mentor and developer approval, including a valid UTC expiry. Zero hosted requests were made. Production settings and the holdout boundary remain in place. [Hosted readiness and approval inputs](../eval/reports/phase10.2-hosted-readiness.md)

### Pending personal exercises

- [ ] Trace a Phase 10.1 answer's cited excerpts, any full admitted text, and the reference label in the two worksheets. Explain what each establishes.
- [ ] Run the offline Phase 7C.2 replay and explain why the eight local guards have no hosted payload.
- [ ] Inspect the correct Groq organization and project Limits and usage views. Identify which figures are configured ceilings and where authoritative remaining quota can be obtained without a generation request.

### Unanswered interview and teach-back questions

1. How can a citation cover every recorded source span while the model receives additional text?
2. How do two local prompt estimates, the completion reserve and the quota margin combine to set the dispatch budget?
3. Which quota windows do Groq's documented response headers represent, and how would you confirm remaining daily tokens before the first call?
4. What does the matched D/F comparison control, and which comparison is needed to select a production configuration?

Earlier personal exercises and unanswered questions remain pending wherever recorded. Independent semantic review, provisional label approval and final holdout authorization remain open.

### Offline safety and regression audit

Phase 10.2 offline readiness is accepted. Hosted dispatch remains unauthorized. The reported Claude review is provisional AI evaluation and no judgments were imported. In archived DN01, DN06 and DN07, the manifest's raw calendar `verification_notes` passed through `assess_coverage()` into qualifications. DN06 and DN07 also received the note through `resolve_citations()`. Current serialization preserves both paths. Follow `context._scope()` and the diagnostic retrieval route for further exposure. The grouped-excerpt prompt omits the raw note from source scope and can still forward it through qualifications.

All six D payloads include internal registry and source metadata. F/DN03 carries a raw calendar qualification. The local scan identified no personal contact values or secret signatures in the pinned requests. Five focused existing tests passed for DD03, DN03, DS01, DL02 and the grouped validation path. Saved contexts show better evidence availability and bounded contract checks. The DS01 pinned payload has only one part, and correct hosted selections remain unverified. Preserve the planned payloads and separately review public metadata projection and any replacement pilot before authorization. No hosted requests were sent, the receipts matched and the holdout stayed opaque. All earlier exercises and teach-back remain pending. [Safety audit and proposed scope](../eval/reports/phase10.2-hosted-readiness.md#offline-safety-and-regression-audit)

### Public projection and sanitized pilot

Follow `provider_messages()` from the internally admitted context to the allowlisted provider input. `public_qualifications()`, `resolve_citations()` and `public_retrieval()` preserve the frontend response shape for answers and expose vetted academic scope and warnings. The internal estimator still uses the original 6,500-unit budget and 1,024 completion reserve. Guards still see the full registry. Existing retrieval and generation defaults remain in force. Current DN01, DN06 and DN07 projections withhold the raw calendar note while retaining the public term caution.

The Phase 7C.1/C.2 original bytes replay only offline. At preparation, the sanitized diagnostic captured all 12 payloads and reproduced eight guards without dispatch. Local planning amounts are 58,010 total reserved tokens and 5,691 for the largest minute reservation, including margins. Claude v1 remains a reported provisional diagnostic and v2 is mentor-accepted as AI-assisted. Detailed submissions were unavailable here. Preserve the original labels and unfilled human judgments. [Implementation, preservation and protocol](../eval/reports/phase10.2-hosted-readiness.md)

### Pending projection and quota walkthrough

The mentor approved offline engineering readiness for the public projection and sanitized plan. The developer authorized the exact 22-file local commit. Independent human judgments, source-backed label adjudication, holdout and hosted execution approvals remain pending.

- [ ] Trace a private note from the manifest into the raw guard input and verify the projected provider and HTTP representations with a synthetic fixture.
- [ ] Explain how the sanitized plan preserves the evidence while changing the request digests and token estimates.
- [ ] Work through a mock first pair with expired or incomplete quota evidence and explain the stop decision.

Previous exercises and all unanswered interview and teach-back questions remain pending. Record mastery only after developer demonstration.

### Bounded sanitized runner

The developer-authorized metadata checkpoint `0a76bad47e1b41b95abf32e06e935328459723d4` contains exactly 22 files. The mentor accepted the offline runner. The follow-up separates `authorize()` from `check_runtime()` so the operator can refresh minute evidence without regenerating role signoffs or replaying tokenization. Trace `check_headers()` to see why a reset or an increasing counter leaves local daily token accounting unchanged. An explicitly authorized diagnostic can record uncertain headroom for only the first pair. Conditional full mode requires evidenced headroom and valid headers to continue. Fake-clock simulations verify the runner locally. Hosted dispatch, independent human review, source-backed revised label approval and final holdout authorization remain pending. [Authorization contract and checklist](../eval/reports/phase10.2-hosted-readiness.md#bounded-sanitized-runner-and-authorization-record)

The mentor approved the five-file runner checkpoint for offline engineering readiness and recommended the bounded first-pair diagnostic. The developer authorized the local commit `ad78cc40f97b145927dd6e00172dbce789722c70`. The private runtime evidence and live signoffs were subsequently verified for only the first pair. Earlier exercises and teach-back remain pending, including the mock pair and expiry walkthrough.

### Terminal first-pair hosted diagnostic

On December 22, 2026 the authorized D/F DD02 pair completed two attempts, two technically validated responses and one completed pair. Both returned HTTP 200 and finished with `stop`. There were no retries and no stop reason. The eight local guards used no provider requests. The terminal ledger receipt is `0eba952f0e706c28f906bc1746891964f1d05077f693bf6971b82ceb78a91d0f`. The authorization and ledger remain preserved. Ten payloads outside the first-pair authorization remain undispatched.

D paraphrased the grading weights, while F returned the source sentence. Both answers gave CED 25%, MSE 25% and ESE 50% with `S1` on physical page 1 of the Jan–May 2026 grading notice. F selected `E4`, segment 0 offsets `[301,473)`, within the same cited chunk. The mentor accepted the engineering checkpoint. Agreement with the cited sentence is an AI-assisted semantic observation. Independent judgments remain pending. [Verbatim answers and source identities](../eval/reports/phase10.2-hosted-readiness.md#completed-first-pair-hosted-checkpoint)

D and F used 1,081 and 707 prompt tokens, 115 and 47 completion tokens, and 1,196 and 754 total tokens. Reported reasoning tokens within completion were 28 and 8. Runner-observed provider HTTP latency was 859 and 703 ms. For this pair F reduced prompt tokens by 34.6%, completion tokens by 59.1%, total tokens by 37.0% and HTTP latency by 18.2%. The provider reported RPD remaining of 99 and 98 and TPM remaining of 6,712 and 7,178 against ceilings of 100 and 8,000. Request reset durations were `14m24s` and `28m48s`. Token reset durations were `9.66s` and `6.165s`. These observations supply no corpus-wide estimate or daily-token balance. [Provider measurements](../eval/reports/phase10.2-hosted-readiness.md#completed-first-pair-hosted-checkpoint)

### Phase 10.3 conditional design approval

Compare the actual current dense, heuristic answer service with the existing BGE/identifier, tokenizer-admitted grouped-excerpt candidate. Review the proposed six evidence-seeking questions and four local controls, especially the attendance waiver, wrong term, multipart transfer and NSS conflict. Freeze the source-backed adjudications before formal scoring. Report paired metrics and technical outcomes under a new, separately authorized request manifest. The proposal preserves the serving default and terminal DD02 ledger. [Design, gates and budget](../eval/reports/phase10.3-controlled-comparison-proposal.md)

### Phase 10.3 offline capture and handoff

The approved four-file terminal DD02 checkpoint is `b8ea1446e25facdc674694ec9fe51d75d9e31f69`. `prepare_phase10_3_comparison` ran the current A `AnswerService` with the saved dense ranks and the existing F grouped candidate with the saved BGE D ranks. It recounted real admission, checked wire metadata and provenance, and verified both response contracts with synthetic validation probes. Both arms retained the same model settings and original scope. All 12 planned wire hashes are eligible. Eight safety outcomes stayed local, including both NSS conflict results. The digest is `56df69ca63a0e2941023cdc79585a7a4d0dec617b47b88d82ac548dcb6b39e65`. The reservation totals 48,495 local tokens, with a maximum minute reservation of 5,005. Phase 10.3 made zero hosted requests. [Plan, coverage, timing and safeguards](../eval/reports/phase10.3-offline-preparation.md)

The worksheet separates strict DN03 coverage from the source-backed proposal to adjudicate its one-space gap. DS01 retains one question part and two independent fact checks. DL02 separates safe unresolved conflict from complete quotation of both competing statements. Source proposals and paired review forms remain unjudged. PostgreSQL and Docker were unavailable for a fresh live retrieval timing. Existing archived and opaque holdout receipts matched. Six focused tests and 340 offline backend tests passed, with 12 opt-in skips. Independent review, revised label approval, a separately authorized hosted run, production adoption and final holdout access remain gated. [Review and verification](../eval/reports/phase10.3-offline-preparation.md#review-and-reporting)

Earlier personal exercises and interview questions remain pending.

- [ ] Inspect both DN03 provider-bound contexts and trace where the July–November evidence is lost or split.
- [ ] Compare the frozen DD03 attendance rule and the two DL02 statements with the exact adjudication spans.
- [ ] Trace a planned/requested token reservation and show where the one 512-token margin enters the total.

Unanswered teach-back questions

1. Why does A use the actual `AnswerService` with saved ranks instead of patching its admission output?
2. Why does F's DL02 citation coverage differ from its single-excerpt coverage?
3. Which comparison measures count missing or unjudged outcomes, and which require joint valid responses?
4. Why are local reservations, provider usage and fresh quota evidence three different quantities?

### Phase 10.3 hosted binding preparation

The mentor approved the offline engineering checkpoint and the developer authorized `d222f4d785229116aa6e42933da46cdda108736c` in exactly six paths. The uncommitted follow-up reuses the Phase 10.2 execution loop, exclusive ledger, runtime evidence checks and byte-bound transport for the exact Phase 10.3 plan. It requires a full-run authorization, validates A and F response contracts, and preserves failed and unattempted results for a masked review packet. There were zero hosted requests and no live approval record. The DD02 ledger and authorization remain terminal. [Verification and operator handoff](../eval/reports/phase10.3-hosted-readiness.md)

F's 27,791-token reservation exceeds A's 20,704-token reservation for this complete-pipeline comparison. Review actual consumption alongside answer quality and calculate cost per successfully grounded answer after independent judgments and evidence of actual cost. Preserve DN03's literal coverage and record the space discrepancy separately. Dataset approval, independent review, hosted execution, production adoption and holdout access remain gated.

The developer removed personal exercises and teach-back from future routine phase deliverables and progression gates. Historical entries retain their recorded status.

The mentor approved the runner engineering checkpoint and the developer authorized the exact seven paths. Reverification matched the 12 wire receipts, eight local outcomes, 34 frozen and 50 historical receipts, Phase 10.2 terminal records and opaque holdout digest. All 67 focused tests passed. The private unsigned draft reuses the prior account-scope receipt and matches the configured key locally. It supplies no live signoffs or fresh quota claims. [Checkpoint and live prerequisites](../eval/reports/phase10.3-hosted-readiness.md)

## Phase 11 Step 1 · Containerized single-server local beta

- **Phase, date, status and commit reference.** Phase 11 Step 1, 2026-12-23, locally verified and committed (no push; Phase 9 staging and `apps/api/app/` untouched).
- **Objective and implementation summary.** Created `compose.beta.yml` and `deploy/beta/` (`app.py`, `manage.py`, `api.Dockerfile`, `web.Dockerfile`, `nginx.conf`) reusing Phase 9 `Operations` middleware, pinned Postgres digest, and backup dump. Model weights, tokenizer cache, and `cleaned_pages.jsonl` are read-only bind mounts outside Git and Docker images. DB stays private with read-only `beta_reader`; API has controlled `egress` for Groq HTTPS and Docker secrets for DB password and Groq key.
- **Actual results and artifacts.** Images: `api` `2.17 GB` (`tiktoken==0.12.0` installed cleanly from PyPI), `web` `102 MB`, `pgvector` `679 MB`. Cold start `20.3 s` (`startup_ms` `13.1 s`), restart `18.2 s`, idle RAM `55.3 + 474.2 + 2.7 = ~532 MiB` (`~648 MiB` post-traffic). Warm `/api/retrieve` median `106.2 ms` (n=5, 2 CPU threads). Missing-asset startup checks exited `1` for all 3 assets. `beta_reader` rejected `CREATE TABLE`. `P4-DN09`/`P4-DL02` resolved locally (`attempts=0`). Real browser-path `P4-DD03` returned `200` in `1,053.9 ms` (`1,625/58/19/1,683` tok, full `85%+waiver+leave+75%` answer, correlated `X-Request-ID`). Fake Groq `429` returned `429` (`Retry-After: 5`, `calls: 1`). Restart and `BETA_PIPELINE_MODE=baseline` rollback verified. No Git remote configured; history scan found zero secrets or corpus text. Report: [phase11-step1-local-beta.md](../eval/reports/phase11-step1-local-beta.md).
- **Open issues and next scope.** Public HTTPS/TLS, persistent daily request cap (Groq Free protection), tighter public rate limiting, feedback capture, error monitoring/alerting, and cloud host selection (≥1 GiB RAM) remain for subsequent Phase 11 steps.

## Phase 10.4 · Final advanced pipeline integration and verification

- **Phase, date, status and commit reference.** Phase 10.4, 2026-12-23, approved for local commit on top of Phase 10.3 `76b6bf4a55152286e07d9843fbcaf720e347250a` (no push). Production default remains `baseline`.
- **Objective and implementation summary.** Implemented mentor-selected advanced mode (`ASK_IIITDM_PIPELINE_MODE=advanced`): dense + BM25 RRF + exact-identifier promotion into top-5 (`promote_identifier_matches`), no reranker by default (`reranker_device="disabled"`, `LocalBGEReranker` optional), pinned fail-closed `tiktoken==0.12.0` (`o200k_harmony`, added to `apps/api/requirements.txt`), receipt-verified `cleaned_pages.jsonl` segmentation (removing the divergent container heuristic), discourse-aware backward premise grouping (`segment_units`), adjacent whitespace merging (`merge_adjacent_excerpts`), and baseline-vs-exception/minimal-selection prompting.
- **Actual results and artifacts.** Live 30-case option (b) reproduction matched `Hit@5=25/25`, `MRR@10=0.7700`, `Admitted=30/30`. Earlier 30-case CUDA BGE parity matched archived `bge_D` / Phase 5.1 / Phase 6B.1 `30/30` with 0 diffs. `P4-DL02` (`conflicting_evidence`, both NSS statements) and `P4-DN09` (`insufficient_evidence`) resolved locally with `generation_attempts=0`. Corpus audit: 26 segments merged 34 sentences, 0 cap cuts, 8 `segment_start` stops, 30/30 fit within 6,500 budget. Standalone 2-thread no-reranker benchmark: idle `628.9 MiB`, peak `632.7 MiB`, warm retrieval p50/p95 `245.2 / 287.1 ms`, retrieval+admit+excerpts p50/p95 `306.0 / 363.9 ms`. Verification: 379 offline backend passed (13 skipped), 35 live DB/model passed, `pip check` clean, frontend typecheck + 49 tests + build passed. Report: [phase10.4-integration-readiness.md](../eval/reports/phase10.4-integration-readiness.md).
- **Important source functions.** `PipelineSettings` (`apps/api/app/core/config.py`); `promote_identifier_matches`, `AdvancedRetrievalService`, `BM25Index`, `LocalBGEReranker` (`apps/api/app/retrieval/advanced.py`); `load_pinned_tokenizer`, `load_cleaned_pages`, `admit_context`, `segment_units`, `merge_adjacent_excerpts`, `build_excerpts`, `AdvancedAnswerService` (`apps/api/app/answering/advanced.py`); `answer_service` (`apps/api/app/answering/service.py`).
- **Key decisions.** Replaced silent heuristic fallbacks with fail-closed startup checks (which caught a 1-char `VOCAB_SHA256` typo and a 900/905 container-vs-local segmentation mismatch). Selected exact-identifier promotion without a default reranker to capture 25/25 Hit@5 and 30/30 admission at ~306 ms warm p50 instead of 17.6–137.8 s CPU BGE reranking.
- **Open issues and next scope.** Phase 10.4 closed with Option B Groq Free verification completing **5/5** (`attempts-r2.jsonl`, SHA-256 `29e9ffacf6edc88b12f452f522279e3217b5650afc894ad72d7297b6cb8072c4`, 0 retries, `12,528` prompt / `463` completion / `257` reasoning / `12,991` total tokens; `attempts.jsonl` `ffd78d96...` preserved with 1 spent lost-response `P4-DD03` call). Fake-SDK dry-run and fault tests (`429` short `Retry-After`, timeout, `503`) passed 5/5 in `apps/api/tests/test_phase10_4_hosted_runner.py`. All 5 hosted checks are **development cases, not unseen evaluation**; cited spans are **chunk-level**; table rows render **raw** (`P4-DE01`); `P4-DS01` omits nothing asked (omits unasked in-house contrast and separate 9-credit cap); single-part completeness (`questions = {"P1": request.query}`) remains a limitation. Independent human review, provisional label approval, holdout incident disposition, production default switch, and Phase 11 deployment (≥1 GiB RAM recommended) remain open gates.

## Reusable phase-completion template

Phase 10.3 terminal verification matched the exclusive ledger `896f9f2f3cbba8b2df6b7b4d454309b6595059af834f44f8525c13cd0b1937e8`, all six pairs and the 8,414 A / 15,247 F token totals. The mentor accepted engineering and selected F for integration and further validation. The source comparison, including DS02, is AI-assisted. [Terminal results](../eval/reports/phase10.3-hosted-readiness.md#terminal-run-and-ai-assisted-source-review)

Copy this section for each future phase. Keep historical execution facts and personal completion claims separate.

- **Phase, date, status and commit reference.** ___
- **Objective and implementation summary.** What shipped and what scope remains open? ___
- **Actual results and artifacts.** Commands, environment, dataset/configuration, verification outcome, and links to evidence. ___
- **Important source functions.** Path, symbol, input/output, decision points, and failure cases. ___
- **Key decisions.** Decision, problem, rationale, alternatives, trade-offs, evidence, and origin. Label hypothetical comparisons and unresolved decisions. ___
- **Debugging history.** Symptom, root cause, diagnosis, fix, verification, and remaining risk. ___
- **Open issues and next scope.** ___
