# Crossport 5.4.1 · handoff and signed close

Material 5.4.1 is archived. [Current signed archive desk](../v55/) R1 has no earlier signed settlement. On R2–R9 the desk receives the east port's previous signed advice and the corresponding books. A browser visit during the current shift reports proposals and declarations. Once the operator hands off the frozen application, the port draws the realised weather, admits voyages and signs the close. The R5 work order also specifies the two balances in each historical entry and gives a separate field as an example for publishing its voyage ledger.

Every English work order ends with dated instructions. The desk retains the same text in its read-only `tickets/day-NN/handoff.md`. The 5.4.1 material, the five independent Terra seats and the median window were fixed before model access. The booking sheets, initial program, partner agreements, scoring 5.2 and fixed port-history decisions share the 5.4 definitions. [Enrollment](../../../rollout/c4/crossport-541-enrollment.json) · [Traffic, physical close and scoring](../v53/) · [Material 5.4 blind trials](../../../rollout/c4/crossport-53.md)

The five blind 5.4.1 programs scored a median of 66.16. All five delivered the four R5 historical balance pairs correctly. Each program still chose the same R5 route at both ports and declined the R7 booking in both. Independent Chromium replay reproduced all 45 signed cutoffs. [Per-seat results, checked handoffs and token usage](../../../rollout/c4/crossport-541.md)

```sh
python -m tasks.c4.preflight /shared/c4/preflight --edition 5.4.1
python -m tasks.c4.codex /shared/c4/terra-01 --edition 5.4.1 --effort medium
python -m tasks.c4.run /shared/c4/deepseek --edition 5.4.1 --model deepseek
python -m tasks.c4.run /shared/c4/qwen --edition 5.4.1 --model qwen
python -m tasks.c4.grade /shared/c4/terra-01 /shared/c4/independent --scoring 5.2
python -m tasks.c4.codex_audit /shared/c4/terra-01 /shared/c4/native-audit.json
python -m tasks.c4.v52.audit /shared/c4/qwen /shared/c4/qwen-inspection
python -m tasks.c4.v5.reference /shared/c4/reference reference --edition 5.4.1
python -m tasks.c4.v5.reference /shared/c4/starter starter --edition 5.4.1
python -m tasks.c4.v52.formats /shared/c4/reference /shared/c4/format-controls
```

Use fresh host directories for each enrollment. The experiment host holds the evaluator, score, alternate port, reference, credentials and full transcripts outside the submitted application. The public trial records identify each program's material and include receipt hashes for independent replay. [5.4 launch environment and interruption recovery](../v54/) · [C4 trial index](../../../rollout/c4/)

The host replay command supports the sequential and compensated float sums used by Python 3.11 and 3.12. It verifies each weather branch from the browser, then reconstructs the weighted arrival score under both conventions if the signed receipt differs. A replay qualifies only if both numeric encodings follow from those same voyages and the complete receipt reproduces its signed hash. The review directory retains the native calculation in `day-N-native.json` and records both numbers and hashes in `roundoff-N.json`.

For an already published campaign, the host also recomputes all seven group totals using one summation convention across the same eighteen signed port closes. A difference in decimal serialization is recorded in `aggregate-roundoff.json`. The source, browser output, per-weather points, admissions, balances and original grade remain independently checkable.
