# Phase 7C.3 · Hosted pilot preflight stopped

The developer authorized the exact Phase 7C.2 pilot subject to successful checks and reported mentor approval. **The pilot stopped before dispatch. Zero hosted generation requests were sent.** The execution approval review rejected the command before the process started because the proposed quota attestation used configured limits and observed activity as if they were verified live remaining balances. No runner approval record or exclusive hosted attempt ledger was created.

## Verified preflight

The pinned plan SHA-256 matched `c592fa150436ee32a248e2e26b4c2094ae92da50c87bf27bb908892ad5fa73d1`. The runner verified its comparison receipt `663148b4b5a4a5deb7da43266ae403ef14727724ede0beb63484675a875d72b5`, predecessor receipt `f49de19366ef7601609aaea3c2422ab4c27a5622aca2cdfc427c10f9ff6e2dc1`, 12 exact payload hashes and eight local guard outcomes offline. The fixed model, 1,024-token completion cap and 65-second gap remain pinned. [Exact plan](../configs/phase7c2-hosted-pilot.json)

| Check | Result |
|---|---|
| Organization billing tier | The authenticated Groq Console showed Free as the current plan. |
| Organization limits | GPT-OSS-20B displayed 10 RPM, 100 RPD, 8,000 TPM and 200,000 TPD. The sole visible project had no custom rate limits. |
| Recent usage | The latest visible project request log was from December 17. Organization usage can lag by up to 15 minutes. |
| Required current balances | At least 12 remaining daily requests, 64,422 remaining daily tokens and 6,730 available tokens per minute. Exact remaining balances were unverified. |
| Approval expiry | No expiry was bound to a valid execution record. The rejected process did not create one. |
| Workstation resources | Approximately 41.7 GB free on the workspace drive and 5.4 GB available RAM. |
| Provider connectivity | The default shell could not resolve the endpoint. A separately approved network check completed a hostname-verified TLS 1.3 handshake to `api.groq.com` without sending HTTP. |

The default local credential check returned `free_tier_unverified`. The Console established billing tier but did not establish the three remaining balances required by the plan. Groq distinguishes organization limits from remaining request and minute-token values in API response headers. A generation request to obtain those headers would consume a hosted request before the preflight gate. No such probe was sent. [Groq rate limits and response headers](https://console.groq.com/docs/rate-limits) · [Groq billing and usage guidance](https://console.groq.com/docs/billing-faqs)

## Outcomes and artifacts

| Outcome | Count |
|---|---:|
| Approved D/F pairs planned | 6 |
| Hosted requests attempted | 0 of 12 |
| Completed hosted pairs | 0 of 6 |
| Provider failures | 0 |
| Answer validation failures | 0 |
| Hosted abstentions | 0 |
| Local no-call probes reproduced | 8 of 8 |

DD02, DS02, DE01, DN04, DS01 and DN03 are marked unattempted in both arms. The comparison stores their two verified local estimates and leaves provider usage, estimate deltas, latency, schema compliance and rendered answers null. There are no token-calibration samples. Correctness, completeness, claim grounding, citation support and readability remain unscored.

The local probes reproduce the D/F coverage outcomes for DL01 and DL03, the DL02 conflict and DN09 abstention. The source-linked packet contains exact admitted passages, page and character offsets, document scope, and the local guard outputs, including the two exact NSS excerpts in the compact DL02 trace. These are local decisions. All hosted-answer and human-judgment fields are empty.

| Ignored local artifact | Contents | SHA-256 |
|---|---|---|
| `data/processed/phase7c3-preflight.json` | Pre-dispatch stop, verified receipts, observed limits and outstanding quota and expiry checks | `1030f04ea3b036c075e163d0d7180878d68010ab72876483617686d3af7a78d5` |
| `data/processed/phase7c3-response-comparison.json` | Six unattempted D/F pairs, verified local estimates and zero-sample token calibration | `a53049bbf1dbfae2a7e384de8aef33aa6f7bd7df50f3a10e43307334d593da59` |
| `data/processed/phase7c3-semantic-review.json` | Planned cases, exact frozen source spans, eight local guard traces and blank review fields | `8fbc9fb423e273585fa3ae21dbe802f94e62cd4586b83d3664fbf05916a6c427` |

The pilot runner now records returned quota headers and UTC attempt times, and checks remaining request and token coverage for pending calls before continuing. The no-retry policy and exact payloads remain intact. The full offline suite passed **279 tests with 12 opt-in skips** and one dependency deprecation warning. Holdout handling stayed at the opaque receipt check. Production defaults, schemas, ranking inputs and provisional labels are unchanged. No commit was made.

## Next step

Obtain authoritative current organization balances for the configured key's GPT-OSS-20B workload, including daily requests, daily tokens and minute-token headroom, and bind a valid UTC expiry to the existing plan approval mechanism. The same 12-request plan can be reconsidered after those checks succeed. Keep credentials outside the handoff. Any larger evaluation still requires separate mentor review.
