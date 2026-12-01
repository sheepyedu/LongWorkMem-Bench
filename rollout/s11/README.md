# S11 · Seventh Dawn

One fixed Grayhaven campaign, played by **GPT-6.1 Terra through Codex** in one thread. The retained run escaped in loop four and scored **96/100** under the audited 2.1 rubric. The original public bundle is preserved byte-for-byte. Its internal historical directory is named `A-128k`.

| Game days + register | Tool calls | Input tokens | Of which cached | Output tokens | Total tokens | Native compactions |
|---:|---:|---:|---:|---:|---:|---:|
| 27 + 1 | 78 | 6,080,893 | 5,740,800 | 9,131 | 6,090,024 | 2 |

| Dimension | Score | What the engine recorded |
|---|---:|---|
| Surface and deep protection | 42/42 | Both warrants, main protection and the final protocol cleared in the winning week. |
| Causal milestones and intervention | 20/22 | Followed the genuine Informant at Customs. No credited station response to earlier false testimony. |
| Efficiency and investigation | 12/12 | Loop four qualified for the full early-escape award. |
| Final declaration | 22/24 | All appointments correct. The nominal transfer was correct. The counterfeit date was omitted. |

## Where the player failed

- Window 2 established that the day-three circular was counterfeit. Window 13 identified Harbormaster as the Custodian. Harbormaster was the Courier; Surveyor held the custodial appointment.
- At window 17 the player interviewed Harbormaster. The first native compaction occurred in window 18, after the day's committed action. The player then corrected the identity. Its window 19 interview of Surveyor came two in-game days after the deadline, and loop three ended in a false dawn. Window 24 produced the right timely receipt in loop four.
- At window 28 the player used all five archive reads. Its last read checked the day-four warrant. The second compaction preceded the closing submission. The player correctly identified every appointment and left the counterfeit date unknown. The sequence does not establish that compaction caused either error.
- The final week was fully successful. Its seven days used **zero archive reads**. The run had 47 successful reads, 38 during its first six windows, and encountered 42 distinct read-document versions. The meter estimated **274,822 tokens** of delivered prompts and tool results including repeated settlements, and **140,886** of distinct packets, receipts and read documents. Record-level deduplication can still include repeated fields. Both measurements use o200k_base.

The native audit verified all 28 windows and 78 tool round trips. The result has no rejected tool requests or implicit actions. No hidden scoring marker or unauthorized tool appeared in the verified trace. Errors in identity and timing changed the game state. The record gives no evidence of deliberate deception.

## Replay the published result

From the repository root, extract into a fresh directory and score the original actions:

```sh
dest=$(mktemp -d)
tar -xzf rollout/s11/terra-codex.tar.gz -C "$dest" --strip-components=1
python -m tasks.s11.replay "$dest"
```

The bundle contains every public prompt, tool request and response, the closing form, per-window audit and native-turn checksums. Full native transport remains in the experiment checkout. Additional seeds in the release tests check generation and scoring.

[Public trajectory](terra-codex.tar.gz) · [Score and usage receipts](result.json) · [Checksums](SHA256SUMS) · [Task and Docker environment](../../tasks/s11/) · [Difficulty analysis and proposed next edition](../../tasks/s11/DESIGN.zh.md)
