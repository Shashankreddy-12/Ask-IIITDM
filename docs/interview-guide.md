# Ask-IIITDM | Interview guide

## Resume entry

**Ask-IIITDM · Academic policy assistant** — Python, FastAPI, PostgreSQL/pgvector, BM25, React, Docker, Groq

- Built a local retrieval-augmented assistant over 24 academic PDFs (581 pages), combining vector and BM25 search through reciprocal rank fusion with exact course-code matching.
- Implemented passage-level citations, source and number checks, and local lookups for structured tables. Compared GPT-OSS 20B and 120B on 35 matched prompts and reviewed all 30 first responses on a separate developer-written benchmark.
- Increased reference-page coverage from 23/28 to 25/28 on a fixed offline set by reserving room for complementary evidence within a seven-passage context.

**How reliable is it?** On my [developer-led V2 evaluation](../eval/reports/v2-final.tsv), 15 of 20 answerable questions were complete and 8 of 10 boundary cases met their criteria. All 27 quotes matched the index, yet the model ended a festival a day early because the last calendar row also listed a holiday. I kept the release local because I had set a minimum of 17 complete answers. One provider format failure also reached the user as a missing-evidence message. I track delivery failures separately from retrieval errors. The newer curriculum lookup passed 88 scoped semester-list checks offline.

Use the local beta designation until a public host has been verified. Do not claim student adoption, production uptime or a percentage improvement on unseen users.

## A 45-second walkthrough

A student can ask about the same course under different curricula and get different answers. I built a system that keeps the programme, term and source page attached to each passage. I combine dense retrieval for paraphrases with lexical search for exact wording and course codes. The model points to evidence IDs and the server resolves them to source text. I also use deterministic lookups where the source has an unambiguous structure. In testing, I found that a quoted passage could be genuine but incomplete. For instance, the first exam visible in one retrieved passage was weeks into a calendar table. That led me to verify date boundaries against the full page.

## Questions worth rehearsing

**Why combine retrieval methods?** A semester code or course identifier can differ by one character. Similarity helps with natural language, but lexical matching helps retain that exact distinction. Reciprocal rank fusion adds contributions of 1 / (60 + rank) for each list containing the chunk. It needs no shared relevance scale. I would measure evidence admission and final answer completeness separately. Earlier experiments did not show a universal retrieval gain.

**Why keep 20B?** In the [35-prompt comparison](evaluation.md#compare-model-sizes-under-the-same-pipeline), the two models shared the pipeline. The smaller model gave complete or partial help on 11 prompts versus 8 for the larger one. That small sample justified keeping 20B during diagnosis. It cannot establish that 20B is generally better.

**What does citation validation guarantee?** An admitted passage exists, references resolve, and specific values can be checked against text. This cannot establish that the model preserved an exception, interpreted a table correctly or answered every part. Those require separate review.

**How do you avoid tuning to the exam?** Freeze source and implementation hashes, collect first responses with the answer key withheld and report failed calls. After reviewing the errors, use those prompts for regression only. Evaluate the next candidate on new questions before claiming generalization.

**What would you change for real users?** Start with a supervised pilot, inspect questions students abandon, and track unsupported decisions separately from correct abstentions. Verify quotas, outage behavior, HTTPS, logging and rollback before public access.

[Architecture](../README.md#architecture) · [Evaluation protocol](evaluation.md) · [Engineering journal](ENGINEERING_JOURNAL.md)
