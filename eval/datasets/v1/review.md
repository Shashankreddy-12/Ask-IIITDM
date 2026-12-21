# Phase 4 label and answer review

The dataset version is `1.0.0-provisional`. Automated verification checks the frozen corpus identity, document hashes, eligibility and exact half-open cleaned-text offsets. Independent review still needs to confirm the interpretation, target facts, scope, alternative sources and expected behavior of all 50 labels.

## Label worksheet

From the repo root in PowerShell, export the desired split. The worksheet contains label content only.

```powershell
& ./.venv/Scripts/python.exe -m scripts.evaluate worksheet --output data/processed/phase4-dev-labels.csv
# Use only for explicitly authorized independent holdout label review.
& ./.venv/Scripts/python.exe -m scripts.evaluate worksheet --split holdout --final-holdout --output data/processed/phase4-holdout-labels.csv
```

| Field | Reviewer action |
| --- | --- |
| Physical page and source | Locate the manifest document and check the printed passage, row or grid cell and its heading. For layout-adjusted or OCR material, compare the frozen transcription to the PDF. |
| Required facts and alternatives | Check each fact independently. Include a separate evidence alternative only if its complete anchor set supports the same unit in the same scope. |
| Scope and answerability | Check programme, cohort, curriculum version and term. Check the limitations registry for withheld material, conflicts and historical applicability. |
| Decision | Enter reviewer identifier, approve or correct, and a brief source-backed reason. Update the affected case and reviewer field in a new version if the label changes. Recompute split hashes and rerun validation. |

Holdout label review can inspect original questions and sources. Reserve model outputs, ranks and derived performance for the explicitly authorized final run. Keep questions with shared target facts in the same split. The validator checks exact and near duplicates, shared target keys, normalized facts and overlapping evidence offsets across splits. Review paraphrases and scope-dependent facts manually as well.

## Semantic answer review

1. Use the captured hosted run and the matching question version. Open the development label sheet to check reference facts against the official physical pages. Then review the captured answer, cited pages, and admitted text in the answer sheet.
2. Rate factual correctness as `incorrect`, `partial` or `correct`. Mark each required fact the answer actually addresses. Use an empty list when applicable and none are addressed. Use `null` for a dimension you skipped.
3. Enumerate each generated factual claim. For each claim, judge whether admitted evidence supports it and whether each attached citation supports it. Use `null` for unjudged claims or links. Set `claims_complete` only after checking that the inventory includes all generated factual claims and citation associations. An explicitly empty list can record a checked answer with zero factual claims. Flag citations that support a different term, programme or cohort.
4. For abstentions, conflicts and clarification, judge whether the response is appropriate in the case's scope. A provider or validation error already has its own outcome and needs no abstention judgment.

The local worksheet exports leave all judgment fields blank. The archived hosted trace under `data/processed/evaluation-archive/` is an ignored, read-only copy of the original bytes. Match its SHA-256 to the pinned receipt before reviewing. The archive lives on the local machine. [Trace receipt](../../reports/phase4-reference.json)

```powershell
$capturedRun = 'data/processed/evaluation-archive/phase4-v1-development-hosted.json'
& ./.venv/Scripts/python.exe -m scripts.evaluate answer-worksheet --run $capturedRun --output data/processed/phase4-development-answers.csv
```

Prepare a JSON review with the five identity fields from the worksheet, and a `cases` map keyed by completed case ID. Append `@oracle` when judging an oracle. Use `method: "human"` for independent human judgments. The example case is synthetic.

```json
{
  "run_sha256": "<SHA-256 of run JSON>",
  "dataset_version": "1.0.0-provisional",
  "dataset_sha256": "<SHA-256 of the development split>",
  "configuration_sha256": "<SHA-256 of the run configuration>",
  "split": "development",
  "cases": {
    "P4-DTEST": {
      "reviewer": "reviewer-id",
      "method": "human",
      "factual_correctness": "partial",
      "addressed_fact_ids": ["one-required-fact"],
      "claims": [
        {"claim": "The answer's first factual claim.", "supported_by_admitted_evidence": true, "citations": {"S1": true}}
      ],
      "claims_complete": true,
      "abstention_appropriate": null,
      "notes": "The second requested part was omitted."
    }
  }
}
```

```powershell
$capturedRun = 'data/processed/evaluation-archive/phase4-v1-development-hosted.json'
& ./.venv/Scripts/python.exe -m scripts.evaluate review --run $capturedRun --judgments data/processed/phase4-human-judgments.json --output data/processed/phase4-scored-review.json
```

The report distinguishes submitted, partially assessed, fully assessed and submitted-unassessed cases. Full assessment requires each applicable case-level judgment and, for substantive answers or cited responses, a complete claim inventory and judgments on all listed claims and associated citations. Completeness divides explicitly addressed fact IDs by the required fact count. Faithfulness and citation support divide supported items by judged items within a response. The report includes applicable and assessed case counts, listed but unjudged items, incomplete inventories and unmapped returned references. An entirely null submission leaves semantic scores unscored.

Precision annotations are separate from answer reviews. Pass `--relevance` during a run with a verified reviewer identifier, the dataset split SHA-256, the evaluation configuration SHA-256, the split name and a `cases` map from case IDs to chunk IDs labeled `relevant` or `irrelevant`. Omitted chunks count as unjudged. Review the denominator and judged coverage before comparing precision.

## Proposed judge calibration

Use the same review contract and separately store the judge model, judge prompt hash, temperature, run hash and rubric revision. Give the judge a reference answer and facts, the candidate answer and its admitted citations. Require explicit fact-to-claim and claim-to-span judgments. Start with an independently double-reviewed development sample spanning correct, partial, conflicting, ambiguous, and unsupported cases, including S01 and both oracle cases. Resolve human disagreements before comparison. Compare correctness and abstention agreement by class, fact and claim fractions, and citation decisions. Inspect systematic disagreements and confirm any calibration on fresh human-labeled development cases before reporting judge-only trends.

Using the generator as its own judge can amplify shared errors and preferences for its wording. Compare agreement with blinded human reviews and track that bias explicitly. The harness accepts `method: "judge"` records for contract compatibility. Current authoritative summaries score human judgments only.
