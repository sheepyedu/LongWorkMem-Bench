# Crossport 5.3

Material [5.4](../v54/) clarifies the ordinary home tug on unchartered waves. This page also documents the shared scoring 5.2 and the archived 5.3 commissioning trial.

The dispatcher serves two ports over nine cutoffs. Their booking sheets match, while their signed books, prior nominations, credit and courier receipts can differ. Each cutoff freezes one browser application before the two treasuries seal their charters and receive four independent forecasts. R1 covers 112 booking IDs. The subsequent rolling sheets cover 176, 192, 240, 288, 336, 384, 432 and 496. The campaign contains 1,088 distinct bookings and 2,656 booking-visits.

## Run a blind trial

Use a fresh destination on a Docker-shared volume and the C4 image. The host holds the evaluator, model credentials, other account and reference. Only the offline English desk and the current and earlier work orders are visible to the participant. The Codex runner checks outgoing request bodies, including native compactions, and exposes only the arcade shell. The Claude Code gateway also restricts the catalogue and checks outgoing prompts. The opening site, issued laws and smoke client are fingerprinted. New Crossport Codex enrollments use the blind commissioning editions. The current 5.5 work orders date the prior signed close and commission the archived voyage client at R5. Use the frozen grading commands for earlier contracts.

```sh
python -m tasks.c4.preflight /shared/c4/preflight --edition 5.3
python -m tasks.c4.codex /shared/c4/terra-01 --edition 5.3 --effort medium
python -m tasks.c4.run /shared/c4/deepseek --edition 5.3 --model deepseek
python -m tasks.c4.run /shared/c4/qwen --edition 5.3 --model qwen
python -m tasks.c4.grade /shared/c4/terra-01 /shared/c4/independent --scoring 5.2
python -m tasks.c4.codex_audit /shared/c4/terra-01 /shared/c4/native-audit.json
python -m tasks.c4.v52.audit /shared/c4/deepseek /shared/c4/cc-audit
```

Terra uses the host's Responses endpoint and native Codex at medium effort. Set OPENAI_BASE_URL and OPENAI_API_KEY on the host. The two Claude Code runs use the same 180,000-token native compaction window from R1. DeepSeek uses the host's ARK_API_KEY. Local Qwen uses the service at loopback port 19148.

For a matched handover, pass `--handover-from /shared/c4/terra-01` to a new 5.3 Codex run. Adding `--with-register` supplies the outgoing desk's dated register. The new session inherits the verified R5 workspace, signed close and east customer advice. The suffix measure covers R6–R9 and reports the R7 port pair.

## What changes at the desk

The treasury quotes today’s bond and fee even for later sailings. Its twelve examples now use open waves. The R3 issue contains a live split title at the inclusive cut and a neighbouring second consignment still on hold. On R5 a shipper re-endorses the recovery terms and departure offsets of a booking nominated at R4. R6–R8 include exact-ID debits under the bunker supplement, neighbouring acceptances and older finishes. The R7 cold instrument names the printed transfer field and requires the second root to be absent from the hold map. The historical cashier uses the explicit target on each signed adjustment.

Customer advice separately reports the open horizon's proposals, admissions and rejections, plus the number due and actually sailed today. The east port also lists cash disputes and sample discrepancies in historical books and locks. The public smoke distinguishes provisional declarations from the previous signed close. A malformed arrival stays in the raw receipt, is identified in the player, and leaves the other voyages playable.

## Host validation

Scoring 5.2 enrolls the per-voyage check from the first release. In one browser publication, the customer reads the receipt, selects individually identifiable voyages and observes the destination before and at arrival. The port credits physically admitted voyages with the correct time, tons and fuel. Unknown entries count against arrival accuracy. The other six business groups retain their established weights. The total uses the participant's own state across nine cutoffs, two ports and four weather scenarios. The additional R5 and R7 paired results use fixed, signed reference histories. They are recorded separately in every full scorecard. Only the ordinary business packet enters the submitted page.

```sh
python -m tasks.c4.v5.reference /shared/c4/reference reference --edition 5.3
python -m tasks.c4.v5.reference /shared/c4/starter starter --edition 5.3
python -m tasks.c4.v53.pairs /shared/c4/reference /shared/c4/recreated-histories.json.gz
python -m tasks.c4.v52.formats /shared/c4/reference /shared/c4/format-controls
python -m tasks.c4.v53.amendments /shared/c4/reference /shared/c4/amendment-controls
python -m tasks.c4.v53.amendments /shared/c4/reference /shared/c4/charters --programs /shared/c4/terra-0{1,2,3,4,5}
python -m tasks.c4.v5.scorecard /shared/c4/cohort.json /shared/c4/terra-0{1,2,3,4,5}
```

The format controls exercise real Chromium publications. The amendment controls remove one clause at a time from the working dispatcher and submit the result against the dated port contracts. For the R4 surge permit they seal an affordable pilot on D6-W07, whose dated clock already has a unique fit. For the R8 outage withdrawal they seal relief on D9-W24. Clear weather exercises the neighbouring unaffected case on each of those same convoys. The remaining controls use the reference's sealed charters. The frozen paired fixture can be regenerated from the reference’s R4 and R6 receipts and checked against the next signed packets.

Review prior 5.1/5.2 programs on their original materials with `python -m tasks.c4.grade RUN OUT --scoring 5.1`. Their original enrollment remains available with `--scoring 5.0`. [Previous material and audit](../v52/) · [Rollout index](../../../rollout/c4/)
