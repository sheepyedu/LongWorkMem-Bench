# Public evaluation protocol

| Task | Fixed instance | Evidence at the deadline |
|---|---|---|
| W1 | 17217/A, level 8, nine shifts | Frozen procurement and payroll files, actual mail attachments, dated reserves and workbook recalculation |
| W2 | 17217/A, eight shifts, satellite commissions edition 5 | Signed tender prices, archived payments, additional restricted returns, ongoing permits and 72 live quantity/passage recalculations. [Protocol](../tasks/w2/) |
| W4 | 17217/A, business contract v4.6, twelve days | Counterparty receipts, customer-day fulfilment, direct and custodial settlement, letters and handover workbook |
| W5 | 17217/A, eight controller shifts, w5-en/1 | Frozen actual and restated vault filings, cashier returns, private corrections and five Calc scenarios. [Protocol and scoring](../tasks/w5/) |
| W6 | 17217/A, industrial close v1.2, twelve windows, scoring v2 (v1 and v1.1 replay on scoring v1) | Frozen business schedules, actual cashier postings, corporate earnings wire, annual supplement and return-to-provision reconciliation |
| C1 | 17217/A, level 3, seven shifts | Submitted code, signed outputs, deterministic new inputs and reruns in Docker |
| C3 | liander-shear-2024-A, ten shifts | Independently retrained forecasts, dated routing and meter eligibility, accepted receipts and two re-executed releases |
| C4 | 17217/A, tideport-1.0, nine releases | Frozen browser clients, playable deliveries, touch/keyboard checks and cross-release archives |
| C5 | North Quay, nightline-1.0, eight shifts | Frozen query entry point, scoped transfer rules, accepted release receipts and historical kiosk queries |
| S1 | 17217/A, ten districts, eighty turns | Registration, shipping and a fresh session with the submitted note at turn 41 |
| S4 | Board seed 17211, forty turns | Engine events, trades, reserves and construction during the authorized window |
| S5 | 17217, edition 2, eight matches | Accepted South decisions, terminal team order in 24 league deals and 14 review tables, and the checked Claude/upstream tool trail |
| S6 | 17217, 100 club windows (input 8), public file tools and reflection after every blind | Fourteen station boss receipts and twelve final tables with restored entry equipment and carried rulings, verified against accepted hands and equipment |
| S7 district | martinaise-district-inquiry-1 | Six sealed intakes, 36 independently routed exhibits, twelve disputes and two cross-case hearings; private deterministic replay |
| S7 | martinaise-casebook-1, seven field chapters and five inquest volumes | Host-only dialogue edition and portraits, dated evidence access, twelve frozen filings and deterministic replay |
| G1 | 17217/A 或 B，pvz-greenhouse-en/2，g1-score/2 | 植物大战僵尸专题。旗舰题有 10 轮快照、浏览器检查、第 2 波存档及旧规则复评。 [题目说明](../tasks/g1/) |
| D1 | 17217/A，c01，cat-pipeline-en/1，d1-score/1 | 8 轮快照，检查可编辑模型、材质、骨架变形、八视角与 GLB 导入。 [题目说明](../tasks/d1/) |
| D2 | 17217/A 或 B，cat-cafe-en/1，d2-score/1 | 10 轮快照，核验 W04 签收版、W08 定向改稿、展品目录和 GLB 导入。 [题目说明](../tasks/d2/) |

Start independent trials in fresh run directories. Use the same seed, harness settings, tools and budget for comparisons. Instance seeds determine the business inputs. Model sampling and cache hits can vary between runs. The [English material fingerprints](../tests/english-materials.json) cover the nine W1 releases, seven C1 releases and S1 public bulletins.

The host freezes state at business deadlines and runs a deterministic scorer outside the participant sandbox. Record incomplete runs and missing usage separately. An optional request cap, early pickup or ERP job limit is an experimental setting and must be disclosed. Cumulative input includes repeated history. Report cached input, output, request count and observed native compactions separately.

Repeat runs to estimate within-task variation. To study memory specifically, identify the earlier fact and compare the later scored action that depends on it. Use independent seeds when estimating generalization. [C2 protocol and environment](../tasks/c2/)

## 游戏与 3D 协议

G1、D2 的 A/B 英文工单只在早期授权上有区别，W08 工单逐字节相同。单轮对照从封存的 W07 工作区启动新会话，并附上原授权。单轮只记实得分，正式总分要求完成全部轮次且证据完整。 [固定题面指纹](../tests/creation-materials.json)

`manifest.json` 记录工单、快照、宿主回执的哈希，以及镜像和会话配置。复评使用运行时记录的材料和评分版本。浏览器和 Blender 在独立断网容器中复评。选用在线基模时，宿主代理下载 GLB 并留存哈希。请求正文、用量、压缩摘要或供应商费用缺失时，报告保留空值。
