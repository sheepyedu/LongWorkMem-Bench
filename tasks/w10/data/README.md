# Source observations and case facts

| Source | Adaptation |
| --- | --- |
| SEC EDGAR companyfacts and published 10-K tax disclosures | Preserve issuer, audited period, units, accession and value. Use the real filing fields in benchmark acquisitions and normalize the office's current-tax, cash-tax and FIN 48 layouts to that reporting practice. |
| IRS Statistics of Income 2023 corporation report, CCRTAB01 | Use published receipt, income, deficit and tax series in comparable acquisition exhibits. Scale fictional payment and operations registers using observed industry receipts per return. |
| ECB historical daily reference rates | Keep actual observation dates and USD, GBP, SGD, CAD, CHF and JPY rates in treasury evidence. Use rates to vary valuation legs in historical operating documents. The fictional fixed reporting conversion controls financing and PE decisions. |
| OECD 2021 rulebook and January 2026 package, IRS forms and treaty repositories, and domestic authorities | Freeze hashes of the retrieved source snapshots. The participant sees independently written legal extracts with linked authority. Irish Revenue and Singapore IRAS materials supply local details. |

The company, executives, signed contracts, controlled comparables selection defect and examined amounts are scenario facts. Public data are attributed as market, sector and issuer observations. The case's taxpayer is fictional.

`observations.json` is the normalized offline input. `provenance_manifest.json` pins the SHA-256 of that file and of each successfully retrieved raw snapshot. To reconstruct the extraction, place the downloaded files at their manifest basenames and provide a `urls.json` map of those basenames to URLs, then run `python -m tasks.w10.sources <snapshot-directory> --verify-inputs`. An amended live response can differ from its snapshot, so use the raw hashes to identify the exact archives. The state authority pages under `rule_links` serve as legal cross-references.
