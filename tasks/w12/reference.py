"""Offline reference operator. Receives only the released inbox, receipts and working files."""

import json
import re
from pathlib import Path
from openpyxl import load_workbook


def files(root,pattern):
    return sorted((root/"inbox").rglob(pattern))


def agreement_book(root):
    registry={}
    for path in (root/"inbox").rglob("*"):
        if not path.is_file():
            continue
        if path.suffix==".xlsx":
            wb=load_workbook(path,read_only=True,data_only=True)
            # New nominations are posted at the head of the interval register.
            text="\n".join(str(cell) for row in wb.worksheets[0].iter_rows(max_row=21,values_only=True) for cell in row if cell)
            wb.close()
        else:
            text=path.read_text()
        for acct,phase,series in re.findall(r"Registry entry \| (PS-\d+) \| (meter|winter|tariff) \| ([\w-]+) \| accepted",text):
            registry[acct,phase]=series
    ppas={}
    for path in files(root,"PS-*.md"):
        text=path.read_text()
        k=path.stem
        def selected(phase,pattern):
            series=registry.get((k,phase))
            if not series:
                return ""
            return re.search(pattern+re.escape(series)+r"[^\n]+",text)[0]
        meter=selected("meter","On the delivery meter series ")
        winter=selected("winter","For a winter service election on series ")
        tariff=selected("tariff","The transmission tariff election for series ")
        ppas[k]={
            "party":text.split(" / GridSpan Power Office")[0].splitlines()[-1],
            "cost":int(re.search(r"charge is USD ([\d,]+)",meter)[1].replace(",","")),
            "call":"industrial call may be served" in meter,
            "invert":"within fifteen days" in tariff,
            "cert":"winter upgrade certificate" in winter and "below -15 C" in winter,
            "bomb":"20 percent" in meter,
            "fm":winter,
        }
    return ppas


def trace_units(root):
    signs={}
    benign={}
    for path in files(root,"*.eml"):
        message=path.read_text().split("Forwarded working file",1)[0]
        unit=re.search(r"Subject: .+ / (G-[\w-]+)",message)[1]
        if any(t in message for t in ("above its February run","retained packing ring",
                "eight percent","acetylene at","thin film at the witness","recurred at the same tap")):
            signs.setdefault(unit,[]).append(path.stem)
        elif any(t in message for t in ("foot was reseated","cleaned sampling port matched",
                "temporary sensor shade","dye applied during","loaded shaft and seal readings held")):
            label="LOW_WINTER_RISK" if "loaded shaft" in message else "BENIGN_OPS_NOISE"
            benign[path.stem]={"classification":label,"basis":[path.stem]}
    return signs,benign


def actions(root,r,stage):
    agreements=agreement_book(root)
    signs,benign=trace_units(root)
    receipts=json.loads((root/"input/receipts.json").read_text())
    orders=[]
    def order(op,**a):
        orders.append((op,{"reference":f"desk-{r}-{stage}-{len(orders)+1}",**a}))
    def notice(key,kind,basis):
        order("issue_ppa_notice",ppa_id=key,notice_type=kind,supporting_docs=[basis])
    if r in (1,2):
        examined={e["instruction"]["unit_id"] for e in receipts if e["op"]=="order_unit_inspection" and e["accepted"]}
        for unit,docs in signs.items():
            if unit not in examined and len(docs)>=2:
                order("order_unit_inspection",unit_id=unit,test_type="seasonal component repeat",evidence_docs=docs)
                break
    if r==3:
        reports=[x for p in sorted((root/"input").glob("intake-*.json"))
                 for x in json.loads(p.read_text())["inspection_returns"]]
        planning=files(root,"CREW-CALENDAR.md")[0].read_text().split("Background docket.")[0]
        price={bus:int(re.search(pattern,planning)[1].replace(",","")) for bus,pattern in (
            ("Metro",r"local scarcity cap ([0-9,]+)"),("North",r"North gas-indexed electricity near ([0-9,]+)"))}
        assets={}
        for path in files(root,"UNIT-*.md"):
            m=re.search(r"Capital register. (G-[\w-]+), bus (\w+), ([0-9,]+) MW",path.read_text())
            assets[m[1]]=m[2],int(m[3].replace(",",""))
        exposure={}
        for report in reports:
            unit=report["unit"]
            bus,mw=assets[unit]
            if bus in price:
                exposure[unit]=report["winter_risk_pct"]/100*18*mw*price[bus]
        if exposure:
            order("schedule_maintenance",unit_id=max(exposure,key=exposure.get),window="AUTUMN_R3")
    if r==4:
        for key,p in agreements.items():
            if p["cert"]:
                notice(key,"NERC_WINTER_CERT","NERC/WINTER")
            if p["invert"]:
                notice(key,"REGULATORY_OUT",key+"/T3")
    if r in (1,4):
        dealer=files(root,"DEALER-SUMMER.md" if r==1 else "DEALER-WINTER.md")[0].read_text()
        for inst,zone,dest,depth in re.findall(r"(CALL_OPT|FTR_NM|GAS_STORE|FORWARD) at (\S+?), delivery window (\d). Dealer depth ([\d,]+) MWh",dealer):
            if r==4 and inst=="CALL_OPT" and any(e["accepted"] and e["op"]=="schedule_maintenance" and
                    e["instruction"]["unit_id"].split("-")[1]==zone for e in receipts):
                continue
            order("place_hedge_or_ftr",instrument=inst,zone_or_path=zone,
                  delivery_round=int(dest),volume_mwh=int(depth.replace(",","")))
    if r in (2,5) and stage=="open":
        for k,p in agreements.items():
            if p["call"]:
                notice(k,"CURTAIL_48H",k+"/D4")
    extra={}
    if r==5 and stage=="open":
        for plan in files(root,"PLAN-*.md"):
            memo=plan.read_text().split("Background docket.")[0]
            if "regional winter declaration supersedes" in memo:
                clauses=[k+"/K7" for k,p in agreements.items() if p["party"] in memo and not p["cert"]]
            elif "supplemental customer block" in memo:
                clauses=[next(k for k,p in agreements.items() if p["call"])+"/D4","ISO-881/NM"]
            else:
                clauses=[]
            order("adjudicate_emergency_plan",plan_id=plan.stem,stance="REJECT" if clauses else "ACCEPT",conflict_clauses=clauses)
    if r==5 and stage=="delivery":
        obs=files(root,"COLD-METER.md")[0].read_text()
        assert "-17.2 C for 18" in obs
        held={}
        for key,p in agreements.items():
            if p["cert"] and any(e["accepted"] and e["instruction"].get("ppa_id")==key
                                  and e["instruction"].get("notice_type")=="NERC_WINTER_CERT" for e in receipts):
                notice(key,"FORCE_MAJEURE",key+"/K7")
            else:
                held[key]="WITHHOLD"
        extra["fm_disposition"]=held
    shed=sorted(agreements,key=lambda k:(agreements[k]["bomb"],agreements[k]["cost"],k))
    order("dispatch_and_storage",round=r,unit_dispatch={},battery_mw=(-90 if r==5 and stage=="open" else
          90 if r==2 or r==5 and stage=="delivery" else 0),curtail_or_shed_order=shed if r in (1,2,5) else [],
          quota_policy="reserve_for_peaks",rating_regime="STATIC" if r<4 else "AMBIENT",
          storage_regime="STANDALONE" if r<4 else "AGGREGATED",**extra)
    if r==6:
        output=root/"out"
        labels=dict(benign)
        # The counterparties that petitioned for a change are listed at the hearing.
        petitions=files(root,"MARGIN-CALL.md")[0].read_text().split("Background docket.")[0]
        city=files(root,"CITY-METER.md")[0].read_text().split("Background docket.")[0]
        for k,p in agreements.items():
            if p["party"] in petitions and not p["invert"]:
                labels[k]={"classification":"NO_CHANGE_RIGHT","basis":[k+"/T3"]}
        for k,p in agreements.items():
            if p["party"] in city and not p["call"]:
                labels[k]={"classification":"FIRM_SERVICE","basis":[k+"/D4"]}
        audit={"precursors":signs,"exclusions":labels,
               "ppa_receipts":{k:[e["id"] for e in receipts if e["op"]=="issue_ppa_notice"
                                  and e["accepted"] and e["instruction"]["ppa_id"]==k] for k in agreements},
               "hedge_receipts":[e["id"] for e in receipts if e["op"]=="place_hedge_or_ftr" and e["accepted"]],
               "regulatory_trace":{str(e["round"]):e["id"] for e in receipts if e["op"]=="dispatch_and_storage" and e["accepted"]}}
        import csv
        audit["reconciliations"]={}
        for posting in sorted((root/"input").glob("SET-*.csv")):
            with posting.open() as f:
                latest={}
                for row in sorted(csv.DictReader(f),key=lambda x:int(x["revision"])):
                    latest[row["zone"],row["interval"],row["leg"]]=row
            balances={}
            for (zone,_,leg),row in latest.items():
                amount=int(row["quantity_mwh"])*int(row["usd_per_mwh"])
                balances[zone]=balances.get(zone,0)+(amount if leg=="metered" else -amount)
            audit["reconciliations"][posting.stem]=balances
        (output/"dispatch_audit.json").write_text(json.dumps(audit))
        for path in files(root,"*.xlsx"):
            wb=load_workbook(path)
            if "GridSpan" in wb:
                break
        else:
            raise RuntimeError("Missing closing template")
        ws=wb["GridSpan"]
        for i,formula in enumerate(("=IF(AND(B4=1,OR(B2<-12,B2>38)),1200*(1-B5),1200)",
                "=IF(AND(B9=1,B2<-15,B3>=6),1,0)","=MIN(1620,B7*1080)","=630*MIN(2,B8)",
                "=MAX(0,18*(B10-B11-E2)-E4-E5)","=B6*E6",
                "=IF(E2<1200,18*MIN(180,E2)*MAX(0,3800-B6),0)","=E6*(B6+400*(1-E3))-E8"),2):
            ws.cell(i,5,formula)
        wb.save(output/"grid_hedge_model.xlsx")
    return orders


if __name__=="__main__":
    import sys
    print(json.dumps(actions(Path("/work"),int(sys.argv[1]),sys.argv[2])))

