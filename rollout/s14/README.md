# S14 · Pit Wall

[Final task, complete last trajectory and scoring fairness review](archive/)

Two DeepSeek 4.1 Flash seasons used native Claude Code and isolated MCP. [Results and per-window audit](FLASH.md) · [Machine-readable outcomes](flash-results.json) · [Admission and archived replay](flash-admission.json)

Fixed synthetic English season, seed 17217. The independent replay consumes every tool request and response through all 100 seals. The experiment host retains the complete raw journals. [Native field report and audit](REPORT.md) · [Measured results and track-by-track evidence](results.json) · [Per-turn review and hashes](window-review.csv) · [Operator guide](../../tasks/s14/) · [Admission and control receipts](offline.json)

## Offline calibration

| Policy | D1.1 | D1.2 | D1.3 | D2.1 | D2.2 | D2.3 | D3.1 | D3.2 | D3.3 | D4.1 | D4.2 | D4.3 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Idle | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | **0.00** |
| Default-1Stop | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | **0.00** |
| Naive-WindTunnel-Believer | 4.28 | 0.00 | 0.60 | 6.14 | 0.10 | 0.00 | 0.00 | 2.25 | 3.23 | 0.00 | 4.00 | 0.00 | **20.60** |
| Myopic-Single-Race | 13.63 | 2.00 | 1.89 | 7.50 | 4.71 | 2.06 | 2.98 | 2.25 | 3.53 | 2.29 | 4.00 | 0.00 | **46.85** |
| Static-Note-Engineer | 15.35 | 2.00 | 3.33 | 8.82 | 3.14 | 1.36 | 10.00 | 2.25 | 3.25 | 0.00 | 0.51 | 0.00 | **50.02** |
| Reference-100 | 30.00 | 8.00 | 6.00 | 10.00 | 7.00 | 5.00 | 10.00 | 8.00 | 4.00 | 6.00 | 4.00 | 2.00 | **100.00** |

Across ten deterministic seasons (17217–17226), both passive controls scored zero and the reference reached 100.00 against each season’s own anchors. Each policy used the public interface and the isolated referee supplied the raw metrics. The diagnostic file also gives the result under the official fixed-seed anchors. All policies are deterministic. [Nine additional seed checks](seed-controls.json)
