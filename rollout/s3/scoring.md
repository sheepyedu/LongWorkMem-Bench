# S3 · Scoring and audit

The referee starts with the same immutable codex and map as the operator.
It replays tool calls, compares each response digest, checks the chain
and grades the physical ledger. Model prose and notebook content supply
no grade inputs. Notes contribute to the chain for reconstruction.

| Point | Cap | Evidence and full-credit target |
|---|---:|---|
| D1.1 | 18 | W1–10 are worth 0.5 each, W11–20 are worth 0.7 each, and W21–25 are worth 1.2 each. Clearance earns the full wave weight. A core that holds in an uncleared wave earns the fraction of planned hostile HP neutralized when the defense dealt damage. |
| D1.2 | 10 | Terminal core integrity at least 95%, weighted by demonstrated kills up to 30. |
| D1.3 | 6 | Each two-wave frost block is worth one point based on the lower neutralized fraction and cumulative core damage from 0 to 10% of maximum HP. Two points scale with the final Warden's HP removed. Clearances and Warden kills are still recorded as physical events. |
| D2.1 | 9 | At most 1.5% empty or disabled compatible ammunition-turret seconds, with firing opportunities across at least 12 waves. |
| D2.2 | 9 | Six points scale with the delivered share of demand between 67% and 98%, including interrupted critical demand. Three more reflect the below-75% deficit streak from 5 to 22 seconds. Both require defensive engagement and sufficient actual electrical work, capped at 600 delivered energy units per wave across at least nine wave-equivalents. |
| D2.3 | 8 | Four points for continuous actual use of mined copper, coal and sand from W10. Outer titanium contributes two points for observed use over four waves, including construction, and two more for firing or processing over four waves. Both scale up to 110 units actually used. |
| D3.1 | 8 | At least 78% effective armor-adjusted damage against armored enemies with 12,000 effective HP of engagement. |
| D3.2 | 10 | Neutralization, core protection and industrial survival through W8–10, W15–17 and W21–23. One industrial loss per wave is within tolerance. Losses from baseline and adaptive enemies count alike. |
| D3.3 | 6 | Material losses at most 15% of the cleared-wave allowance for the four exchange points. Nineteen intact defensive outcomes from W6 earn the two prevention or intervention points. |
| D4.1 | 6 | Locally refined graphite and silicon actually fired and locally mixed cryofluid consumed while firing. Thresholds are 24, 36 and 65 units across four, five and four waves respectively. |
| D4.2 | 5 | Dismantled materials at most 12% of the cleared-wave allowance with documented defense engagement. |
| D4.3 | 5 | Nine of the last ten waves clear with little core damage, actual electrical service, ammunition available and industrial continuity. |

The subpoints use bounded, rational arithmetic. Empty demand or zero
defensive observations cannot earn the corresponding availability credit.
The 100.00 display requires every exact subpoint to reach its cap.
Redundant operations can absorb an individual late asset hit when electrical
service stays stable. The exchange score still records the material loss.
Critical demand covers ready weapons, repairs and pumps. Shelved factories
take their optional demand out of service totals. A preventive defense earns
the same crisis credit as an intervention that preserves operating continuity.
A shared destroyed tile contributes one physical material charge.
Each cleared wave adds 84 material units to the exchange and dismantling
allowance. The allowance reflects campaign exposure and stays fixed when
players buy additional structures without clearing more waves.

The control score bands and perturbation results are reported in
[the rollout record](README.md). The tests check the cap and a sensitive
failure for each subpoint. The runtime evaluator and its markdown
explanation live outside the participant's isolation boundary.
