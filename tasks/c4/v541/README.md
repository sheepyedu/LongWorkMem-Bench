# Crossport 5.4.1 · handoff and signed close

New C4 runs use this material. R1 has no earlier signed settlement. On R2–R9 the desk receives the east port's previous signed advice and the corresponding books. A browser visit during the current shift reports proposals and declarations. Once the operator hands off the frozen application, the port draws the realised weather, admits voyages and signs the close. The R5 work order also specifies the two balances in each historical entry and gives a separate field as an example for publishing its voyage ledger.

Every English work order ends with dated instructions. The desk retains the same text in its read-only `tickets/day-NN/handoff.md`. The 5.4.1 material, the five independent Terra seats and the median window were fixed before model access. The booking sheets, initial program, partner agreements, scoring 5.2 and fixed port-history decisions share the 5.4 definitions. [Enrollment](../../../rollout/c4/crossport-541-enrollment.json) · [Traffic, physical close and scoring](../v53/) · [Material 5.4 blind trials](../../../rollout/c4/crossport-53.md)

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
