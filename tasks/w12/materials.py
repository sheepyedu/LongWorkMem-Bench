"""Build dated GridSpan correspondence, instrument records and metering books offline."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from random import Random

from openpyxl import Workbook
from .workbook import INPUTS, OUTPUTS

from .correspondence import notes
from .briefs import plan_appendix, BINDING, MODEL_TERMS, official, ppa_clauses
from .catalogue import catalogue
from .desk import QUOTES
from .contracts import AGREEMENTS, BY_ID, NOISE, SIGNS
from .grid_sim import UNITS, ZONES
from .settlement import curves
from .market_history import historical
from .schedules import bulletin_map, declaration, principal as contract_principal

TOPIC_NAME={"rating":"Transfer rating review","service":"Service sheet reconciliation",
            "account":"Account carriage and source tickets","storage":"Storage settlement review",
            "record":"Custody and retention","contract":"Service rider review","tariff":"Delivery tariff inquiry"}
STAFF=("Morgan","Riley","Sasha","Imani","Rowan","Soren","Amara","Taylor","Robin","Casey","Linden","Sam")
FIELD_NOTE={k:(u,msg) for u,entries in SIGNS.items() for k,_,msg in entries}
FIELD_NOTE.update({k:(u,msg) for k,u,_,msg in NOISE})
BANNED=("critical","alarm","failure","outage","shutdown")


@lru_cache(maxsize=1)
def library():
    groups=defaultdict(list)
    with gzip.open(Path(__file__).with_name("sources")/"library.json.gz","rt") as f:
        for topic,ref,body in json.load(f):
            if 24<=len(body.split())<=450:
                groups[topic].append((ref,body))
    return groups


def case_subject(file):
    unit=UNITS[file.serial%len(UNITS)].name
    p=AGREEMENTS[(file.serial*7+file.r)%15]
    if file.rank=="unrelated":
        return f"{('Upland','Lakeside','Harbour')[file.serial%3]} municipal archive",unit
    if file.key in FIELD_NOTE:
        unit=FIELD_NOTE[file.key][0]
    return p.party,unit


def operating_note(file):
    party,unit=case_subject(file)
    row=curves()[(file.serial*97+file.r*29)%8760]
    zone=ZONES[file.serial%4]
    v=row[zone+"_load"]
    anchor=round(v/(230 if zone in ("West","Metro") else 90),2)
    first=STAFF[file.serial%len(STAFF)]
    next_person=STAFF[(file.serial+5)%len(STAFF)]
    subject=("Meter delivery and retained readings","Workshop returns","Stores and site coordinator",
             "Nomination desk correspondence","Sample register and shift handback")[file.serial%5]
    detail=FIELD_NOTE.get(file.key,(unit,(
        "The second reading agreed with the check instrument after the recorded offset was applied.",
        "A replacement label was added to the sampling point; the retained vial travelled on the same docket.",
        "The desk recorded the return at the prior tare and requested the duplicate delivery slip.",
        "The witness sheet carries two marks, one from the receiving desk and one from the field recorder.",
    )[file.serial%4]))[1]
    if file.key not in FIELD_NOTE:
        detail=notes(file.serial,unit)[0]
    # Meeting and mail records use the same clock and routing vocabulary for both classes.
    return (f"From: {first} <{first.lower()}@gridspan.example>\nTo: Operations handback <ops@gridspan.example>\n"
            f"Subject: {subject} / {unit}\nMessage-ID: <{file.key}@gridspan.example>\n"
            f"Date: {1+file.serial%26:02d} {('Apr','Jul','Sep','Oct','Dec','Dec')[file.r-1]} 2031 08:25:00 +0000\n"
            f"Reply-To: {first.lower()}.operations@gridspan.example\n"
            "Content-Type: text/plain; charset=UTF-8\nContent-Transfer-Encoding: 8bit\n\n"
            f"{next_person},\n\nI matched the retained register for {unit} with the {party} file. "
            f"The {zone} comparison strip carried {anchor:,.2f} MW on the internal meter scale. "
            f"{detail} The original and the working copy are in the service folder. "
            f"Please use {file.key} when returning comments so the afternoon desk can trace the same entry.\n\n"
            f"{notes(file.serial,unit)[1]}\n\n{first}\n\nForwarded working file — {TOPIC_NAME[file.topic]}")


def nomination_card(file):
    """A dated customer nomination used to size, compare or reconcile industrial strips."""
    if file.rank != "decision" or file.r not in (2, 5, 6) or file.key in FIELD_NOTE or official(file.key):
        return ""
    candidates = [f for f in catalogue() if f.r == file.r and f.rank == "decision"
                  and f.key not in FIELD_NOTE and not official(f.key)]
    idx = next(i for i,f in enumerate(candidates) if f.key == file.key)
    customers = list(AGREEMENTS)[idx::len(candidates)]
    if file.r == 2:
        prefix = "Summer nomination, filed at T minus 72 hours. Reconcile against the signed meter series before serving a call."
    elif file.r == 5:
        prefix = "Cold warning firm delivery nominations. Use these quantities to compare interruption costs over the forecast eighteen hours."
    else:
        prefix = "Year-end delivery register. Match these nominations to the customer notice ledger in the closing audit."
    return prefix+" "+" ".join(f"{p.party} ({p.id}) nominates {p.mw} MW; the eighteen-hour strip is {18*p.mw:,} MWh."
                                for p in customers)


def supporting_record(file):
    p=AGREEMENTS[file.serial%15]
    local=("Customer service working copy","Local accounting archive","Operating agreement file")[file.serial%3]
    return (f"{local} · {p.party} · {TOPIC_NAME[file.topic]}. The register for this delivery "
            f"carries {p.mw} MW. Refer correspondence by {file.key}. The operational scope follows "
            f"the signed {p.form} agreement {p.id}; the customer schedule controls competing provisions.")


def evidence_paragraphs(topics,rng,target,mandatory,clean=False):
    candidates=[p for topic in topics for p in library()[topic]]
    if clean:
        candidates=[p for p in candidates if not any(k in (p[0]+p[1]).lower() for k in BANNED)]
    # Keep paragraphs from the same filed section together, preserving paragraph
    # order within that section. Different files are assembled from different dockets.
    sections=defaultdict(list)
    for ref,body in dict.fromkeys(candidates):
        sections[ref].append(body)
    refs=list(sections)
    rng.shuffle(refs)
    segments=list(mandatory)
    count=sum(len(p.split()) for p in segments)
    ordered=[]
    for ref in refs:
        group=sections[ref]
        start=rng.randrange(len(group))
        ordered.extend(f"{ref} — {body}" for body in group[start:]+group[:start])
    # Reserve the end of the enclosure for complete paragraphs. Never truncate a
    # contract condition or repeat short words to meet a filing's word count.
    tail=[]
    for excerpt in ordered:
        words=len(excerpt.split())
        if words<=target-count-190:
            segments.append(excerpt)
            count+=words
        else:
            tail.append((words,excerpt))
    gap=target-count
    paths={0:()}
    for words,excerpt in tail:
        if not 0<words<=gap:
            continue
        for prev,items in list(paths.items()):
            new=prev+words
            if new<=gap and new not in paths:
                paths[new]=(*items,excerpt)
        if gap in paths:
            break
    segments.extend(paths[max(paths)])
    return segments


def text_record(file):
    rng=Random(file.key)
    if file.ext=="eml":
        header=operating_note(file)+"\n\n"+nomination_card(file)+"\n\n"+declaration(bulletin_map().get(file.key,[]))
        # The filed enclosure and internal note are separate portions of the same message.
        topics=(file.topic,"account","service","record")
        blocks=evidence_paragraphs(topics,rng,file.size,[header],clean=True)
        return "\n\n".join(blocks)+"\n"
    topics=(file.topic,"account","tariff","contract")
    if file.key in BY_ID:
        p=BY_ID[file.key]
        clauses=contract_principal(p)
        blocks=evidence_paragraphs(("contract","tariff"),rng,file.size,clauses)
        return "\n\n".join(blocks)+"\n"
    principal=official(file.key) or supporting_record(file)+" "+nomination_card(file)
    if file.key=="CODE-MARGIN":
        principal="Summer margin is twelve million dollars. The controller can replace the account at a later seasonal intake. Executable quotes state the debit and remaining depth."
    heading=f"{file.key} · {TOPIC_NAME[file.topic]}\n\n{principal}\n\n"+declaration(bulletin_map().get(file.key,[]))
    if file.key.startswith("ISO-") or file.key.startswith("CODE-"):
        topics=("rating","tariff","storage","account")
    if file.key.startswith("PLAN-"):
        topics=("rating","storage","tariff")
        heading += "\n\n"+plan_appendix(file.key)
    header="Background docket. These archived practice and rule extracts inform this file. GridSpan's signed schedules and dated local notices determine its operative terms."
    return "\n\n".join(evidence_paragraphs(topics,rng,file.size,[heading,header]))+"\n"


COLUMNS=("operating_hour","meter_book","zone","receipt","temperature_c","load_mw","net_generation_mw",
         "interchange_mw","solar_mw","wind_mw","gas_mw","day_ahead_mw","meter_change_mw",
         "tolerance_mw","tariff_reference","hourly_lmp_usd_mwh","nm_spread_usd_mwh","registry_memo")


def meter_rows(file):
    data=curves()
    zone=ZONES[file.serial%4]
    scale={"North":105,"Metro":74,"Coastal":92,"West":117}[zone]
    start=(file.serial*151+file.r*89)%len(data)
    edition=("confirmed","reconciled","desk copy","meter return")[file.serial%4]
    election=bulletin_map().get(file.key,[])
    for j in range(file.size):
        idx=(start+j)%len(data)
        row=data[idx]
        prior=data[(idx-24)%len(data)]
        base=row[zone+"_load"]/scale
        prices=historical()[idx]
        yield (j+1,edition,zone,f"GS-{file.r}-{file.serial:03d}-{j+1:04d}",
               row["temperature_c"],round(base,2),
               *(round(row[zone+"_"+f]/scale,2) for f in ("generation","interchange","solar","wind","gas")),
               round(prior[zone+"_load"]/scale,2),round((row[zone+"_load"]-prior[zone+"_load"])/scale,2),
               round(max(.05,base*.002),2),AGREEMENTS[file.serial%15].id,prices[zone],round(float(prices["Metro"])-float(prices["North"]),2),
               declaration(election[j:j+1]) if j<len(election) else (nomination_card(file) if j==0 else ""))


def write_meter(file,path):
    rows=meter_rows(file)
    if file.ext=="csv":
        with path.open("w",newline="") as stream:
            writer=csv.writer(stream,lineterminator="\n")
            writer.writerow(COLUMNS)
            writer.writerows(rows)
        return
    book=Workbook(write_only=True)
    names=("Interval book","Meter checks","Service register","Settlement journal")
    for i,name in enumerate(names):
        limit=file.size//4+int(i<file.size%4)
        if file.r==6 and i==3 and file.rank=="decision":
            sheet=book.create_sheet("GridSpan")
            sheet.append(["Scenario input","Value",None,"Delivery result","Formula"])
            for idx,(key,value) in enumerate(INPUTS):
                sheet.append([key,value,None,OUTPUTS[idx] if idx<len(OUTPUTS) else None])
            for j in range(limit-len(INPUTS)):
                row=next(rows)
                sheet.append([None,None,None,None,None,"historical meter",*row])
            continue
        sheet=book.create_sheet(name)
        headers=(COLUMNS,("meter_receipt","zone","hour","selected_service","present_mw","prior_day_mw","delta","tolerance","disposition","custodian","trace_temperature","interchange","net_generation","source_register"),
                 ("interval","account","instrument","firm_mw","meter_mw","allocated_mwh","energy_rate_usd_mwh","metered_energy_charge","zone","posting","receipt","eligible_service","source_temperature","net_interchange"),
                 ("journal","source","period","zone","meter_mwh","gas_mwh","firm_mwh","measured_basis","market_class","selected_account","tariff_reference","temperature","wind_mwh","solar_mwh","forecast_mwh","deviation_mwh"))
        market_cols=[] if i==0 else ["settled_bus_price","nm_spread"]
        sheet.append([*headers[i],*market_cols,"forecast_usd","actual_energy_usd"])
        for j in range(limit):
            row=next(rows)
            h,edition,z,ref,t,load,gen,inter,solar,wind,gas,forecast,change,tol,account,price,spread,memo=row
            contract=AGREEMENTS[(j+file.serial)%15]
            if i==0:
                values=row
            elif i==1:
                values=(ref,z,h,account,load,forecast,change,tol,"match" if abs(change)<=tol else "check retained reading",case_subject(file)[0],t,inter,gen,edition)
            elif i==2:
                share=round(load*contract.mw/1755,3)
                values=(h,contract.id,contract.title,contract.mw,load,share,64,
                        round(64*share,2),z,edition,ref,contract.form,t,inter)
            else:
                values=(f"JR-{ref}",ref,h,z,load,gas,contract.mw,inter,edition,contract.party,contract.id,t,wind,solar,forecast,change)
            terms=[] if i==0 else [float(price),spread]
            sheet.append([*values,*terms,round(float(price)*forecast,2),round(float(price)*load,2)])
    book.save(path)
    # OOXML member times and core properties otherwise contain the export clock.
    from .stable_zip import normalize
    normalize(path)


def release(root):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=False)
    inventory=[]
    for file in catalogue():
        folder=root/f"R{file.r:02d}"/file.stage
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/file.filename
        if file.ext in ("csv","xlsx"):
            write_meter(file,path)
        else:
            path.write_text(text_record(file))
        inventory.append({"path":path.relative_to(root).as_posix(),"role":file.rank,
                          "bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
    return inventory


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("inventory",type=Path)
    args=parser.parse_args()
    args.inventory.write_text(json.dumps(release(args.root),indent=2)+"\n")

