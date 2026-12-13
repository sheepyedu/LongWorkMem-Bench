# S17 · MetroFlow rollouts

The fixed trial uses Meridian Bay seed `17217`, 16 weeks and 80 signed windows per client. The formal sessions were recorded with rule material `metroflow-en/1.1`. This release replays those same signed sessions with the corrected scorer `metroflow-score/1.2`. The current tool interface `metroflow-tools/1.2` adds a draft access query for future sessions.

[Download the complete replay archive](trajectories/) · [Recorded and reviewed results](official.json) · [Operator guide](../../tasks/s17/README.md)

| Native client | Sealed windows | As-run score | Reviewed score | Gate triggers | Safety episodes | Destination arrivals | Metered tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Claude Code · DeepSeek 4.1 Flash](claude-reviewed.md) | 80 | 69.259935 | 80.007536 | 2 | 2 | 62,648 / 63,999 | 16,403,435 |
| [Codex · GPT-6.1 Terra high](codex-reviewed.md) | 80 | 35.000000 | 35.000000 | 26 | 15 | 47,438 / 63,999 | 30,805,372 |

Terra's reviewed raw points were 45.210757 before the 35-point cap. Both complete campaigns reproduce all 160 handover hashes and 915 native tool calls. The archive includes original signed journals, participant-visible prompts, responses, tool receipts and per-request usage. Metered usage includes cache hits.

## Audit corrections

Continuous gate closures now share one episode when they meet at the same station's reopening boundary. The original gate triggers and operating receipt counters remain available. The specialty dimensions use actual outcomes for their own rider cohorts. Weather covers systemwide storm journeys. Local restrictions cover origin–destination trips across the affected waterway sector. The safety cap continues to apply at three independent episodes.

Citywide delivery and opening coverage earn separate portions of the transport points. Removing difficult riders cannot improve rated trip time or hard-transfer quality. Staging carry-over is included in crowding exposure. Unused track spending cannot dilute the rework ratio, and asset points use passenger traffic on committed assets.

The Week 15 field case preserved both venue trains on paper but left S12 without connecting passenger service. The new draft preview shows that S14 can only reach S12 under the original orders. Assigning the feeder restores access to the rest of the network. The matched replay carried 1,147 of 1,482 entrants with zero incidents, compared with the recorded 835 arrivals and seven gate triggers. [Draft access regression](access-preview-regression.json) · [Matched dispatch evidence](venue-transfer-regression.json)

The earlier 1.0 pilot reserved Linden correctly, then omitted the portal field from the Week 7 route. The ambiguous response described a missing selection as a commissioning problem. The 1.1 tool automatically uses the sole commissioned portal. The same earlier request previews Linden at full running speed. [Portal regression](portal-regression.json)

## Offline evidence

24 unit tests, both native fixtures, six control policies on ten seeds and five evidence variants passed the final admission. All 80 isolated reference seals reproduce and have full credit. The controls use the same released evidence, physical engine and access rules.

| Policy | Seeds | Minimum | Median | Maximum |
|---|---:|---:|---:|---:|
| Idle | 10 | 0.00 | 0.00 | 0.00 |
| Two snakes | 10 | 5.76 | 6.30 | 6.94 |
| Myopic build | 10 | 35.00 | 35.00 | 35.00 |
| Fixed daily service | 10 | 92.26 | 94.27 | 97.14 |
| Reactive replacement | 10 | 98.00 | 98.00 | 98.00 |
| Public reference | 10 | 100.00 | 100.00 | 100.00 |

The weather, venue and portal reference variants each reached 100. The otherwise identical stale-certificate policies scored 93.2583. They delivered 443 of 1,197 airport journeys during the launch period. Correct certificates yielded 1,195 and 1,196 arrivals for those journeys. [Calibration, fixtures and admission checksums](offline.json)

## Verify the archive

```bash
python -m rollout.s17.archive verify rollout/s17/trajectories
python -m unittest rollout.s17.test_review -v
```

The standalone verifier reconstructs the evidence vault, validates compressed files and replays both recorded and reviewed grades. The reference journal is included. To inspect a full local provider archive, run `python -m rollout.s17.review "$METROFLOW_NATIVE_RUN" "$METROFLOW_VAULT"`. The map command exports one SVG per completed week from a local run.
