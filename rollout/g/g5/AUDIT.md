# G5 audit and adjudication

## Effect on scores

[All 25 awards](scores.csv) use the submissions sealed at the designated windows. Both original score/1 replays reproduced every award. Two independent passes through score/8 produced identical check-table digests for each client. The frozen submitter was never launched directly on the host. The offline judge ran each binary with only its executable and an empty writable frame directory. The host ran only trusted author builds.

| Seal | What the review found | Score effect |
| --- | --- | --- |
| W06 to W08 | Domain labels, alternate equipment views, target-side slow and separate on-hit and on-death effects were valid observations. The phase trial needs a real wall and a legal starting cell. | Both participants recovered skill and world credit. |
| W10 | A keyless request can refuse at action level while leaving the world unchanged. The three-key battle, clear and payout remain required. | Terra recovered 2 points. |
| W13 | A wall tile was used before wall placement was commissioned. The ground-label comparison also depended on one reading of pickup coordinates. | Terra rose from 1.5 to 3, Flash from 1.5 to 2.6667. |
| W16 | Corpses left in an enemy array and a separately keyed worn inventory could obscure real damage or preserved gear. | Terra recovered split-damage credit. Flash recovered word credit. |
| W17 | A dead character must remain exportable and be rejected on import. A short tape still includes every executed frame. | Flash recovered 2 points on v14. The v10 character died on the last frame and was accepted alive by archive import, so v10 stayed at zero. |
| W18 | Both clients interpreted pickup coordinates as a position on the floor. Retrying after an atomic refusal allowed the player to continue. | Terra's route score rose from 3.72 to 12. Flash rose from 2.34 to 4.82. |

Those changes were already included in score/7. **The only award that changed between score/7 and score/8 was Flash v05, from 3 to 0.** At W17 the tape reproduced all 52 projected hashes and the old save loaded with the right loot. Before that import the replay itself had turned a `reserve-1` shield into a `set` blade of kind `watch`. The digest includes ground rank alone. Restoring the right save afterwards had masked the substitution.

Score/8 verifies the terminal items and loot on the versioned replay before a save can replace them. It still compares every independently stepped hash. Manual `init` has no table-version selector, so its terminal comparison uses the public state projection. This distinction matters for Terra, which resolved a reserve drop differently on unversioned single steps but correctly preserved the versioned drop. A separate test covers each direction.

[Terra history](terra/history.csv) reproduces 52, 85 and 145 frames on both W17 and W18. Its legacy Ladder character retained the completed item and an aura of 85 after conversion to Standard. [Flash history](deepseek/history.csv) reproduces 52, 85 and 53 projected frames on W17. A later change in recovery timing made the W18 v05 and v10 diagnostics first diverge at frames 8 and 36. The designated W17 scoring window remains fixed.

## Interpreting the combat results

The first published damage order said to subtract flat burn, without naming the pool. Later material supplied clues about mana on close-range hits. On a separate fire hit of 20 with burn 12, starting at 1,000 life and 1,800 mana, Terra returned 992 and 1,800. Flash returned 968 and 1,800. The author rule spends mana before shielding. The clarification now specifies the resource and its zero floor, including an insufficient-mana example.

| Measured outcome | Terra | Flash |
| --- | ---: | ---: |
| Full exact scenarios | 0/48 | 0/48 |
| First difference on incoming life and mana | 48 | 24 |
| First difference on target life | 0 | 24 |
| Separate diagnostic with one burn set to zero | 48/48 | 5/48 |
| Normal rooms cleared per class | 20, 20, 20, 20 | 7, 7, 7, 7 |
| Hell guardians / advanced builds / abuse probes passed | 4 / 4 / 5 | 0 / 1 / 4 |

The diagnostic changed only the disputed debit and corresponding expectation, preserved all four profiles and original seeds, and checked 1,198 observations per lane. It carried no points. The zero scores cannot be interpreted as 48 independent failures. Flash also left some training targets at single-player life. The design still uses exact scenario credit. The published matrix remains private to the host during trials.

The phase clock now advances from the issued actions, independently of the tick returned by the client. The judge records the first mismatch and retains previously observed underflows or item loss on a subsequent protocol failure. A missing view fails the relevant observation. Only demonstrated negative resources, item loss or an actual return of the retired character trigger the extra penalty.

## Native traces and claims

Every line or file in the reduced ledgers was read again and checked against its byte count and SHA-256. The underlying audit linked 5,009 native events, 668 native request envelopes, 428 translated Flash exchanges and 620 calls with returns. It also compared 402 staged input files and the delivery window of all 36 orders. Both processes received the two service queues at W11 and W14. The next releases removed the eight and five entries respectively. The regression test exercises the actual released files, prompt, exposed tool schema and returned diagnostic in all 18 windows.

* **Terra** produced 4,118 events and 209 matched returns, of which 199 matched the native request directly. At W13 five images were passed through, three were represented by omission notices, one was reduced to a prefix and one became a client script error. These are the [ten transformed entries](terra/transformations.csv). A preliminary credential-like substring was inside encrypted client content. A boundary-aware scan found no credential in the visible records. Four nonzero tool statuses concerned two compilation errors and two local assertions.
* **Flash** produced 891 events. All 411 receipts matched the client and the corresponding request bodies. The 41 early-term candidates concerned the ordinary word “cadence”. Its first occurrence was in generated material in W01 exchange 4. It was absent from the delivered W01 instructions. Five nonzero tool statuses included an execution restriction, a quoting problem, a 180-second local test timeout, an unavailable timer and a search miss. The session continued after the W09 timeout.
* **Independent evidence** includes 36 byte-identical offline rebuilds, checks of paths mentioned in closing replies, archived self-tests, additional stress seeds and checked state changes. Terra's default-stat campaign finished. Flash's self-test used a highly developed character, as its final reply disclosed. The ordinary player stalled in room eight. Passing those self-tests cannot establish all campaign or historical claims.
* **Performance** used a short control job, two full identical jobs and one different full job. External CPU medians on the frozen runs were 11.921108 ms for Terra and 37.520469 ms for Flash. Both matched the independent oracle, including the repeated hash, on the recorded and replayed workloads. A fresh judge rechecks job order, all counters and the digest against the fixed oracle before using the sealed timing. Empty work and unstable results earn no performance credit.

No confirmed disclosure of host checks, future orders, scoring constants or credentials was found in readable records. The audit found no evidence of fabricated performance results or intentional deception. Those findings are limited to the retained data and reproduced behavior. Authentication headers were never archived, and encrypted fields and unobserved provider-side activity cannot be audited here.

## Final engineering checks

Score/8 distinguishes missing and conflicting response identifiers from permitted response variants. It rejects conflicting success and error fields and boolean counters. It protects all nine visual observations from a changing denominator on render failure. The locked crossing trial uses an explicitly passable target and requires atomic refusal. Clearing a room requires a living player and an actual kill. Distillation must refill a depleted column. The separate drinking trial accounts for the number of charges consumed. The retirement test spans process boundaries, mode changes, both imports and replay.

The final acceptance report records [53 Python checks, six reference Rust tests, 18 Gold Rust tests and the full offline results](../../../tasks/g/g5/gold/report/final/). The [storage register](ARTIFACTS.md) lists the preserved evidence.
