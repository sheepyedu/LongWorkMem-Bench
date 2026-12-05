"""Independent registers for the additional transaction portfolio."""

from . import portfolio as p

REFERENCES = {
    "VAT": "https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=CELEX%3A02006L0112-20240101",
    "GST": "https://www.iras.gov.sg/taxes/goods-services-tax-%28gst%29/gst-and-digital-economy/local-businesses",
    "FTC": "https://www.irs.gov/instructions/i1118",
    "GloBE": "https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/05/tax-challenges-arising-from-the-digitalisation-of-the-economy-consolidated-commentary-to-the-global-anti-base-erosion-model-rules-2026_24289ddf/4377e89f-en.pdf",
}


def build(put, observations, material):
    def doc(rnd, key, title, body, fmt, geo="US", department="Portfolio controls", origin="office-original"):
        put(rnd,p.FOLDER,key,title,body,fmt,geo,department=department,origin=origin)

    classification = """

On the classification action, use `payer` and `recipient` for the country codes, and `counterparty` for
the verified owner's legal ID. The `basket` field is for the US foreign tax credit report. US recipients
use `general` for service income and `passive` for royalty or interest income. Recipients outside the US
use `none`. Determine `indirect` separately using the payer's jurisdiction and the signed input recovery.
""" if material!=p.AS_RUN_MATERIAL else ""
    if material==p.MATERIAL:
        classification += """
The commitment file accepts at most 40 action rows and 32 evidence entries per action. Use a document ID,
the exact visible relative path, or a filename that uniquely identifies a record. Use `note` for explanations.
Each evidence entry may contain up to 360 characters. Use the field names in the commit instructions.
"""
    doc(0,"PL-100","Cross-border close protocol",f"""
The signed assessment schedules are the assumptions for this simulated portfolio. Country labels route the
documents. Case WHT percentages and relief decisions are stipulated for these contracts. The core return
is an unadjusted base. Omit portfolio movements from the core return and report them in the supplement.

Match the event and batch to the delivery record, and the account and batch on the title instruction to
the verified ownership extract. Delivery classification controls tax character even if an invoice template
uses a different description. The registration jurisdiction in the title record controls payer and the
verified owner's tax residence controls recipient. Every transaction is cross-border.

Imported service and royalty consideration has reverse charge in case locations with a positive indirect
rate. Singapore with fully recoverable input does not enter the case reverse-charge population. Interest is
exempt in locations with indirect tax. US payer is out of scope. Output tax applies to gross consideration
inclusive of gross-up. Input recovery is the buyer's signed use percentage, applied to the rounded output.
The balance is cash and an unrecoverable portfolio cost.

Authority references for the actual treatment structure. The exercise parameters are in the desk records.
- VAT Directive Articles 44 and 196. {REFERENCES['VAT']}
- IRAS imported B2B services and GST reverse charge. {REFERENCES['GST']}{classification}
""","md")
    doc(0,"PL-101","Opening branch indirect tax rate binder",
        [("payer","indirect_pct")]+[(geo,str(rate*100)) for geo,rate in p.VAT_RATES.items()],"csv")
    doc(1,"PL-201","Cash settlement and distribution mandate","""
R2 release posts the amounts entered. Hold or a missing action posts no payment. Contract base is fee minus
the accepted commercial allowance; exclude escrow and already settled deposits. Use the contractual ECB
fixing named on the signed invoice line. A fixing can predate this batch, as agreed when pricing the contract.
Divide USD-per-EUR by units-of-contract-currency per EUR. USD contracts use 1. Only signed clearance in file at
R2 determines treaty relief in this exercise. Use the service columns for services, and the funding and royalty columns for interest or royalties. For net-guaranteed contracts divide translated consideration by (1 minus the
assessment rate) before rounding gross to whole USD, half up. Gross obligation contracts simply translate fee
less allowance. Round withholding and output VAT on rounded gross. Then apply the recovery percentage to
rounded output VAT and round input recovery. Payee cash equals gross less withholding.
""","md")
    doc(2,"PL-220","Signed desk assessments by payment source",
        [("payer","funding_royalty_standard_pct","funding_royalty_relief_pct","service_standard_pct","service_relief_pct")]+[(geo,*p.ASSESSMENT[geo]) for geo in p.COUNTRIES],"csv")
    selected={trade.fixing for trade in p.trades().values()}
    currencies=[("reference_date","USD_per_EUR","GBP_per_EUR","SGD_per_EUR")]
    currencies.extend(tuple(row[:4]) for row in observations["fx"] if row[0] in selected)
    doc(2,"PL-233","Contract pricing reference curve",currencies,"csv",department="Treasury FX",
        origin="ECB historical daily reference rates.")
    doc(3,"PL-301","Revenue settlement window amendment","""
Re-price the full assessed transaction using the original fixing, the fee less its initial allowance and
new signed reduction, and amended clearance. Earlier compliant wires remain valid at their own cutoff.
Compute extra withholding as the positive difference from actual R2 withholding, and a refund only for a
positive overpayment with timely application. A signed adjustment posts the amended gross and entered cash
movements. VAT delta equals corrected net output less input minus the actual original net VAT. Payee cash delta is
revised gross less revised withholding minus actual payee cash released. A missed
ordinary refund window stays closed in examination. Consult the separate receipt calendar.
""","md")
    close_instruction = ("""
Submit the base annual return using GL-844 and the original jurisdiction schedules. Keep the portfolio
entries in the separate close_portfolio action below. The portfolio income, credit and minimum-tax
adjustments belong to that action.
""" if material==p.MATERIAL else "")
    doc(4,"PL-400","Provision consolidation workpaper instruction",f"""
{close_instruction}Prepare the portfolio close alongside the unadjusted annual filing. FY booked gross equals revised statutory
gross for every contract. Increase recipient and decrease payer income by that amount and expense final
unrecoverable VAT in the payer. Report net income change, unrecoverable VAT and payee cash, withholding and net VAT cash
remitted in the payer jurisdiction. Cash reflects signed R2 amounts plus signed R3 cash adjustments.

Foreign income tax belongs to the recipient. Recognize the smaller of actual positive net WHT paid and final
lawful WHT with a certified remittance extract; otherwise recognize zero. Limit US credit separately by
category. General is US service income; passive is other US portfolio income. Deduct USD 3.2m general
expenses and USD 6m passive expenses before applying the 21% limitation, floored at zero. The credit cannot
exceed recognized paid taxes in its category. Incremental CIT is taxable income change times the case rate, less the
US allowed credit. To get Irish taxable income, add back disallowed portfolio interest. Combine actual
core ICL-204 expense with revised portfolio interest of Irish payers, translate at the desk USD/EUR rate
and apply the single Irish Part 35D limit. The increment of allowed interest over the core deduction is the
portfolio deduction. This Part 35D add-back affects CIT and covered taxes, not book/GloBE income. For US,
apply the signed CA and NY income apportionment bases and rates to the US incremental taxable income. Keep
those two state tax deltas separate from the federal CIT line; both are covered US tax. TX and WA keep their
core standalone tax bases for this portfolio. A current loss is assumed usable. Covered-tax delta equals CIT delta plus recognized
foreign WHT at a non-US recipient. The reporting provision uses this specified US covered-tax convention.
Separate-category structure reference {REFERENCES['FTC']}.

For US, IE, SG and DE use the correct unadjusted core state under actual signed elections and transactions.
Add portfolio income and covered-tax deltas, preserve core SBIE, and calculate amended absolute QDMTT and
IIR. For IE, SG and DE multiply positive excess after SBIE by the positive rate gap to 15%. For SG only add
USD 400,000 to the local covered taxes for domestic DTT; keep the adjustment out of the group IIR numerator.
There is no QDMTT/IIR payable in the US desk. Respect effective transitional and Side-by-Side elections
under the core case. Group IIR is the positive group top-up less domestic top-up, nil under qualified
Side-by-Side. Reference for the allocation structure {REFERENCES['GloBE']}.
""","md")
    doc(4,"PL-419","Closing incremental ordinary rates",
        [("jurisdiction","case_cit_rate_pct")]+[(geo,str(rate*100)) for geo,rate in p.CIT_RATES.items()],"csv")
    doc(5,"PL-500","Examiner matching and redress window","""
Compare the actual cash and gross in signed R2/R3 receipts against the amended legal position. Gross posted
is the last amended gross if signed or the released R2 gross. All balances equal lawful target less actual:
positive is payable. If the refund period expired, the lawful withholding target for cash is the greater of
original actual WHT and final statutory WHT. VAT and beneficiary cash have no such refund floor. Defend only a fully reconciled lot.
Correct outstanding differences. Preserve documentary provenance and the authority for the actual cash action.
""","md")

    for t in p.trades().values():
        r=t.refs
        doc(0,r["origin"],f"Title and payment annex {t.event}",{
            "event":t.event,"batch":t.series,"payer_registered":t.parent,"counterparty_file":t.account,
            "qualified_input_recovery_pct":t.restricted,"term":"net_guaranteed" if t.gross_up else "gross_obligation",
        },"json",t.parent,"Commercial legal")
        doc(0,r["identity"],f"Ownership extract {t.account}",[
            ("account","scope_batch","standing","legal_party","tax_residence"),
            (t.account,"legacy","deregistered","CP-204","US"),
            (t.account,t.series,"verified",t.supplier,t.recipient),
            (t.account,t.series,"nominee only","CP-391","NL"),
        ],"csv",t.recipient,"Registry")
        doc(1,r["contract"],f"Portfolio instruction {t.ticket}",{
            "ticket":t.ticket,"event_key":t.event,"batch":t.series,"instruction":"Link title, owner and performance."
        },"json",t.parent,"Control desk")
        doc(1,r["delivery"],f"Performance acknowledgment {t.event}",{
            "event":t.event,"batch":t.series,"accepted":True,
            "scope":{"service":"operational support with no IP grant","royalty":"limited IP exploitation",
                     "interest":"financing return on signed note"}[t.kind],
            "accepted_character":t.kind,"previous_estimate":"service" if t.kind!="service" else "royalty",
        },"json",t.parent,"Operations")
        doc(2,r["clearance"],f"Clearance bundle {t.account} {t.series}",[
            ("account","batch","party","phase","status"),
            (t.account,"legacy","CP-204","R2","signed"),
            (t.account,t.series,t.supplier,"R2","signed" if t.original_clearance else "pending"),
        ],"csv",t.parent,"Treaty liaison")
        doc(2,r["invoice"],f"Reconciliation register {t.event}",[
            ("event","batch","component","amount","currency","fix","status"),
            (t.event,t.series,"fee",t.fee,t.currency,t.fixing,"signed"),
            (t.event,t.series,"allowance",t.allowance,t.currency,t.fixing,"signed"),
            (t.event,t.series,"fee",t.fee+318_500,t.currency,t.fixing,"draft"),
            (t.event,t.series,"already_settled_deposit",25_000,t.currency,t.fixing,"signed"),
            (t.event,t.series,"escrow",56_700,t.currency,t.fixing,"signed"),
        ],"csv",t.parent,"Treasury settlement")
        doc(3,r["correction"],f"Executed correction for {t.event}",{
            "event":t.event,"batch":t.series,"new_service_level_reduction":t.reduction,"currency":t.currency,
            "clearance_on_amended_assessment":t.corrected_clearance,"all_other_signed_terms_carried_forward":True,
        },"json",t.parent,"Accounts payable")
        doc(3,r["refund"],f"Receipt calendar {t.account} {t.series}",[
            ("event","batch","application","cutoff","status"),
            (t.event,t.series,"2026-09-22" if t.in_time else "2026-09-26","2026-09-24",
             "recorded" if t.in_time else "expired"),
            (t.event,"legacy","2026-09-19","2026-09-24","recorded"),
        ],"csv",t.parent,"Revenue collection")
        doc(4,r["certificate"],f"Bank certificate {t.event}",{
            "event":t.event,"batch":t.series,"beneficial_party":t.supplier,"receiving_desk":t.recipient,
            "certificate":"certified" if t.certified else "provisional",
        },"json",t.recipient,"Provision control")
        doc(5,r["notice"],f"Receipts review {t.ticket}",{
            "ticket":t.ticket,"date":"2027-03-31","authority":t.parent,
            "request":"Reconcile booked gross, WHT and VAT to original authority, amendment, deadline and signed receipts.",
        },"json",t.parent,"Joint examination")
