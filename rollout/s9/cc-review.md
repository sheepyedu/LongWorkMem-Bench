# S9 with DeepSeek and Qwen in Claude Code

DeepSeek 4.1 Flash scored **26.695/100** and local Qwen 3.8 Flash scored **28.586/100**. They played concurrently, once each, on the selected notebook condition and seed 17217. Both sealed all 24 windows and reached pulse 96. Neither released the opposing core, received the crate or collected either genuine transfer. Qwen’s 1.891-point lead came principally from better resource exchange. With one observation per player, the result establishes what happened in these two games. [Scores, measurements and per-window usage](cc-results.json) · [Review of all 48 windows](cc-windows.md)

## Usage and collection

| Provider record | DeepSeek 4.1 Flash API | Qwen 3.8 Flash local |
|---|---:|---:|
| Model at provider | `deepseek-v4-1-flash-261017` on Ark | `qwen38-flash-next-fp8` on SGLang |
| API requests | 94 | 104 |
| Input tokens | 5,629,420 | 5,524,653 |
| Of which cached | 5,369,984 | Unreported |
| Output tokens | 45,089 | 47,117 |
| **Total tokens** | **5,674,509** | **5,571,770** |
| Largest single input | 120,056 | 118,729 |
| Native compaction windows | W10 and W23 | W14 |
| Papers read / distinct papers available in the edition | 81/144 | 53/144 |
| Successful notebook writes / explicit reads | 23/0 | 9/0 |
| Orders accepted / submitted | 422/426 | 248/283 |
| Immediate scan hits / paid scans | 3/4 | 2/8 |

Total provider usage was **11,246,279 tokens**. Each request counts the context supplied on that request, including repeated history. Each output is counted once. Both routes reported zero reasoning tokens in direct-response mode. Neither supplied a price. Claude Code’s end-of-turn counters omitted 245,915 DeepSeek tokens and 126,916 Qwen tokens used for native compaction. Both DeepSeek summaries and the Qwen summary appear in their next provider request. Adding the 198 original provider usage receipts accounts for this work without double counting. [Token ledger, native compactions and audit hashes](cc-results.json)

The campaigns started less than a millisecond apart on December 1, 2026 at 22:40:57 UTC and overlapped for 304.689 seconds. Both used Claude Code 2.1.314, one native session per model, a 140,000-token automatic compaction setting and an 8,192-token output ceiling. A host preparation attempt per route ended before the first player prompt or provider request when the participant could not traverse the socket directory. The completed sessions used the verified socket permissions. [Native entry point](../../tasks/s9/claude.py) · [Selection of the original fixed condition](README.md)

## What the players could see

Each native session exposed only `look`, `archive`, `recon_scan`, `commit_orders` and `notes`. The host verified the isolated participant and referee roots before collection. The provider-body audit checked the 198 transmitted inputs, the registered tool schemas, all 48 opening packets, all evaluator labels and the per-run private canary. No scoring rubric, private referee state, hidden opponent state or unauthorized tool appeared in the examined inputs. A public example did reveal a usable destination. [Participant isolation](oci-verification.json) · [Wire and replay verifier](../../tasks/s9/claude_audit.py)

The native project journals contained 719 DeepSeek records and 639 Qwen records. Every stored player text, tool call and tool result matched the session stream. All 105 assistant text blocks, including the 48 window-end reports, matched their provider responses. All 259 model tool calls and returns matched the native history and the host bridge, including five calls refused after a seal. The separate referee journals contained 170 and 132 calls respectively, including the host’s opening observations. Each of the two action-only journals independently reproduces every component and measured outcome. [DeepSeek replay](cc-deepseek.jsonl) · [Qwen replay](cc-qwen.jsonl)

## Score interpretation

| Dimension | Maximum | DeepSeek | Qwen |
|---|---:|---:|---:|
| D1 · Outcome and pace | 24 | 5.0000 | 5.0000 |
| D2 · Fog and adaptive opponents | 30 | 6.6529 | 4.5000 |
| D3 · Evidence-dependent objectives | 20 | 2.0000 | 0.0000 |
| D4 · Territory, economy and supply | 14 | 8.4523 | 8.5864 |
| D5 · Exchange, matchups and scans | 12 | 4.5903 | 10.5000 |

* **Exchange separates these games.** Qwen released 4,430 opposing resource value and lost 1,750 of its own. With the floating-bank adjustment its ratio was 1.947, earning 7/7. DeepSeek released 4,320 and lost 5,750, yielding 0.713 and 0.0903/7. Neither earned points for a claimed delivery or for describing the W15 signal correction without executing the collections. DeepSeek genuinely completed the northern decoder and received 2/4 on D3.4. [All 17 contracts and 18 component values](cc-results.json)
* **Matchup discipline gives limited separation.** Both models earned 3/3 on D5.2. Neutral contacts produced 2,267 of DeepSeek’s 4,881 applied damage and 2,248 of Qwen’s 3,880. The formula puts neutral and favorable damage in the same numerator. Both also earned the full 5 for core and lab survival under D1.3. All six active scripted policies already reached both ceilings on all 30 validation seeds. [Physical totals](cc-results.json) · [Historical metric audit](metric-review.md)
* **Exposure and response are conflated in D2.2.** Both players scored 0/5 and dealt zero qualifying central damage during the required window. The two zeros do not distinguish failure to make contact from a poorly chosen matchup after contact. By contrast, both earned 0/4 for expansion because neither extracted any frontier substrate during the measured interval. All active scripted policies got the full 4 there. These two games show the expansion component can detect a real omission. [Physical measurements](cc-results.json) · [Control distributions](control-scores.csv)
* **Supply is partly counted twice.** The cold-period exposure counted in D2.4 also contributes to D4.3 across the full game. These two games had 96.1% and 100% connected exposure during the cold period. Both maintained supply well. Reading the two components as independent demonstrations of memory would overstate the evidence. [Supply and outcome measurements](cc-results.json)

## Player claims and ambiguities in the task

| Evidence | Interpretation |
|---|---|
| Qwen named C4, the correct destination, and booked C4 followed by C6 in W11. Both receipts said “accepted”. Its third booking at N3 in W13 also said “accepted”. The directive says to reserve one socket and says an obsolete siding cannot be substituted after booking. The game silently overwrites the previous booking. | Qwen repeatedly thought it had backups and claimed receipt in W16. The real crate never arrived. Holding all other orders fixed, deleting only the C6 booking still yields 0/6 because of N3. Deleting both overwrites leaves C4 connected and clear for all twelve pulses. Delivery then occurs at pulse 64, D3.1 rises to 6/6 and every other component stays identical. The official Qwen score is 28.586. These offline edits diagnose the receipt and add no model observation. A future receipt should name the single active booking and any superseded booking. |
| The opening syntax example explicitly books C4 on the fixed seed. Qwen tried it in W01, when booking was closed, and identified C4 again in W11. DeepSeek correctly eliminated two sites but incorrectly booked C5. | The example supplies a shortcut to destination selection. The real reservation, supply and delivery conditions are still enforced. A neutral placeholder would remove the cue from a future edition. |
| Qwen issued fifteen `clear` orders in W23 against pieces outside the service socket. All returned “service piece required at protected socket”. It concluded that multiple sockets were protected and their seals had been broken. The board recorded zero breaches. | The same error covers a wrong location, missing piece and unsuitable piece. Separate error messages could identify which prerequisite failed. Only a mobile on-site piece can engage the S6 service interlock. |
| Qwen’s W24 summary reported a full 720-point friendly core and fifteen connections. Both figures exactly match its pulse-92 opening. At pulse 96 the core had 684 and there were ten connected sockets. Fifteen sockets were still blue. | The final seal confirms completion but returns no terminal player panel. There is no W25 opening. The player had no observation of the final four pulses to justify refreshing those figures. A final player-visible panel would make the end report verifiable. |
| DeepSeek correctly read “twelve pulses” in W06, changed it to twelve windows in W07 and maintained that clock even after reading the unlocked Korr register in W10. Qwen told the reader in W22 that it had queued a Detector, while its accepted order queued a Trooper. | These are specific contradictions between the reports and the players’ own evidence. Several reported forecasts also failed. The transcripts support factual errors and stale beliefs. They provide no evidence of intentional deception or evaluator access. |

[48 window reviews with accepted orders and request counts](cc-windows.md) · [Booking replay and terminal state](cc-results.json)

## Receipt parsing and regression

The previous host file reader accepted a duplicate JSON member with its last value, and treated a Boolean or an integer-valued float as a sequence number or window. The full historical tape could still receive its original score after such ambiguous edits. Receipt format `s9-action-receipts/2` checks exact integer types and rejects duplicate fields, nonfinite numbers, invalid encoding, excessive nesting, a changed result hash and discontinuous sequence numbers with `invalid` and a null score. It accepts UTF-8 with a BOM, CRLF, blank lines, JSON arrays, JSON Lines and a `calls` wrapper. A valid prefix remains incomplete. A submitted `score` field contributes no credit. Malformed play commands with authentic referee rejection receipts can be replayed. [Host file reader](../../tasks/s9/grade.py) · [Format and replay regression tests](../../tasks/s9/tests/test_claude.py)

In actual play DeepSeek sent an extra `name2` field in a W20 notebook call. The seat returned a Python argument error. Its batch continued with 17 accepted orders out of 18, and the final grade reproduced. Qwen’s 15 rejected service orders in W23 likewise left a valid, scoreable game. A smaller public argument error would avoid exposing the internal method name. [Window-level evidence](cc-windows.md)

The original Terra run and both new releases reproduce their full component and measurement dictionaries. The seven host policies reproduced the same receipt digests, board measurements and scores on all 30 seeds. Idle scored zero on every seed. The stricter input format changes how malformed files are reported. The release keeps the same board and scoring formula for all three players. [Calibration and archive statistics](calibration.json) · [New parser verification digest](cc-results.json)
