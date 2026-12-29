# Ask-IIITDM V2 · Local portfolio demo

**Local demo update** · V2 now looks up B.Tech semester lists and exact course titles or codes locally. For example, try “List fourth semester subjects for ECE 2020” or “Which semester is 25DS3009 in?” If a clarification asks for the curriculum edition, edit the original question to include it. The release metrics below belong to the earlier frozen image. Use the pinned runner for the three pending evaluation cases.

The [release review](../eval/reports/v2-final.html) covers 27/30 prompts. V2 missed the completeness threshold with 15/20. Use it for a guided demonstration of course tables, scoped dates, page citations and safe refusals. Verify any consequential decision directly with Academic Affairs. Independent student validation and public hosting remain out of scope for this release.

## Finish the evaluation

The run stopped with one request reported available. Wait until the shared account has at least four requests and adequate tokens for the three remaining prompts. The first command only lists pending IDs. On this machine the second command appends their first attempts to the local data. No scheduler is active.

```powershell
.\eval\datasets\v2-final\run.ps1 -Resume -PlanOnly
.\eval\datasets\v2-final\run.ps1 -Resume
```

Expected pending IDs are T22, T23 and T24. The runner checks the case and candidate hashes, cross-checks the attempt ledger and refuses to repeat prior IDs. Keep `data/processed/v2-final.jsonl` and `data/processed/v2-final-attempts.txt` together. A mismatch requires inspection. Grade the new responses against the [frozen criteria](../eval/datasets/v2-final/cases.tsv) and update the [scorecard](../eval/reports/v2-final.tsv) and HTML after review. These three cases can change the boundary and factual totals only. The previous 20 answerable cases are closed.

## Frozen build

| Item | Value |
|---|---|
| Application source | `87157dc` |
| API image | `sha256:eec5a53aebfd0b1e282d076eb99fbd01bfe3ff8daa25a1546dcbb8d0357a4a2d` |
| Corpus | `36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9` |
| Prompt | `db35b630c94fe636e442e9b9ac6e405959cdf7c435273191dc10273238c59723` |
| Cases | `42ad9b13ef71b3a28448c8a6cbc5fcdb0c1f4871f83067b1f03374a1488068de` |
| Generation | `openai/gpt-oss-20b`, low reasoning effort, temperature 0, 1,024 completion tokens reserved within 6,500 total, one attempt |

These images, populated database, caches, credentials and run logs are machine-local. A fresh image build may have a different ID. To revert just the local V2 API, use the saved image and keep the candidate tag for the evaluation.

```powershell
docker image tag ask-iiitdm-beta-api:sections-v2-before-final ask-iiitdm-beta-api:sections-v2
docker compose -f compose.v2.yml up -d --no-build --pull never --wait sections web
```

## Supervised local feedback

Use [localhost:8090](http://127.0.0.1:8090) on the operator's computer. The address only works on that computer. Tell participants that questions and relevant document passages may go to Groq. Use hypothetical cases without names, roll numbers, transaction IDs or sensitive details. The assistant cannot access student accounts or live bookings.

1. Collect each student's own question before showing examples. Keep the first response, including any error. Use the [blank TSV](../eval/datasets/v2-multipart/student-feedback.tsv) and leave reviewer fields blank until verification.
2. Ask whether the response helped and which requested details were missing. Check the original PDF for the programme, term, exceptions and every requested part. Record wrong dates or unsupported decisions separately. Refer consequential academic decisions to the institute.
3. Check available quota before a session and pause on rate limits. Count repeated questions separately. Report complete answers, appropriate clarifications and refusals, and provider failures separately.

## Offline regression · 29 December 2026

The local V2 Docker beta uses GPT-OSS 20B and makes at most one Groq attempt per submission. Rate limits can still interrupt a session. The shared free-tier balance is unknown until verified. The original beta is separate and unchanged on port 8089.

| Check | Observed with generation disabled or stubbed |
|---|---|
| F01–F05 and F07 | All six complete answers unchanged using local logic or previously saved claims matched to the same passages. |
| F06 | Smart Manufacturing and older curricula excluded. The replay omitted the two obsolete S3 references and kept S1 for both claims. Semester 5 and LTPC 3, 0, 2, 4 passed. Live citation choice remains untested. |
| F08 | The correct signalling row was first. No model answer exists after the original 429. |
| F09 | The saved Arjuna claim passed against the original passages. The replay supplied a missing-part flag because the raw plan was unavailable. The reply explained that availability cannot be checked live. |
| F10–F12 | Asked only for the end-sem score, explained lack of portal access and identified the missing calendar term. |
| Prior O1 and O4 | January–May context retained February 23 and March 9 without October. The CSE credit conflict still triggered locally. |

The [first-attempt report](../eval/reports/v2-fresh12.html) remains the live record. No claims were rescored. These are engineering regression checks. The API suite's opt-in database, model, tokenizer, reranker and Groq tests were skipped. The separate container checks used the existing local database and cached embeddings model. No live model requests were made.

For a supervised pilot, use fresh student wording, collect whether each part was answered and whether the cited page supports it, and record provider errors separately. Avoid entering private identifiers or payment details. Public access remains disabled.

[First-pass answers and offline evidence](../eval/reports/sections-v2.html) · [Row export](../eval/reports/sections-v2.tsv) · [Reference questions](../eval/datasets/oracle-probe/cases.json) · [Three additional probes](../eval/datasets/oracle-probe/transfer.tsv)

## Start and stop

The populated ask-iiitdm-beta database must already be running. Use Docker Compose with support for `!override` and `!reset`. Run from the repository root.

For a first build with the populated beta and local dependencies in place, run `docker compose -f compose.v2.yml build`. On the release machine use the existing images directly.

```powershell
docker compose -f compose.v2.yml up -d --no-build --pull never --wait
Invoke-RestMethod http://127.0.0.1:8090/api/ready
```

Use [V2](http://127.0.0.1:8090) or [the original](http://127.0.0.1:8089). They use the same Groq credentials and quota. For a local conflict demo, ask “In the 2025 CSE curriculum, compare Prompt Engineering and Human Computer Interaction. Are they in the same semester and which has more credits? Give both course codes and credit values.” The verified build identifies different HCI credit counts in pages 3 and 33 without contacting Groq.

To stop only V2, run `docker compose -f compose.v2.yml stop`. The original service and database stay running.

## What changed

- [Section retrieval](../apps/api/app/retrieval/sections.py) reuses hybrid ranks, matching course rows and neighboring evidence within the filtered corpus. Chunks retain their existing identifiers. Context uses the structured snapshot by default.
- [Section answering](../apps/api/app/answering/sections.py) applies scope checks before token admission, sends intact evidence units, and validates claims separately. It labels historical sources and retains supported claims when other claims fail. A valid source marker cannot establish that all conditions of a policy were preserved.
- Credit conflict detection is limited to parseable LTPC tables within a document. It cannot adjudicate policies across versions. The same local check must find both rows in context.
- The V2 experiment changes retrieval, prompting and validation together. It does not isolate which one caused each improvement. The developer reviewed outputs against the same criteria as the original comparison. The original score remains separate. Do not publish the first-pass score as accuracy for the later build.

## Verify

Run `.venv\Scripts\python.exe -m pytest apps/api/tests/test_sections.py -q` for local unit checks. Readiness and the conflict demo do not require a live generation call. The [fresh 12 report](../eval/reports/v2-fresh12.html) covers the scope-filtered build and separates local decisions from Groq calls. These prompts are now development cases.
