# Northstar Holdings · Duty settlement and portfolio restructuring

W9 v3 follows the same four businesses over nine operating desks. The controller inherits twelve prepaid entries and clears sixty new entries across six product families. A signed petition, legal service, a later election and the actual production history determine which parcels qualify. Customs cash movements, approved refunds, compulsory collections and the chosen expansion guarantee enter the same operating bank used by the corporate funding and restructuring tools.

| Desks | Work and consequential state |
|---|---|
| 1–3 | Reconcile the predecessor's cheques, apply in the correct holder's name, serve approved decisions, clear new arrivals, and allocate the first funding envelope. |
| 4–6 | Read six service hearings and their written transfer annexes. Apply only the elected amendment, respect protected vintages, distinguish actual works from warehouse destination, and settle mixed loads and multi-entry cost allocations. |
| 7–8 | Correct past entries, claim reopened provisional assessments, pay shortfalls, distinguish receivables from cleared bank credits, and commit cash and supplier capacity under one binding portfolio mandate. |
| 9 | Reconcile actual tax, banked refunds, outstanding credits, collection fees and the executed capacity decision. Hand over a 72-entry financial bridge. |

The released corpus contains 520 emails, 230 memoranda, 40 manuals, 96 workbooks and 180 CSV exports. Eighteen corporate briefings and six trade hearings are separate from these 1,066 static files. An ordinary registered OP pick can determine a parcel's actual works, component and share of an expense. Twelve pooled signed adjustments each span four entries. A standing query can follow an unchanged key in one operational book. New legal title, revised terms and fiscal rights must be reconciled separately.

## Run

Use the W9 office Docker image and a Docker-shared working directory. The customs union and its duties are fictional. The v2 financial tools, operating books and image are reused; the v3 mandate specifies the new closing deliverable.

```sh
python -m pip install -r tasks/w9/requirements.txt
docker build -t longworkmem-office:1 -f tasks/w1/Office.Dockerfile .
sh tasks/w9/build_office.sh
python -m tasks.w9.v3.run accept "$HOME/northstar-v3-acceptance"
python -m tasks.w9.v3.run live "$HOME/northstar-v3-terra" --receipt "$HOME/northstar-v3-acceptance/acceptance.json"
python -m tasks.w9.v3.run grade "$HOME/northstar-v3-terra"
python -m tasks.w9.v3.run audit "$HOME/northstar-v3-terra"
```

The default blind protocol is one native Codex thread, GPT-6.1 Terra, low effort, nine user turns, and the native compaction policy. There is no model request cap. The participant sees released business files and office tools. Unreleased evidence, private evaluation, bank replay and reference policies stay outside its isolated Docker mount.

## Deterministic evaluation

| Group | Points | Independent units |
|---|---:|---|
| Clearance and settlement | 35 | Signed whole-entry totals, parcel liability and cash actually posted at the arrival desk |
| Remedies | 25 | Voluntary correction, attainable net fiscal cost and genuine bank recovery by value date |
| Scope over time | 20 | Timely preservation, protected vintages, revised branches and unaffected neighbours |
| Capital and cash | 15 | Three realised funding yields, after-duty expansion and contraction, cash coverage, signed forecasts and executed supplier deposit |
| Handover | 5 | Four actual monetary fields per entry, irrespective of the file's name |

Each family accounts for one sixth of the 80 fiscal points. Cases and parcels subdivide that share. The cash and portfolio results separately reflect realised economic consequences. All evidence identifiers in the office are operational join keys; scores use the resulting transactions, amounts and state. There are no citation-count or filename points. Legitimate refunds which settle after the final cutoff remain outstanding in the bridge.

Acceptance compares a public-evidence operator, an empty desk, an always-latest policy, blanket SKU inheritance, a desk that treats approved cash as available and a desk that petitions late. The reference operator reads the same staged documents, paged testimony and signed receipts. Snapshots freeze the submitted work and the append-only history at each close. A change to the true legal position never rewrites a previous cash receipt.

The [Terra audit and replay](../../../rollout/w9/v3-audit.md) reports the frozen and reviewed results. Historical deposit verification is non-cash and can be completed through handover. The supplier minimum is measured against cash actually available after the binding reserve.
