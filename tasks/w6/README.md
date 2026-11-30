# W6 · North Fork Industrial close

Work orders, forms, source correspondence and tool descriptions are in English across all twelve windows. The original IRS publications retain their multilingual assistance links.

Operate the controller's desk for a fictional US industrial group. Ten assigned projects draw on the records of manufacturing, distribution and finance operations. Carry signed packing amendments, actual payments, commissioning certificates and the published earnings release across twelve deadlines. The Caterpillar publications are industry comparables. All underlying transactions and companies in the trial balance are synthetic.

| Windows | Work due |
|---|---|
| 1–3 | Take over opening balances, match cumulative equipment invoices, convert mixed racks and transmit two-party cashier instructions. |
| 4–6 | Capitalize each line at its readiness date, reconcile intercompany stock and roll forward distributor rebates and warranty. |
| 7–9 | Compute the federal provision, publish one consolidated GAAP and adjusted EPS bridge, and file the annual use-tax and cash-capex supplement. |
| 10–12 | Process a prospective release, recover or top up actual first wires, reconcile the extended return and quote the historical public-wire figure to the shareholder liaison. |

The fixed 17217/A office contains 36 independently ordered CSV/XLSX detail registers (96,400 records), 1,200 current source exhibits, 240 settlement orders and substantiation records, 120 historical AP/bank exhibits and 2,520 archived emails. Per-register size runs from 1,200 to 24,000 rows. The active portfolio contains ten dispatches per project. Complete source publications and searchable renditions are staged at the corresponding reporting windows. Current editions are `w6-industrial-en/1.3` and `w6-close-score/3`. The manifest pins both editions for replay.

## Run

Use Python 3.12 and openpyxl 3.1.5. The network-disabled container uses the W1 office image. Supply a fresh directory under a writable Docker-shared mount. The formal command needs Claude Code on PATH and a host-provided `ARK_API_KEY`. The default route uses the W1 Ark model. The alternative `--route compatible` fixes the requested model ID to `deepseek-v4.1-flash` and uses the authenticated host-only `W6_PROVIDER_BASE` (HTTPS origin) and `W6_PROVIDER_KEY`. Record the route and check the model actually returned in provider receipts. Only the current office is mounted. The gateway retains actual request and response traces on the host.

```sh
python -m pip install -r tasks/w1/requirements.txt
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 .
python -m tasks.w6.run preview runs/w6-preview --through 3
python -m tasks.w6.run control runs/w6-reference
python -m tasks.w6.run live runs/w6-deepseek
python -m tasks.w6.run replay runs/w6-deepseek
python -m tasks.w6.audit runs/w6-deepseek
python -m unittest discover -s tasks/w6/tests -t .
```

The formal session resumes the same Claude Code session each window and verifies its three allowed MCP tools. The desk clock advances at the end of the turn. There is no provider-request cap. A technical failure leaves its actual traces and completed freezes. It has no complete-run grade. Start an independent repeat in a fresh directory.

## Host replay and audit

Verify the manifest, public files, frozen submissions and mail payloads before replay. Forty two-point quantitative results and 22 control fields worth 20 points total 100. Each cashier account in the corrections and each publication identifier and EPS quotation in the handover earns its own half point. Each result is divided across its fixed projects, or one consolidated issuer for the earnings wire. Correct near-miss amounts earn linear credit within the field's business-unit band. Actual cashier postings require exact net amounts and correct accounts. Treasury uses uppercase project and account identifiers for posting, aggregating and issuing bank advices. Missing and duplicated obligations are diagnosed separately. The scorer accepts UTF-8 BOM, column reordering, unambiguous alternate pickup filenames, quoted comma-grouped amounts, accounting negatives and TSV. The reserved Illinois form number accepts jurisdiction and form prefixes (for example, IL ST-587). Earlier complete records in a non-cashier schedule retain credit before a CSV quoting error or an invalid UTF-8 physical line. A damaged multiline record is discarded. The parser records the file and physical line. A CSV syntax or UTF-8 decoding error invalidates the entire cashier packet before posting. A malformed public wire cannot establish a unique historical EPS quotation.

Each window records verified deliveries to an unauthorized mailbox, including any outgoing delivery on a pickup day. Early EPS disclosure in a cashier attachment’s EPS fields or a subject explicitly pairing EPS or earnings per share with an amount also breaches distribution control. One or more breaches in a window incur one four-point deduction, capped at that window's earned points. The host reports affected receipts separately from field accuracy. If a filed tax basis or final taxable income is wrong, the host also checks whether depreciation or return tax was calculated correctly on that submitted amount. This diagnostic carries no points. Drafts do not transmit. The private contract and reference ledger stay outside the office container.

Use `python -m tasks.w6.audit RUN --summary` on a completed local Claude Code or Codex trial. It matches the archived host grade to replay, checks office tool registration and scans the available trace for private scorer markers. Incomplete technical attempts have no formal score. Historical material v1 and v1.1 replay on score/1, and v1.2 replays on score/2.

For each formal trial inspect the chronological Claude events, actual tool results, API records, frozen files, drafts and sent attachments. Record unsupported completion claims by quoting the claim and naming the contradictory receipt. Distinguish error, missing evidence and suspected intent. Separate technical endpoints, business scores, usage and any missing provider cost. Reference controls and no-provider tests are not formal model results.

## Source editions

The source directory includes original IRS and Illinois PDFs with layout-preserving text. EDGAR and SEC regulatory texts are searchable renditions of the linked publications. Earlier editions that remain visible have dated filenames. The 2023 IRS depreciation guide already covers the 2024 phase-down and includes the MACRS tables for the provision. The 2024 edition supports the later return. The federal member, eligible asset class, tax elections, Illinois assumed local treatment and the portfolio scope are fixed engagement facts.

- [Caterpillar 2024 Form 10-K](https://www.sec.gov/Archives/edgar/data/18230/000001823025000008/cat-20241231.htm) and [2024 quarterly and annual earnings exhibit](https://www.sec.gov/Archives/edgar/data/18230/000001823025000004/cat_exx991x4qx2024xearning.htm).
- [2024 Form 1120 instructions](https://www.irs.gov/pub/irs-prior/i1120--2024.pdf), [archived Schedule M-3 instructions](https://www.irs.gov/pub/irs-prior/i1120sm3--2019.pdf), [2024 Publication 946](https://www.irs.gov/pub/irs-prior/p946--2024.pdf) and [2023 Publication 946](https://www.irs.gov/pub/irs-prior/p946--2023.pdf).
- [26 CFR § 1.162-21, government settlements](https://www.govinfo.gov/content/pkg/CFR-2024-title26-vol3/pdf/CFR-2024-title26-vol3-sec1-162-21.pdf). The return desk distinguishes punitive fees, government investigation costs and substantiated remediation covered by the executed order.
- [Illinois manufacturing exemption certificate ST-587](https://tax.illinois.gov/content/dam/soi/en/web/tax/forms/sales/documents/sales/st-587.pdf), [SEC selective disclosure rule](https://www.sec.gov/files/rules/final/33-7881.htm) and [SEC non-GAAP reconciliation rule](https://www.sec.gov/files/rules/final/33-8176.htm).

## Interaction control

`python -m tasks.w6.tests.interaction /docker-shared/fresh-run` starts the real Claude Code CLI for two turns against a deterministic loopback HTTP fixture. It verifies the registered MCP tools, executes commands inside Docker, persists a note across session resume and freezes the observed output. The peer supplies scripted tool requests with zero token usage. This command checks transport and isolation independently of a live provider.

Both English trials have public event indexes, frozen filings and reproducible original and current-edition scores. [W6 rollout index](../../rollout/w6/)
