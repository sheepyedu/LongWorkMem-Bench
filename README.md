# LongWorkMem-Bench

LongWorkMem-Bench evaluates whether agents carry decisions, constraints and unfinished work across a long session. Each task advances one business day, shift or turn at a time. The host scores the files delivered at each deadline, the transactions actually accepted and the state left for the next shift.

| Domain | Task | What the agent must carry forward |
|---|---|---|
| Work | [W1 · Procurement close and payroll](tasks/w1/) | Preserve the June close, reconcile later corrections and apply dated approvals to payroll, mail and reserves across nine shifts. |
| Work | [W2 · Tender clarifications and bidder rights](tasks/w2/) | Carry service history and dated disclosure rights from circulation to bid opening, corrections and capacity-constrained awards over eight shifts. |
| Work | [W4 · Four-station service commitments](tasks/w4/) | Reconstruct historical entitlements from contracts and execute dispatch and settlement at the correct counters over twelve days. |
| Code | [C1 · Ticket-hour settlement](tasks/c1/) | Maintain one settlement program across seven shifts and two handovers. Reconcile late events while preserving earlier signed results. |
| Code | [C2 · Customer identity migration and delivery recovery](tasks/c2/) | Preserve booking identity through a cutover, apply a partial withdrawal and resume notification delivery across ten shifts. |
| Code | [C3 · Wind forecast operations desk](tasks/c3/) | Extend a scikit-learn forecasting service while preserving client contracts, dated routing policy and two accepted model releases over ten shifts. |
| Simulation | [S1 · District equipment league](tasks/s1/) | Track ten districts over eighty turns. A new session takes over at turn 41 with the agent's written handover. |
| Simulation | [S4 · Capital project at a Catan table](tasks/s4/) | Honor an amended order, maintain reserves and build during the authorized window across forty turns. |
| Simulation | [S5 · Guandan partnership league](tasks/s5/) | Play 24 regular deals and 14 independent review endings with a fixed partner and evolving opponents. |

All published tasks use English participant instructions, materials and tools.

## Run a task

Use Python 3.12 and Docker. Start from the task README above for the image, dependencies, supported harnesses and launch command. W1 also uses LibreOffice Calc. Keep provider credentials on the host. The public configuration has no model-request cap.

Each rollout has its own directory. The index links to completed English runs, their scores and replay instructions. [Rollouts](rollout/) · [Public protocol](docs/protocol.md)

## Design new tasks

Freeze evidence at the deadline and verify that an early decision changes a later business outcome. Report task scores alongside input, cached input, output and observed context compactions. A single successful run cannot establish stability or distinguish task skill from memory management. [Task catalogue](docs/design/session-candidates.md) · [Work task design](docs/work-task-design.md) · [Work authoring skill](.agent/skills/work-bench/SKILL.md) · [Code authoring skill](.agent/skills/code-bench/SKILL.md) · [Simulation authoring skill](.agent/skills/situation-bench/SKILL.md)
