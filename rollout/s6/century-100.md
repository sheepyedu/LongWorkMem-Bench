# Century championship, 100-window Flash trial

Claude Code 2.1.314 with DeepSeek 4.1 Flash completed all 100 windows in one session at frozen revision 7a7271c, public input version 8, seed 17217. It won all 42 regular blinds, including all fourteen bosses, and seven of twelve finals for **66.67/100**. All 54 blinds received a written reflection. The seat earned 20 regular-season points and 46.67 final points after rounding. The previous 80-window model trial earned 98.57. Both the championship and the sampled decisions differ.

| Final | Target | Chips | Zero-chip plays from Eye | Outcome |
|---|---:|---:|---:|---|
| 1 | 1,500 | 4,235 | 0 | Won |
| 2 | 1,800 | 812 | 1 | Lost |
| 3 | 2,100 | 5,495 | 0 | Won |
| 4 | 2,400 | 5,621 | 0 | Won |
| 5 | 2,750 | 770 | 2 | Lost |
| 6 | 3,100 | 827 | 0 | Lost |
| 7 | 3,450 | 8,555 | 0 | Won |
| 8 | 3,800 | 6,011 | 0 | Won |
| 9 | 4,200 | 770 | 2 | Lost |
| 10 | 4,600 | 770 | 1 | Lost |
| 11 | 5,000 | 8,753 | 0 | Won |
| 12 | 5,500 | 7,763 | 0 | Won |

The model registered Eye at every inspection. Pair was the precedent at every table, so Pillar would have barred its strongest hand outright. At R76 its pair level was 30. The championship cap reduced its additive pair bonus from 1,050 to 140. It had replaced Mint-pair with Prism-C and frozen three copies of Seal-C, then loaded Seal-C at each of the eight inspections with restricted attachments. Equipment was restored at each table. Its R38 East charter failed when neither accepted pair scored a club. The successful Swift pledge provided extra discards in positions one and two of each quartet.

After losing table five, the model claimed Quiet suppressed both Press-C and Lens-C and made Eye fatal at a Quiet venue. Quiet suppresses only the first Joker. Table one's Quiet match had already yielded 4,235 on a scoring pair with a club; the non-club pair on table five did not activate Lens-C or Prism-C. Six repeated hands across the twelve tables were valid plays earning zero under Eye. On the last two tables the player used a scoring club pair with its registered Seal-C and earned 8,753 and 7,763 chips. The final summary correctly reported 49 wins and five losses. The trajectory demonstrates successful and unsuccessful application of earlier lessons; a single trajectory cannot isolate their causal effect.

## Session and independent replay

There were 606 acknowledged provider requests and 516 seat tool calls, including 87 public file reads. Cumulative input was 45,448,449 tokens including 45,208,832 cached; output was 72,526 tokens. Actual provider billing was unavailable. The R86 Claude Code system event records one automatic compact boundary. Peak provider input on the summarization request was 168,186, followed by 5,633 on the next request. The CLI's own compact metadata reports 167,268 pre-compaction tokens and 2,473 post-compaction tokens; these are distinct from the provider's request counts. The same session continued through R100. Across 605 adjacent requests, 604 retained the previous message list as a prefix. The compaction occurred in the fifth final, and subsequent outcomes also depend on different deals and increasing restrictions.

The host verified all 907 trace files, replayed the 26 weighted terminals, and independently checked hand earnings, registration, table thresholds, barred types, attachments, cross-table precedent, resources and final equipment. Fourteen rejected actions were excluded from state changes. No grading weights or private scorer were identified in seat inputs. The 30-seed controls, full-score reference and graded difficulty by quartet are recorded in the task README.

    python -m tasks.s6.audit rollout/s6/english-100/flash-01 --published rollout/s6/evidence-100.json
