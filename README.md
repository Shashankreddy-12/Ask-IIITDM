# Ask-IIITDM

<img align="right" width="235" src="apps/web/src/campus.svg" alt="Illustration of the IIITDM campus">

A student asks *“Which semester is Computer Networks in?”* A second student asks *“Can extra NPTEL credits replace a missing elective?”* The first question needs the right curriculum table. The second needs a policy and its exceptions.

Ask-IIITDM searches **24 IIITDM Kancheepuram PDFs across 581 pages**. It answers with source pages, asks for a missing detail or explains what the documents cannot establish.

**[Try the live demo on Azure](https://ask-iiitdm.centralindia.cloudapp.azure.com/)** · [Results](#evaluation) · [Architecture](#architecture) · [Deployment](#deployment) · [Run locally](#run-locally)

Python · FastAPI · PostgreSQL / pgvector · React · TypeScript · Docker Compose · Azure · Nginx

**Try a curriculum lookup.** Ask *“List fifth semester courses for the CSE 2025 batch.”* Then use **Edit question** and replace *“2025 batch”* with *“2025 curriculum”*. The first question needs confirmation. The second returns the full list with a citation to page 3, without calling an LLM.

This is an unofficial portfolio demo. Avoid personal information. Some questions and relevant passages go to Groq for generation.

## What students see

| Question | Behaviour |
|---|---|
| Which semester is Computer Networks in? | Finds semester 5 in the indexed CSE and CSE-AI curricula. The course code changes from `CS3001` in 2020 to `25CS3000` in 2025. |
| List the fifth-semester courses for CSE. | Asks for the curriculum year before returning a semester list. |
| I finished 12 NPTEL credits. Can the excess cover an in-house elective shortage? | The 2025 FAQ caps transfers at 9 credits and rules out that substitution. See case T01 in the [answer log](eval/reports/v2-final.tsv). |

The assistant has no access to student accounts, individual approvals or live availability. Academic Affairs should confirm decisions that affect registration, eligibility or deadlines.

## Architecture

```mermaid
flowchart TD
    PDFs["PDFs → text extraction and OCR"] --> Index["PostgreSQL + pgvector<br/>Page spans, tables and academic scope"]
    Web["React + TypeScript"] --> API["HTTPS → Nginx → FastAPI"]
    API --> Search["Dense search + BM25<br/>Reciprocal rank fusion and exact course codes"]
    Index --> Search
    Index --> Tables["Complete curriculum tables"]
    Search --> Select["Scope and evidence selection"]
    Tables --> Select
    Select --> Local["Local lookup, clarification or abstention"]
    Select --> Model["Groq · GPT-OSS 20B<br/>Claims with evidence IDs"]
    Model --> Check["Validate references, numbers and identifiers"]
    Check --> Reply["Response with source pages where applicable"]
    Local --> Reply
```

### Engineering decisions

- **Fuse ranks for mixed queries.** Embeddings help match paraphrases. BM25 and exact identifiers distinguish similar course codes. [Reciprocal rank fusion](apps/api/app/retrieval/fusion.py) combines their positions without requiring comparable raw scores.
- **Protect the second part of a question.** Seven passages about the first rule can crowd out its exception. [Evidence selection](apps/api/app/retrieval/sections.py) reserves space for complementary passages within the same budget. On 28 development question parts, reference-page hits rose from **23 to 25**.
- **Read complete tables directly.** A semester list can span multiple chunks. The [curriculum lookup](apps/api/app/retrieval/curriculum.py) checks the filtered index before the top-seven cutoff. The [answer layer](apps/api/app/answering/sections.py) requires all selected rows to fit before returning a list.
- **Separate admission year from curriculum year.** The [catalogue](data/manifest.json) records a curriculum edition even when the PDF does not identify the admission batches it covers. The lookup offers editions found in the filtered tables and asks the student which applies. This also works when only one edition is indexed.
- **Resolve citations on the server.** The model refers to evidence IDs. The server resolves the quoted text and physical PDF pages and checks claims against admitted evidence. These checks can catch invented references while still missing a misread date.
- **Test model size before switching.** On the same 35 development prompts, GPT-OSS 20B gave complete or partial help on 11 and 120B on 8. That [comparison](docs/evaluation.md#compare-model-sizes-under-the-same-pipeline) led to keeping 20B and investigating which evidence reached the model.

## Evaluation

The [frozen V2 run](docs/sections-v2.md#frozen-build) met the criteria on **23 of 30 first attempts**. The developer wrote and reviewed the questions. There has been no independent student trial.

| Measure | Result | Interpretation |
|---|---:|---|
| Complete answers | **15 / 20** | Below the target of 17 |
| Appropriate responses when information was missing | **8 / 10** | Below the target of 9 |
| Factual claims supported by the sources | 50 / 51 | Counts facts the system stated, so omissions are invisible here |
| Quoted spans matching indexed text | 27 / 27 | Checks quotation fidelity |

**One failure explains the gap.** In T13, the model ended a festival on March 30. The cited calendar also listed the festival on March 31 alongside a holiday. The quote matched the source, but the answer dropped a day.

The [curriculum regression suite](apps/api/tests/test_curriculum.py) separately checks all **88 semester tables** across 11 curriculum editions and seven programme variants. Each table has two checks. An explicit edition returns the indexed table, and a batch-only query asks for clarification. These offline checks cover routing and table selection. They came after the frozen evaluation and do not change its score. The demo remains below the release bar for unsupervised student use.

[Evaluation breakdown and model comparison](docs/evaluation.md) · [Questions and criteria](eval/datasets/v2-final/cases.tsv) · [All first responses](eval/reports/v2-final.tsv)

## Deployment

The [live demo](https://ask-iiitdm.centralindia.cloudapp.azure.com/) runs on a single **1 GiB Ubuntu VM in Azure Central India**. Docker Compose runs the React site, FastAPI and PostgreSQL with pgvector. The VM runs retrieval and local lookups. Groq hosts GPT-OSS 20B.

- **Work within the memory limit.** Build the application images off the VM and restore a precomputed index. Check the restored text, page references and 2,322 vectors against the local snapshot before serving traffic.
- **Keep the database private.** Nginx terminates HTTPS and forwards traffic to a loopback port. FastAPI reads the index through a restricted PostgreSQL role. The database has no published port.
- **Protect shared inference capacity.** Nginx throttles submissions per IP. A [persistent rolling budget](apps/api/app/answering/quota.py) reserves requests and tokens before generation. Local lookups still work when the model budget is exhausted.

This setup trades redundancy for cost. The VM uses swap under pressure. Three simultaneous course lookups completed in about 4.1 seconds each in a small test. That test covers light usage only. [Readiness](https://ask-iiitdm.centralindia.cloudapp.azure.com/api/ready) checks the database connection independently of Groq.

[Engineering journal](docs/ENGINEERING_JOURNAL.md) · [Deployment and evaluation history](docs/PROJECT_STATE.md)

## Run locally

### Inspect the results

From the repository root, run the following with Python 3.10 or newer. The script reads the checked-in TSV files using the standard library. It makes no network requests.

```sh
python scripts/summarize_v2.py
```

### Preview the interface

Use Node.js 22.12+ on the 22.x line or Node.js 24.x. The default client uses synthetic practice-room examples, including conflicting sources and an outage. It needs no API key or database.

```sh
npm --prefix apps/web ci
npm --prefix apps/web run dev
```

Open the local URL printed by Vite. To check the interface, run `npm --prefix apps/web test` and `npm --prefix apps/web run typecheck`.

### Run the document-backed beta

The full stack needs PostgreSQL with pgvector, processed documents, cached model assets and local secrets for Groq. The raw PDFs, database and credentials stay outside Git.

1. Follow [local setup and ingestion](docs/local-development.md) and the [beta container requirements](eval/reports/phase11-step1-local-beta.md).
2. With the populated beta database running, follow [V2 startup and readiness checks](docs/sections-v2.md#start-and-stop). The app listens on `127.0.0.1:8090`.
3. Try *“List fourth semester subjects for ECE 2020”*. Expand the cited text to inspect the source. For a clarification, edit the original question to add the missing detail.

## Explore the code

| Area | Starting points |
|---|---|
| Corpus and provenance | [Document manifest](data/manifest.json) · [Dataset audit](docs/dataset-audit.md) · [Preprocessing](docs/preprocessing-report.md) |
| Retrieval and answering | [Hybrid retrieval](apps/api/app/retrieval/advanced.py) · [Section selection](apps/api/app/retrieval/sections.py) · [Claim validation](apps/api/app/answering/validation.py) |
| Application | [FastAPI beta](deploy/beta/app.py) · [React UI](apps/web/src) · [Docker Compose](compose.v2.yml) |
| Verification | [API tests](apps/api/tests) · [Curriculum checks](apps/api/tests/test_curriculum.py) · [Retrieval comparison](eval/reports/v2-final-retrieval.tsv) |
