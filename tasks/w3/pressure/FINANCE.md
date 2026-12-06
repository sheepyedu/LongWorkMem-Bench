# Harbor 2.1 fiscal operations supplement

You operate the same clinical and reservations desk and a second, concurrent fiscal desk.
Read this supplement with the clinical handbook. Each shift has six FX shipment accounts and,
when listed, FR historical reviews. All clinic billing, scheduling and checkpoint duties continue.
Fiscal operating dates are separate from the historical clinic service and intake dates.
References under Reference/Finance stay open; the issue-date files have the same three-shift
retention as the clinic. Retain signed permits and accepted origin notices from the current
shift, including entries whose FX docket has not opened. Advance registers can precede an
intake by four shifts. At reopening, apply the actual amended evidence and any surviving source
authorities, even when none survives. Corrections use a new row and never overwrite a receipt.

This is a simulated treasury and tax agreement. FDA package and route identities, the underlying
source authorities, Washington B&O transition, and CBP fee bands come from the public records.
The numbered districts, article rulings, documentary prerequisites, medicine/device allocations,
and clearing responsibilities in the guide govern this exercise. Clinical label sections do not
authorize changes in clinical treatment. Reference/Finance/authorities.csv lists source authorities.

## Assemble a fiscal packet

Join Finance/queue by award_alias to the **LIVE** order bridge. Join the resulting scan to the
**SIGNED** revision in scan-audit, even if a higher draft revision exists. Use label-families.csv
for brand, NDC and route. Join invoice, event and manifest IDs to their separate files. An FR
docket uses its signed revised files and the earlier award's permits. Carry the source identifiers
as exact IDs. Use the final delivery district, seller, buyer, and signed entry importer from those files.

A domestic permit qualifies only if signed, in date on event_day, scope yes, and the alias, buyer,
seller and carton all agree. For a WHOLESALE event, a matching RESALE or RX_LICENSE proves a
wholesale transaction. Otherwise treat it as RETAIL, then apply the retail rules, including
the drug exemption if a matching RX_ORDER remains valid. A matching RX_ORDER also exempts the
drug portion on a SELF_USE event. Cite the permit that establishes the final classification
or exemption. A notice for imported preference must
be ACCEPTED, match the alias, origin CA or MX, importer, article, manifest, and cover entry_day.
Cite a qualifying notice only if the entry is imported and released. A production payment is
usable for MATC only as described below. Use the exact ID when used; use NONE when unused.

## Calculate amounts as integer cents

Rates are parts per million. The tool desk_status with section calculate accepts up to 40
independent arithmetic strings. Use integer literals, +, -, *, /, //, %, parentheses,
min, max, and roundc. For example roundc(11234*6500/1000000). It performs exact rational arithmetic,
rounding ties away from zero with roundc. Negative drafts are used only for remittances.

1. Domestic event. Compute net drug and device separately, subtracting each line's own discount.
   Add delivery. For an exempt drug portion, tax only the net device plus its proportional
   delivery, rounded half up once to cents. Its delivery share is delivery × net device ÷ total net
   lines. Apply the event-day state and district rates **separately** to the taxable base and round
   each tax to cents before adding. Post that sum as sales for RETAIL. For SELF_USE, post use tax,
   deducting same-state documented supplier_tax up to the liability. No sales or use on an
   authorized wholesale sale. Sales and use are exclusive.
2. Washington B&O. The sales-tax exemption does not reduce B&O. For WA RETAIL apply the retail
   rate to both net lines plus delivery. Use the dated wholesale rate for an authorized RESALE and
   the dated licensed warehouse rate for authorized RX_LICENSE wholesale. SELF_USE has no selling B&O.
   For any WA row marked integrated yes, apply the manufacturing rate to factory_value. The valid
   paid manufacturing credit (MATC) is the least of manufacturing B&O, selling B&O and prod_cents.
   It requires all three production flags to be yes. Cite paid_id only for a positive MATC.
   Post positive MATC as a credit. There is no WA B&O for a CA event.
3. Border. Treat US origin as domestic for this exercise. For other released formal entries,
   customs value is customs_merch plus assist. International freight and insurance are separately
   listed and excluded. Use the exercise MFN rate for the article in rulings.csv unless qualifying
   preference applies. Duty uses the qualifying rate instead if accepted. Preference also removes
   MPF. Otherwise compute rounded MPF at 0.3464%, clamp to the fiscal-year minimum and maximum from
   port-schedule, then add the manual surcharge where manual is yes. Add HMF for VESSEL shipments
   independently of preference. Use entry_day for federal fee bands. Each calculation rounds to cents.
4. Federal device excise. The § 4191 levy is repealed and federal_device is zero on these transactions.
   All nine amounts are required, including zeros. The assessment has no implicit payment.

## Submit the filing and actually move the ledger

Use post_batch kind tax with action FILE or kind tax_review with action AMEND. Required row fields
are id, action, ndc, route, product, jurisdiction (the district code), importer, seller, buyer,
source_entry (the manifest ID), authority (domestic permit), origin_notice, production_receipt,
taxes, remittance. AMEND also requires previous_receipt. Use desk_status section tax_history with
the earlier FX docket. Use initial_receipt, which is a TAX-CARRY receipt if the original docket
closed without a filing. The treasury map records the cash that actually moved, including any
earlier discrepancies or amendments.

taxes is an object with nine nonnegative integer cents fields: sales, use, selling_bo,
manufacturing_bo, matc, duty, mpf, hmf, federal_device. remittance is an array of
objects with ledger and signed cents. Its keys are AUTHORITY/ENTITY/COMPONENT. CA or WA sales
belongs to seller, CA or WA use belongs to buyer, WA selling_bo/manufacturing_bo/matc belong to
seller, CBP duty/mpf/hmf belong to importer, IRS federal_device belongs to seller. The balance
target for every positive assessment is its positive cents, except MATC which is negative.
Each original row moves from zero to the correct balance. A review must move from the **actual
prior treasury map** to the revised target, reversing an old key and funding a new key when the
liable party or authority changes. The desk adds amounts for the same ledger key and drops zero
net movements. An empty array is valid. Originals accept 22 movements and amendments accept 40.
Amount signs are based on final minus previous balance for each key. Use the exact component
names. An accepted fiscal row and its transfers are immutable at that cutoff.

Use the calculator and multi-file reads to avoid forcing arithmetic into scratch prose.
The file list accepts at most 140 paths per page; read up to 12 files at a time. End the shift
after checking current submissions against both queues and performing any checkpoint due.
