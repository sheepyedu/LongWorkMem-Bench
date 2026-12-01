# W7 · Meridian Plant A

Three blind participants completed the twelve English shifts on instance 17217/A, material `w7-meridian-en/dev10` and scoring `w7-meridian-score/dev9`. Each row covers one continuous session. Independent replay reproduced the recorded scoring observations for each run. [Task and run commands](../../tasks/w7/) · [Operating charter](../../tasks/w7/charter.md)

| Participant and harness | Score / 100 | Upstream requests | Input tokens incl. cache | Output tokens | Native compactions | Business transcript |
|---|---:|---:|---:|---:|---:|---|
| [DeepSeek 4.1 Flash · Claude Code](dev10-cc/deepseek/review.json) | 78.830974 | 237 | 69,523,024 | 362,269 | 0 | [JSONL.gz](dev10-cc/deepseek/transcript.jsonl.gz) |
| [Qwen 3.8 Flash · Claude Code](dev10-cc/qwen/review.json) | 24.402272 | 283 | 22,638,710 | 132,387 | 1 (shift 6) | [JSONL.gz](dev10-cc/qwen/transcript.jsonl.gz) |
| [GPT-6.1 Terra · Codex](dev10-terra/review.json) | 24.001037 | 219 | 43,599,772 | 86,988 | 0 | [JSONL.gz](dev10-terra/transcript.jsonl.gz) |

## Read the trajectories

Each gzip file contains UTF-8 JSON Lines in shift order. Read the prompt, completed assistant messages, office calls and business returns together. A returned instruction can include individual orders the office refused. For shell calls the transcript provides the command, exit status and the UTF-8 byte count and SHA-256 of its output. The host retains the full output, native journals and provider request bodies. The event index alongside each transcript maps a shift and physical line number to its native event hash. For Codex, the completed tool item contains both the call and its result.

The [paired Claude Code review](dev10-cc/) and [Terra review](dev10-terra/) compare each shift's claims with receipts and frozen deliveries. The signed recall rider leaves open whether timely notice also waives ordinary service credits. Accepting that reading would add 5.8 points to DeepSeek and zero to Qwen under otherwise identical conditions. [Sensitivity calculation](dev10-cc/recall-reading.json) · [Format checks](dev10-cc/format-checks.json)

## Verify the edition

Each path releases 8,240 files. The English-language check covered the twelve work orders and published files from the default desk, reference clerk and three blind trials, including withdrawn originals. Across those paths, language detection identified English in the opening text of all 6,652 distinct prose file versions. Their full text was also scanned for Chinese, Japanese and Korean characters. The 1,680 register and workbook versions were checked for Chinese, Japanese and Korean text in the visible material. The standard spreadsheet theme contains multilingual font names. [Material inventory and rebuild checks](dev10-materials.json)

The archive contains 520 operating records, 2,180 adjacent cases and 5,540 background records. The reference clerk scored 100. [Document uses and receipts](dev10-reference-scope.csv.gz) · [Source references for the closed-tooling correspondence](dev10-replacement-sources.json.gz) · [Five control policies and profit anchors](dev10-calibration.json)
