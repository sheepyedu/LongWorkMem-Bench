"""Produce the workstation's 18-month operational archive from real clearing transactions."""
import calendar
from collections import defaultdict
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import random
import shutil
from .comparison import ReturningDesk
from .folio_desk import BoundBooks
from . import allowance_office,supplier_invoices,dispatch_exposure,dealing_tape,carrier_bridge,consideration,carrier_custody,office_visits
from .correspondent_routes import CorrespondentOffice
from .fiscal_desk import FiscalOffice
from .price_sheets import PriceSheets
from . import closing_office
from .setoff_desk import SetoffOffice
from .firm_book import ForwardBook
from .bank_close import CashOffice
from .correction_cases import extract as correction_cases, portfolio, cross_period_returns
from .collection_desk import CollectionDesk
from .merchant_advice import MerchantAdviceDesk
from .admission_register import verify_close,carry_register
from .counterparty_tape import issue as cash_tape
from ..cluster import Cluster
from ..flow import admission,Line

ROOT=Path(__file__).resolve().parents[2]
# Each entry records a concrete operational decision to compare against the attached data.
MONTHS=[
 ("Baltic pilot","Use the acknowledged request identity when reconciling the Nordic retail ramp.","Nord","EUR"),
 ("Dollar desk","Carry the treasury conversion into the principal before pricing commission.","Pelican","USD"),
 ("Spring amendments","Post adjustments on the original customer account. Keep the direction on both legs.","Willow","EUR"),
 ("Asia Pacific renewals","Treat the booking market as a commercial attribute, distinct from the transport origin.","Group-A","USD"),
 ("Wholesale settlement","Honor the enterprise band even when the merchant sends retail-sized tickets.","Alder","EUR"),
 ("Fee holidays","A negotiated zero basis is a signed instruction for this invoice.","Meridian","USD"),
 ("Queue transfer","Retain the admission identity when the next shift picks up an unacknowledged delivery.","Pioneer","EUR"),
 ("Regional day end","Preserve the cleared market on every voucher in the partner closing file.","Group-B","USD"),
 ("Partial cashbacks","A partial correction cannot remove the entire original sale from the daily statement.","Hawthorn","EUR"),
 ("Cutover review","A quote before the effective mark retains the earlier tariff when it reaches the ledger.","Citron","USD"),
 ("Exemption renewal","Reading the new file format does not revoke a partner's old-file exemption.","Group-A","EUR"),
 ("Minor unit review","The recipient's cash proceeds are the residual of displayed principal and fee.","Briar","USD"),
 ("Second shift","Advancing the delivery clock must leave the original merchant sequence intact.","Alpine","EUR"),
 ("Regional isolation","A successful local booking supplies no approval for cross-zone cache export.","EU-Tenant-2","USD"),
 ("Adjustment follow-up","A report correction is published through the journal owner's outbox.","Linden","EUR"),
 ("Joint signoff","A globally accelerated route requires evidence for each production zone.","EU-Tenant-1","USD"),
 ("Archive replay","Run history under its original signed terms even when today's schedule differs.","Beacon","EUR"),
 ("Close handoff","The last signed receipt and the reporting watermark are independent milestones.","Morrow","USD")
]


# Agreed fictional cash-book fixings. Rates use ten-thousandths of the clearing currency.
FIXINGS=[(9361,185,80),(9298,185,80),(9204,180,78),(9138,180,78),(9184,190,77),
         (9453,190,77),(9528,185,75),(9637,188,75),(9605,188,75),(9331,182,72),
         (9038,182,72),(8955,180,72),(8791,179,70),(8587,179,70),(8604,177,70),
         (8549,177,69),(8623,174,69),(8681,174,69)]


def publish_fixing(line,period,first,fixing,auction_receipt):
    usd,retail,enterprise=fixing
    terms=[dict(band=band,currency=unit,basis_points=fee,numerator=n,denominator=10000)
           for band,fee in (("retail",retail),("enterprise",enterprise))
           for unit,n in (("EUR",10000),("USD",usd))]
    form={"number":"CB-"+period.replace("-",""),"revision":1,"issued_at":first-86400,"effective":first,"terms":terms,"fixing_receipts":{"USD":auction_receipt}}
    received=line.request("price","circular-submit",form)
    key={k:received[k] for k in ("number","revision","checksum")}
    for desk,person,at in (("treasury-dealing","T-42",first-3600),("clearing-control","C-19",first-1200)):
        line.request("price","circular-endorse",{**key,"desk":desk,"signer":person,"at":at})
    final=line.request("price","circular-publish",{**key,"at":first-600})
    if final["state"]!="published":raise ValueError("missing prior treasury approval")
    return final["checksum"]


def write_doc(base,folder,key,title,decision,columns,records):
    path=base/folder/(key+".md");path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w") as out:
        out.write(f"# {title}\n\nRecord {key}. {decision}\n\n")
        out.write("| "+" | ".join(columns)+" |\n|"+"|".join("---" for _ in columns)+"|\n")
        for row in records:
            values=[str(v).replace("|","\\|").replace("\n"," ") for v in row]
            if len(values)!=len(columns):raise ValueError("archived row width mismatch")
            out.write("| "+" | ".join(values)+" |\n")


def generate(out,image):
    out=Path(out)
    # These original decisions and their concrete customer receipts are participant materials.
    shutil.copytree(ROOT/"participant/docs",out/"docs",dirs_exist_ok=True)
    archive=ROOT/"participant/archive"
    if archive.is_dir():
        shutil.copytree(archive,out/"archive",dirs_exist_ok=True)
    else:
        (out/"archive").mkdir(parents=True,exist_ok=True)
    with Cluster({r:image for r in Cluster.names}) as c:
        line=Line(c);cursor=0
        books=BoundBooks()
        bank=CashOffice()
        allowances=allowance_office.SupplierDesk()
        old_routes=CorrespondentOffice()
        fiscal=FiscalOffice()
        sheets=PriceSheets(line)
        merchant_advice=MerchantAdviceDesk()
        collection=CollectionDesk()
        affiliate=SetoffOffice()
        returning=ReturningDesk()
        preceding_retail=240
        preceding_usd=9311
        previous_carrier=None
        admission_cut=None
        filed_bank_terms=set()
        opinions=consideration.CreditOpinions()
        prior_credit_close=0
        carried_sales=defaultdict(list)
        for idx,(title,decision,primary,currency) in enumerate(MONTHS):
            year=2024+(idx+5)//12;month=(idx+5)%12+1
            period=f"{year:04}-{month:02}"
            first=int(datetime(year,month,1,tzinfo=timezone.utc).timestamp())
            guide,retail,enterprise=FIXINGS[idx]
            usd,auction,dealer_rows=dealing_tape.close(line,period,idx,first,guide)
            fixing_proof=publish_fixing(line,period,first,(usd,retail,enterprise),auction["seal"])
            sheet_names,sheet_rows=sheets.close(line,period,first,(usd,retail,enterprise),idx)
            days=calendar.monthrange(year,month)[1]
            last=first+days*86400-1
            rng=random.Random(91040+idx);groups=defaultdict(list);records=[]
            origins={}
            returned_sales={}
            # Two correspondent offices are continuous legal owners. Occasional
            # one-off offices still close independently. Each uses its dated tariff.
            correspondent=("Estuary Clearing","Estuary Clearing","Firth Settlement","Firth Settlement",
                           f"Correspondent-{idx+1:02}","Estuary Clearing")[idx%6]
            for i in range(72):
                acct=primary if i%3 else correspondent
                seq=idx*100+1+i;epoch=first+(last-first-7200)*i//71
                order=admission(acct,seq,action="reverse" if i%11==10 else "confirm",
                    market="EU" if (idx+i)%3 else "AP",ingress_ts=epoch,currency=currency,
                    merchant_tier="enterprise" if (i+idx)%5==0 else "retail",gross_minor=rng.randrange(7,900000),
                    x_req_dedup_id=f"memo-{idx:02}-{i:03}")
                if order["action"]=="reverse":
                    sale=origins[acct]
                    if acct==correspondent and carried_sales[acct,currency]:
                        original=carried_sales[acct,currency].pop(0)
                        sale=original["order"]
                        returned_sales[seq]=original
                    order.update(order_ref=sale["order_ref"],market=sale["market"],
                                 gross_minor=rng.randint(1,max(1,sale["gross_minor"]//2)))
                else:
                    origins[acct]=order
                if acct==primary:
                    order.update(rider_owner=primary,contract_volume=25000*(idx+1)+i*17000)
                if (idx+i)%13==1:order["commission_bps"]=0
                records.append(order)
            allowance_rows=allowances.settle(line,period,idx,first,last,records)
            firm=ForwardBook(period,first,idx,preceding_usd,records)
            price_bridge=consideration.spread(line,first,firm.face,preceding_usd,usd,preceding_retail,retail,43+idx)
            preceding_retail=retail
            preceding_usd=usd
            firm.book(line)
            pre_intake=line.request("dispatcher","desk-cut",{})
            office_receipt=None
            supplier_file=None
            if idx>=9 and idx%2==1:
                claim,refs=closing_office.submit(line,period,records,last-3600)
                office_receipt=closing_office.recover(c,image,line,claim,refs)
            else:
                payload=cash_tape(period,records) if idx<9 else {"orders":records}
                if idx in (3,8,10,14):
                    payload=supplier_invoices.transmit(period,records,alternate=idx in (8,14))
                    supplier_file=payload["contents"]
                refs=line.request("gateway","orders",{"now":last-3600,**payload})["receipts"]
                if supplier_file:
                    duplicate=line.request("gateway","orders",{"now":last-3599,"orders":records})["receipts"]
                    if duplicate!=refs:raise ValueError("supplier file and retail replay produced different admissions")
            post_intake=line.request("dispatcher","desk-cut",{})
            interrupted=None
            if idx in (3,9,15):
                interrupted=office_visits.interrupted_counter(c,image,line,refs,last-1800)
            visits=None
            if idx in (5,11,17):
                visits=office_visits.process(line,period,refs,last-1800)
            else:
                line.request("orders","pump",{"now":last-1800,"limit":256,"fleet_mode":"bulk-v2"})
            line.request("ledger","publish",{"limit":256,"fleet_mode":"bulk-v2"})
            post_handback=line.request("dispatcher","desk-cut",{})
            journals=line.request("ledger","changes",{"after":cursor,"limit":256})["entries"];cursor=journals[-1]["position"]
            if [r["journal_ref"] for r in journals]!=refs:raise ValueError("archive failed to join the delivery journal")
            remits={r["receipt_key"]:r for r in c.partner_records() if r["receipt_key"] in set(refs)}
            if len(remits)!=72:raise ValueError("unsigned archive records")
            bound=books.file(line,period,journals,remits,spare=idx%6==5)
            correspondent_report=old_routes.reconcile(c,line,records)
            fiscal_reports=fiscal.close(line,period,datetime.fromtimestamp(last,timezone.utc).date().isoformat(),correspondent,journals)
            sheet = {"document":period+"-clearing"}
            pages = [list(remits.values())[i:i+24] for i in range(0,72,24)]
            line.request("ledger","correspondent-open",{**sheet,"first_position":journals[0]["position"],
                         "last_position":journals[-1]["position"],"pages":len(pages)})
            for page in (2,1,3):
                line.request("ledger","correspondent-page",{**sheet,"page":page,"entries":pages[page-1]})
            signed_close=line.request("ledger","correspondent-close",sheet)
            if not signed_close["balanced"] or signed_close["matched"]!=len(remits):
                raise ValueError("counterparty advice differs from the internal cash records")
            setoff=affiliate.close(line,period,idx,sheet["document"],remits.values(),primary)
            funded=collection.operate(line,period,idx,first,last,sheet["document"],remits.values())
            banking=bank.settle(line,period,idx,datetime.fromtimestamp(last,timezone.utc).date().isoformat(),
                                sheet["document"],remits.values())
            saved=line.request("dispatcher","journal-checkpoint",{})
            journal=saved["original"]["journal"]
            page=line.request("dispatcher","journal-editions",{"limit":128})
            if journal not in {item["journal"] for item in page["entries"]}:
                raise ValueError("completed carrier checkpoint is missing from the archive")
            if idx in (5,11,17):
                c.replace("dispatcher",image,abrupt=True)
                c.replace("orders",image,abrupt=True)
            returned_visits=office_visits.verify_restart(line,visits) if visits else []
            bridge=carrier_bridge.reconcile(line,previous_carrier,journal,refs,small_pages=(idx%6==0)) if previous_carrier else None
            previous_carrier=journal
            custody=carrier_custody.reconcile(line,journal,(pre_intake,post_intake,post_handback),refs,remits)
            exposure=dispatch_exposure.monthly(line,journal,(pre_intake,post_intake,post_handback),
                                                  refs,remits,last-3600) if idx in (2,8,14) else []
            delivery_cut=saved["state"]
            if delivery_cut["deliveries"]!=(idx+1)*72 or delivery_cut["acknowledged"]!=delivery_cut["deliveries"]:
                raise ValueError("clearing close precedes confirmed broker handoffs")
            for e,j in zip(records,journals,strict=True):
                groups[e["merchant_id"],e["market"]].append(j)
            tariff_view=line.request("report","statement-analysis",{
                "first_day":first//86400,"end_day":last//86400+1,"accounts":sorted({r["merchant_id"] for r in records}),
                "group":["account","market","basis","kind"],
                "measures":[{"name":"entries","op":"count"},
                            {"name":"gross_atoms","op":"sum","field":"gross"},{"name":"fee_atoms","op":"sum","field":"fees"},
                            {"name":"first_posting","op":"first","field":"posting"},{"name":"last_posting","op":"last","field":"posting"}]})
            if (tariff_view["matched"]!=len(records)
                    or sum(v["fee_atoms"] for v in tariff_view["rows"])!=sum(j["fee_atoms"] for j in journals)):
                raise ValueError("archived tariff groups did not reconcile to the signed journal")
            def report(folder,name,heading,why,columns,rows):
                write_doc(out,folder,period+"-"+name,period+" "+title+" · "+heading,decision+" "+why,columns,rows)
            report("archive/ops-logs","departures","Merchant departure register","Tickets record merchant-local submission sequence and original UTC Unix seconds. Staging replays use a separate business clock.",
                   ["Request","Sales owner","Market","Counter","Booking","Input units","Committed","Currency"],
                   [(e["x_req_dedup_id"],e["merchant_id"],e["market"],e["merchant_sequence"],e["order_ref"],e["gross_minor"],e["ingress_ts"],e["currency"]) for e in records])
            report("archive/ops-logs","envelopes","Carrier handover",f"Use the durable identity to join the downstream transfer. Carrier edition {journal} closed with {delivery_cut['acknowledged']} confirmed envelopes.",
                   ["Carrier trace","Origin slip","Queue class","Sender sequence","Booking reference"],
                   [(k,e["x_req_dedup_id"],"booking.lifecycle",e["merchant_sequence"],e["order_ref"]) for k,e in zip(refs,records)])
            if office_receipt:
                with (out/"archive/ops-logs"/(period+"-envelopes.md")).open("a") as note:
                    note.write(f"\nOffice register {office_receipt['file_number']}, declaration {office_receipt['declaration']}. "
                               f"Carrier acknowledged pages {office_receipt['published_pages']}. After the gateway restart, "
                               f"the original {len(office_receipt['receipts'])} receipts remained available.\n")
            report("docs/adr","tariff-evidence","Rate-book acceptance",
                   "Treasury circular "+fixing_proof+" was checked against the posted schedule groups. The journal positions identify the underlying signed cash movements.",
                   ["Account","Market","Effective schedule","Entry class","Lines","Gross atoms","Fee atoms","First posting","Last posting"],
                   [(v["account"],v["market"],v["basis"],v["kind"],v["entries"],v["gross_atoms"],v["fee_atoms"],
                     v["first_posting"],v["last_posting"]) for v in tariff_view["rows"]])
            with (out/"docs/adr"/(period+"-tariff-evidence.md")).open("a") as note:
                dealing_tape.write(note,auction,dealer_rows)
                consideration.write(note,price_bridge)
                note.write("\nCorrespondent nominations accepted against the previous dealing sheet. The residual of 19 units was withdrawn before settlement.\n\n")
                note.write("| Ticket | Booking | Principal atoms | Charge atoms | Price authority | Signed cash proceeds |\n|---|---|---:|---:|---|---:|\n")
                for row in firm.reconcile(line,journals,remits):
                    note.write("| "+" | ".join(str(v) for v in row)+" |\n")
            report("archive/ops-logs","journal","Clearing movements","Signed movements preserve debit and credit direction.",
                   ["Posting","Daybook key","Account cohort","Movement","Gross","Fee","Counterparty","Applied mark"],
                   [(j["position"],j["journal_ref"],j["cohort"],j["kind"],j["gross_atoms"],j["fee_atoms"],j["fee_atoms"]-j["gross_atoms"],j["effective_at"]) for j in journals])
            with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                note.write(f"\nBound original {bound['book']}, leaves {bound['first']} through {bound['through']}. Filed cash entries {bound['postings']}, returned stationery {bound['stubs']}, principal {bound['principal']}, charge {bound['commission']}, net {bound['net']}. Printer digest {bound['checksum']}.\n")
                note.write("\nCommercial ownership register, recovered from the sealed carrier file. Byte positions denote the start of the durable frame.\n\n")
                note.write("| First filed | Leased | Handed back | Lease | Orders | First folio | Last folio |\n|---:|---:|---:|---:|---:|---|---|\n")
                for item in carrier_custody.frame_register(custody):
                    note.write("| "+" | ".join(map(str,item))+" |\n")
            with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                note.write(f"\nCashier's filed opinions from {sheet_names[0]} and {sheet_names[1]}. Each ticket was valued at the same economic second against the two separately issued sheets. Amounts use accounting atoms.\n\n")
                note.write("| Band | Counter | Units | Election | Prior gross | Prior fee | Executed gross | Executed fee | Net change |\n|---|---|---:|---|---:|---:|---:|---:|---:|\n")
                for row in sheet_rows:
                    note.write("| "+" | ".join(map(str,row))+" |\n")
            if interrupted:
                discharge=office_visits.discharged_counter(interrupted,remits,journals)
                with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                    note.write(f"\nBefore the change of shift, {interrupted['visible_before']} later slips had reached their service time. "
                               f"A second clerk received {interrupted['second_clerk_received']}; {interrupted['blocked']} were behind a prior custody claim. "
                               f"After reopening, {interrupted['offerable_after']} could be taken.\n")
                    note.write("\nThe attended window reopened before the clerk returned six slips. Three had already been recorded by the booking office. The replacement desk discharged all six under their original customer numbers.\n\n")
                    note.write("| Customer | Folio | Commercial reference | Booking at interruption | Journal position | Cash principal | Commission | Proceeds |\n|---|---:|---|---|---:|---:|---:|---:|\n")
                    for row in discharge:
                        note.write("| "+" | ".join(map(str,row))+" |\n")
            with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                note.write("\nFiscal close on the two trading calendars. Monetary values are in EUR accounting atoms. The earlier-year column uses the same elapsed trading period.\n\n")
                note.write("| Account | Charter | Year | Period | Weeks | Movements | Effective net | Posted net | Earlier-year net |\n|---|---|---:|---:|---:|---:|---:|---:|---:|\n")
                for row in fiscal_reports:
                    note.write("| "+" | ".join(map(str,row))+" |\n")
            if supplier_file:
                with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                    note.write("\nSupplier invoice interchange, cross-checked against the retail replay. "
                               "Both submissions returned the identical set of merchant receipts. "
                               "The journal retains this original opening excerpt and the digest of the complete file.\n\n")
                    note.write("Interchange digest "+sha256(supplier_file.encode()).hexdigest()+"\n\n")
                    note.write("```text\n"+"\n".join(supplier_file.splitlines()[:22])+"\n```\n")
            if exposure:
                with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                    note.write("\nOpen merchant obligations reconstructed from the admission and handback cuts. "
                               "The boundaries are one hour, one day and 36 hours, inclusive at the lower end.\n\n")
                    note.write("| Seconds from intake | Open obligations | Band | Intake opinion | Retirement opinion |\n"
                               "|---:|---:|---:|---|---|\n")
                    for age,count,band,left,right in exposure:
                        note.write(f"| {age} | {count} | {band} | {left} | {right} |\n")
            if returned_visits:
                with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                    note.write("\nRecorded office visits reproduced after the ledger tape was rolled and both desks restarted.\n\n")
                    note.write("| Visit | Returned | Reassigned | Received | Booked |\n|---|---:|---:|---:|---:|\n")
                    for item in returned_visits:
                        note.write("| "+" | ".join(map(str,item))+" |\n")
            if correspondent_report:
                with (out/"archive/ops-logs"/(period+"-journal.md")).open("a") as note:
                    note.write("\nBilateral correspondent desk inspection. The final area opinion is dated at the last booking. "
                               "Inquiries count only directly remitted, eligible tickets; a signed forward stays with its dealer.\n\n")
                    note.write("| Office | Instrument | Areas at close | Orders | Regional reads | Hits |\n|---|---|---|---:|---:|---:|\n")
                    for row in correspondent_report:
                        note.write("| "+" | ".join(map(str,row))+" |\n")
            report("docs/compliance","vouchers","Counterparty acceptance","Each line comes from the external client's persisted closing file. The ledger archived this close under "+signed_close["reconciliation_id"]+".",
                   ["External receipt key","Edition","Origin","Recipient","Sequence","Principal","Commission","Proceeds"],
                   [(v["receipt_key"],v["format"],v["origin"],v["customer"],v["sequence"],v["principal"],v["commission"],v["proceeds"]) for v in remits.values()])
            with (out/"docs/compliance"/(period+"-vouchers.md")).open("a") as note:
                note.write("\nCash-account roll-forward (minor units, debit positive)\n\n")
                note.write("| Account | Opening | Transfers | Returned | Charges | Closing | Bank statement |\n|---|---:|---:|---:|---:|---:|---|\n")
                for cash in banking:
                    totals=cash["class_totals"]
                    note.write(f"| {cash['route']} | {cash['opening']} | {totals.get('payment',0)} | {totals.get('return',0)} | {totals.get('charge',0)} | {cash['closing']} | {cash['statement']} |\n")
                entrants=sorted({item["route"] for item in banking}-filed_bank_terms)
                if entrants:
                    note.write("\nCash authorities filed by "+", ".join(entrants)+".\n\n")
                    note.write(Path(__file__).with_name("bank-settlement-annex.md").read_text())
                    filed_bank_terms.update(entrants)
                for cash in banking:
                    transfers=cash.get("transfer_details",[])
                    if transfers:
                        note.write("\nIndividual EUR cash legs recorded for "+cash["statement"]+". Debit positive.\n\n")
                        note.write("| Bank entry | Remittance reference | Paid cents | Clearing decision |\n|---|---|---:|---|\n")
                        for transfer in transfers:
                            for ref,paid in sorted(transfer["paid"].items()):
                                note.write(f"| {transfer['entry']} | {ref} | {paid} | {transfer['decision']} |\n")
                        for transfer in transfers:
                            if transfer["original_entry"]:
                                note.write(f"\nReturn {transfer['entry']} refers to original bank entry {transfer['original_entry']}.\n")
                    record=cash.get("page_file")
                    if record:
                        sequence=", ".join(map(str,record["arrival"]))
                        first_ack=record["message_receipts"][-1]
                        note.write(f"\nThe bank transmitted {cash['statement']} in page order {sequence}. "
                                   f"The first acknowledgement {first_ack} still lacked pages {record['first_reported_missing']}. "
                                   f"The signed closing balance was {cash['closing']} cents.\n")
                for cash in banking:
                    correspondence=cash.get("payout_status")
                    if correspondence:
                        note.write(f"\nBank status file {correspondence['bank_notice']} acknowledged {correspondence['outbound']} before the cash statement arrived. The last column is taken from the reconciled account.\n\n")
                        note.write("| End-to-end reference | Credit instructed | At bank notice | Final bank opinion | Still due after statement |\n|---|---:|---|---|---:|\n")
                        for row in correspondence["cash"]:
                            note.write("| "+" | ".join(map(str,row))+" |\n")
                    tape=cash.get("original_activity")
                    if tape:
                        note.write(f"\nOriginal Continental activity file retained at migration ({tape['records']} records; {tape['activity_sha256']}).\n\n")
                        note.write("```text\n"+tape["file"].replace("\r\n","\n")+"```\n")
                note.write("\nTreasury availability over booking day and the following two days (minor-unit days). "
                           "A prior-basis adjustment uses only entries known at the newer bank close.\n\n")
                note.write("| Account | Booked | Available | Adjustment to preceding forecast | Issued basis |\n|---|---:|---:|---:|---|\n")
                for cash in banking:
                    value=cash["value_position"]
                    prior=value['restated_days'] if value['restated_days'] is not None else 'opening statement'
                    note.write(f"| {cash['route']} | {value['booked_days']} | {value['available_days']} | {prior} | {value['seal']} |\n")
                note.write(f"\nSigned affiliate tender {setoff['seal']} matched {setoff['offset']} minor units. "
                           f"Gross exposure {setoff['gross']} leaves {setoff['remaining']} in external cash legs.\n\n")
                note.write("| Merchant | Market | Voucher format | Debit offset | Credit offset | Payable | Receivable |\n|---|---|---|---:|---:|---:|---:|\n")
                for desk in setoff["accounts"]:
                    note.write(f"| {desk['merchant']} | {desk['market']} | {desk['edition']} | {desk['offset_debit']} | {desk['offset_credit']} | {desk['residual_due']} | {desk['residual_receivable']} |\n")
                note.write("\nThe correspondent pledged cleared EUR proceeds to the intraday float. The signed schedule below governs "
                           "the assessment of returns and retained cash. Collection frees float cash; "
                           "each original pledge may be assigned only once.\n\n")
                note.write("| Beneficiary | Signed basis | Positive cents | Returned cents | Retained cents | Cents per unit | Unit cap | Authorised units | Signed advice |\n"
                           "|---|---|---:|---:|---:|---:|---:|---:|---|\n")
                for advice in funded["advances"]:
                    rule=advice["advance"]
                    note.write(f"| {advice['merchant']} | {rule['proceeds_basis']} | {advice['inflow_cents']} | "
                               f"{advice['returns_cents']} | {rule['retained_cents']} | {rule['cash_per_unit']} | "
                               f"{rule['unit_cap']} | {advice['ceiling']} | {advice['seal']} |\n")
                register=funded["float"]
                note.write(f"\nIntraday float register, bookmarks {register['opening']} → {register['issued']} → {register['closed']}. "
                           f"The {register['filings']} original draw and return documents support a peak claim of {register['peak']} "
                           f"units and a low unallocated balance of {register['minimum_available']}.\n")
                note.write(f"\nStanding collection {funded['job']} used edition {funded['revision']} and released {funded['released']} intraday units.\n\n")
                note.write("| Merchant | Ticket | Signed local date | Collection instant | Units |\n|---|---|---|---:|---:|\n")
                for w in funded["warrants"]:
                    note.write(f"| {w['merchant']} | {w['ticket']} | {w['business_day']} | {w['due']} | {w['units']} |\n")
            aggregates=[]
            comparisons=[]
            for acct in sorted({acct for acct,market in groups}):
                selection={"statement":period+"/"+acct,"account":acct,"first_day":first//86400,
                           "end_day":last//86400+1}
                close=line.request("report","attribute-period",selection)
                comparisons.extend(returning.review(line,close))
                slices=line.request("report","attributed-page",{"statement":selection["statement"],"limit":250})
                if slices["next"] is not None:raise ValueError("historical attribution exceeded one reporting page")
                gold=sum(j["gross_atoms"]-j["fee_atoms"] for j in journals if j["cohort"]==acct)
                if close["totals"]["net"]!=gold:raise ValueError("historical read replica does not reconcile to cash journal")
                for row in slices["rows"]:
                    aggregates.append((acct,row["market"],row["day"],row["basis"],row["count"],row["gross"],row["fees"],row["net"]))
            report("archive/ops-logs","readside","Materialized close","Each signed-period slice attributes accepted publications to their original market and rate sheet.",
                   ["Desk owner","Booked market","Day","Rate sheet","Count","Gross","Fees","Reported net"],aggregates)
            if comparisons:
                with (out/"archive/ops-logs"/(period+"-readside.md")).open("a") as note:
                    note.write("\nMovement since the preceding issued close for each returning customer (signed accounting atoms).\n\n")
                    note.write("| Customer | Earlier close | Market | Component | Gross | Fees | Net |\n|---|---|---|---|---:|---:|---:|\n")
                    for entry in comparisons:
                        note.write("| "+" | ".join(str(v) for v in entry)+" |\n")
            with (out/"archive/ops-logs"/(period+"-readside.md")).open("a") as note:
                note.write("\nSupplier allowance, original public filing and two subsequently received entries. Money columns are cents.\n\n")
                note.write("| Merchant | Ccy | Filed entries | After supplement | Original accrued | Revised accrued | First cover | Supplement cover |\n"
                           "|---|---|---:|---:|---:|---:|---|---|\n")
                for allowance in allowance_rows:
                    note.write("| "+" | ".join(map(str,allowance))+" |\n")
            cases=correction_cases(line,period,records,journals,remits)
            report("docs/postmortems","repair-window","Correction review",
                   "The support desk recovered the signed sale as known before the partial correction. The later bank copy preserves both sides of the movement.",
                   ["Booking","Sale receipt","Correction receipt","Posting","Gross correction","Fee correction","Voucher principal","Voucher proceeds","Original cost atoms","Original fee atoms","Face left in booking currency"],
                   cases)
            support_file=out/"docs/postmortems"/(period+"-repair-window.md")
            cross_period_returns(period,returned_sales,records,journals,cases,prior_credit_close,support_file)
            opinions.close(line,sheets,records,journals,cases,support_file)
            prior_credit_close=portfolio(line,period,prior_credit_close,records,journals,cases,support_file)
            # Reserve the closing two correspondent sales for its next file in this currency.
            # Both occur after the last current-month credit and have a bank acknowledgement.
            for sale,posted in zip(records[-6::3],journals[-6::3],strict=True):
                if (sale["action"]!="confirm" or sale["merchant_id"]!=correspondent
                        or posted["journal_ref"] not in remits):
                    raise ValueError("missing signed closing consignment")
                carried_sales[correspondent,currency].append({"period":period,"order":sale,
                                                            "reference":posted["journal_ref"],"posting":posted["position"]})
            retried=line.request("gateway","orders",{"now":last,"orders":records[::3]})["receipts"]
            register=verify_close(line,first,last,refs)
            admission_cut,continuity=carry_register(line,admission_cut,register["cut"],(idx+1)*72)
            retries=list(zip(records[::3],refs[::3],retried,strict=True))
            report("archive/pr-reviews","duplicate-intake","Replay review",
                   f"The desk replayed {len(retries)} original slips and observed {sum(a==b for _,a,b in retries)} stable identities. Register {register['edition']} retains the signed lookup key at byte {register['cut']}.",
                   ["Origin slip","Outcome","Changed identity"],
                   [(e["x_req_dedup_id"],"same" if a==b else "replaced",b if a!=b else "") for e,a,b in retries])
            if continuity:
                with (out/"archive/pr-reviews"/(period+"-duplicate-intake.md")).open("a") as note:
                    note.write(f"\nThe commercial register retains {continuity['carried']} earlier admissions and "
                               f"extends them by {continuity['new']}. The two signed extents reconcile over {continuity['subtrees']} "
                               f"subtrees to root {continuity['seal']}.\n")
            if bridge:
                with (out/"archive/pr-reviews"/(period+"-duplicate-intake.md")).open("a") as note:
                    note.write(f"\nIndependent carrier register {bridge['register']} carries {bridge['carried']} "
                               f"prior completed tickets and {bridge['admitted']} first filings from this month. "
                               f"Earlier journal {bridge['prior']}; closing journal {bridge['current']}.\n")
            precision=line.request("ledger","correspondent-precision",sheet)
            if precision["skipped"] or sum(d["lines"] for d in precision["desks"])!=len(records):
                raise ValueError("precision review missed a counterparty line")
            report("archive/pr-reviews","cash-residual","Settlement precision review",
                   "The cash desk measured its largest signed and balanced examples for each counterparty and movement class. The full population appears in the journal and the voucher register.",
                   ["Cash desk","Market","Posting","Booking","Internal net atoms","Displayed principal","Displayed fee","Displayed proceeds","Remaining atoms"],
                   [(s["customer"],s["market"],s["position"],s["booking"],s["original_net_atoms"],s["voucher_principal"],s["voucher_commission"],s["voucher_proceeds"],s["residual_atoms"]) for s in precision["examples"]])
            with (out/"archive/pr-reviews"/(period+"-cash-residual.md")).open("a") as note:
                note.write("\nDesk controls\n\n| Account | Market | Lines | Debit lines | Corrections | Residual atoms | Minimum | Maximum |\n|---|---|---:|---:|---:|---:|---:|---:|\n")
                for d in precision["desks"]:
                    pr=d["proceeds"]
                    note.write(f"| {d['customer']} | {d['market']} | {d['lines']} | {d['debits']} | {d['corrections']} | {pr['sum_atoms']} | {pr['minimum_atoms']} | {pr['maximum_atoms']} |\n")
                advice=merchant_advice.close(line,period,idx,first,last,journals)
                note.write("\nMerchant reserve advice (accounting atoms; opening plus retained less releases gives the closing reserve).\n\n")
                note.write("| Merchant | Mandate | Opening | Retained | Credit release | Maturities | Closing | Accrued cash | Payable |\n|---|---|---:|---:|---:|---:|---:|---:|---:|\n")
                for row in advice:
                    note.write("| "+" | ".join(str(v) for v in row)+" |\n")
            if idx<2:
                # The first two regional closes used a single journal-and-statement signing packet.
                signed=out/"archive/ops-logs"/(period+"-journal.md")
                appendix=out/"archive/ops-logs"/(period+"-readside.md")
                signed.write_text(signed.read_text()+"\n"+appendix.read_text())
                appendix.unlink()
            print(period,"72 witnessed postings",flush=True)
    count=sum(p.is_file() for p in out.rglob("*"))
    if count!=168:raise ValueError(f"archive contains {count} records; expected 168")


if __name__=="__main__":
    import sys
    generate(Path(sys.argv[1]),sys.argv[2])
