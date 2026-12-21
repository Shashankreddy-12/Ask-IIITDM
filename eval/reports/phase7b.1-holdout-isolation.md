# Phase 7B.1 · Holdout-isolation incident and remediation

## Observed access

During the initial broad Phase 7A regression, three legacy tests parsed the actual holdout labels into the pytest process. The issue is recorded in the Phase 7A execution report. The run did not perform holdout retrieval, generation or semantic scoring. Parsing was still a breach of the requested opaque-hash-only boundary. The available evidence establishes in-process access. It does not establish whether the contents were copied or exposed elsewhere. This investigation used the recorded test outcome and legacy source paths without reopening the label contents. [Phase 7A verification record](phase7a-semantic-baseline.md#technical-verification-and-reproduction)

| Legacy path | How parsing happened | Remediation |
| --- | --- | --- |
| `test_dataset_artifact_pins_and_split_gate` | It called the full dataset reader on the repository dataset for counts and gate behavior. | The actual repository dataset is checked by the development-only reader. A synthetic development/holdout pair exercises split selection, explicit access and independent approval. |
| `test_cli_rejects_holdout_before_opening_runtime` | The old CLI parsed the whole dataset before it rejected the explicit holdout run at the approval gate. | The same rejection and pre-runtime check use the synthetic split. The default CLI rejects holdout commands without explicit access before choosing the full reader. |
| `test_saved_review_checks_exact_trace_and_all_binding_fields` | It called the full reader to build a review fixture around one development case. | It builds its receipt and mutation fixtures entirely from the synthetic split. Original-receipt protection and all judgment-binding rejection checks are retained. |

## Development boundary

Ordinary runs, worksheets, validation and saved-answer reviews call `read_development`. That path verifies both normalized file hashes and parses only the pinned development split. The CLI requires an explicit `--final-holdout` flag before it can read holdout labels. For saved-run commands, that flag opens the full reader only when the supplied archive declares the holdout split. Actual holdout evaluation still requires independently approved labels. The explicit holdout worksheet remains available for a future authorized label review. Development validation now reports the development split.

The regression suite uses a parser spy for the ordinary CLI and a synthetic, deliberately unparseable holdout file with a matching digest. The digest-mismatch test also uses synthetic bytes. These checks exercise the parser boundary without treating a passing checksum as permission to decode the holdout. [CLI routing](../../scripts/evaluate.py) · [Split, receipt and CLI tests](../../apps/api/tests/test_evaluation.py) · [Opaque fixture](../../apps/api/tests/test_semantic_review_packet.py)

The change is in the development CLI. The historical Phase 5 plan pins that file's prior bytes. Use the approved Phase 6 checkout `ab3e3affaaab65d5060c213c4334f00413704901` for a historical reproduction that needs the unchanged Phase 5 source seal. Phase 7B.1 verifies the saved development captures by receipt and does not rewrite the historical plan or archive.
