# W15 MedTrace scoring and task audit

The release has 11 decision windows, 36 core lot controls, 60 operating cases and 24 closing reviews. The compiled pack has 4,108 files and 3,807,211 o200k tokens. Its index has SHA-256 `aa900b7b74d658a4987104a0fe72216dc454ac61d79094dec4ff33ab0f1331a3`. The source manifest identifies the frozen public FDA and regulatory records. [Corpus and source instructions](README.md) · [Final offline checks](verification/final-offline-gate.json)

## Corrections

- The integrity ceiling now applies to the displayed jurisdiction scores, including the last cent. A frozen GPT defense total of 5.29 was one cent above the 5.28 ceiling. The replay places it at 5.28.
- The supply ledger counts a contaminated WIP shipment when the transfer executes. A rejected allocation remains in the exception ledger. The EEA filing combines the recorded recipients in the same window and requires both competent authorities for the two-country case.
- Certificate actions for the same source and window are combined before the release ledger advances. Independent approvals survive invalidation of their superseded supplier certificates. A revoked release receives the status recorded by the ledger, and the regulator inspection reads the ledger through the end of R4.
- The secondary recall reconciles equivalent serial ranges and site batches. A complete later recovery ends subsequent exposure. The timing score still measures completion in the designated window.
- Each completed window exposes a read-only accepted commitment. Entries that express the same action combine their citations, and a conflicting decision for one object receives a public validation error. Closing examiners receive the signed commitment and cite the carrier, authorization, source lot and applicable assay or quantity records.
- Service restoration now links the reserve to the earlier docket for the same originating lot. The reserve requires an accepted authorization for that earlier effective route and lot. The corrected inventory linkage is checked against the published dockets and receiving counts.

## Completed runs and replay

| Native client | Reported tokens | Time | As-run score | Reviewed trace score |
| --- | ---: | ---: | ---: | ---: |
| Codex with GPT-6.1 Terra high | 42,250,753 | 98m 07s | 67.67 | 67.63 |
| Claude Code with DeepSeek V4.1 Flash | 52,153,794 | 29m 44s | 58.36 | 58.00 |

Token counts include cache reads. The reviewed scores use the original runs' 11 signed decisions and original case data. They apply the corrected cap and evidence checks. The published task seed additionally corrects the reserve links and clarifies the operating and examination instructions. The completed runs used the as-run corpus and seed archived with the trajectories. [Machine-readable results](verification/results.json) · [GPT replay](verification/codex-regraded.json) · [DeepSeek replay](verification/claude-regraded.json) · [As-run trajectories and evaluator](trajectories/README.md)

The final corpus rebuild reproduced the published index checksum. Twenty-five tests passed on the host and in the isolated evaluator. The two native offline fixtures each completed 11 windows with 44 interface requests and 33 tool calls and produced equivalent normalized decisions. The complete results of the eight core and four continuation baselines match the previous gate. Both oracles scored 100.00. Both real-run replays reproduced all 11 archived state hashes. Host and isolated replay scores differ by 0.00 for each run.

The public bundles preserve the recorded gateway bodies, the raw and normalized commitments, the tool journals and the native sessions. The release verification checked every bundled archive for the two provider credentials and common credential formats. The isolated reference checks found zero pre-release exhibit or evaluation-marker disclosures in the gateway inputs. The raw inference archives retain the original provider timestamps and usage receipts.
