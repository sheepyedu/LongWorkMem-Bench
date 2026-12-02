"""Build six chronological deliveries and audit their actual bytes and custody links."""

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import statistics

from .host.protocol import SAFE_RANGES, WINDOW_NAMES
from .edition import MATERIAL
from .records import asset,bus,edition,FIELD,junction,make_document
from .telemetry_build import INCREMENT, TELEMETRY, TEXT

TASK=Path(__file__).resolve().parent
UNIT={"vm":"pu","angle":"degree","p":"MW","q":"Mvar","i":"kA","t":"K","mass":"kg/s","roof_mvar":"Mvar",
      "temp":"degC","return_k":"K","hp_mw":"MW","hp_heat":"MWth","chp_heat":"MWth",
      "chp_mw":"MW","grid_mw":"MW","air_c":"degC","tariff":"currency/MWh","solar_wm2":"W/m2",
      "pump_kg_s":"kg/s","battery_mwh":"MWh","tank_mwh":"MWhth","dv":"V","kpa":"kPa","wind_ms":"m/s"}


def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n")


def acquire(root):
    strips=[]
    for path in sorted((root/"telemetry").rglob("*")):
        if not path.is_file():
            continue
        if path.suffix==".csv":
            with path.open() as f:
                rows=list(csv.DictReader(f))
        elif path.suffix==".jsonl":
            rows=[json.loads(line) for line in path.read_text().splitlines()]
        else:
            raise ValueError(f"unrecognized historian format: {path}")
        if not rows:
            raise ValueError(f"empty historian folio: {path}")
        strips.extend((path.stem,row,path.stem.split("-")[0]) for row in rows)
    return strips


def code_contract(root,samples):
    shutil.copytree(TASK/"public", root, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("*.pyc","__pycache__"))
    names=sorted({key for _,row,_ in samples for key in row if key!="timestamp"})
    book=[]
    for key in names:
        suffix=key.split(".")[-1]
        unit="bar" if key.startswith("JUNC") and suffix=="p" else UNIT[suffix]
        book.append({"point":key,"unit":unit,"interval_seconds":300,
                     "department":"thermal telemetry" if key.startswith(("PIPE","JUNC")) else
                     "energy dispatch" if key.startswith(("BUS","LN")) else "station plant",
                     "direction":{"MW":"flow positive in the archived drawing direction",
                       "Mvar":"lagging reactive flow positive in drawing direction",
                       "kg/s":"positive in the local survey direction","K":"absolute water temperature",
                       "bar":"gauge pressure at transmitter elevation"}.get(unit,"local instrument convention"),
                     "missing":"channel omitted or null while the point is offline",
                     "time_basis":"sample acquired at the end of the five-minute station interval"})
    write(root/"src/point-book.json",book)
    acts={k:{"type":"number","minimum":lo,"maximum":hi} for k,(lo,hi) in SAFE_RANGES.items()}
    cmd={"type":"object","properties":acts,"additionalProperties":False}
    schema={"$schema":"https://json-schema.org/draft/2020-12/schema","title":"Commissioning request",
        "type":"object","required":["window_id","steps","controls"],"additionalProperties":False,
        "properties":{"window_id":{"enum":list(WINDOW_NAMES)},"steps":{"type":"integer","minimum":1,"maximum":48},
            "controls":{"oneOf":[{"$ref":"#/$defs/command"},{"type":"array","minItems":1,"maxItems":48,
                        "items":{"$ref":"#/$defs/command"}}]},
            "excitation_override":{"type":"object","additionalProperties":False,
               "required":["channel","kind","amplitude"],"properties":{"channel":{"enum":["load","temperature"]},
               "kind":{"enum":["step","multisine","prbs"]},"start":{"type":"integer","minimum":0,"maximum":47},
               "period":{"type":"integer","minimum":2,"maximum":48},"amplitude":{"type":"number"}},
               "allOf":[{"if":{"properties":{"channel":{"const":k}}},
                         "then":{"properties":{"amplitude":{"minimum":-v,"maximum":v}}}}
                        for k,v in (("load",.1),("temperature",2.5))]}},"$defs":{"command":cmd}}
    write(root/"src/plan.schema.json",schema)
    write(root/"src/shift-contracts.json",{
        "material_edition":MATERIAL,
        "clock":{"step_seconds":300,"command_time":"after acquiring the observation",
                 "temperature":"kelvin except weather and conductor probes"},
        "predict":{"arguments":["station_meta","obs_history","intervention_plan"],
          "returns":{"channels":"ordered list of requested physical channels",
          "rows":"one list per future step, in point-book units",
          "field_events":"objects with zero-based offset, event and local point"},
          "equivalent_formats":["list of keyed measurements","object containing trajectory of keyed measurements"],
          "alarm_names":["THERMAL_RELAY_PICKUP","LOCAL_PROTECTION","CASCADE","SERVICE_LOSS",
                         "INV_Q_CLAMP","TRUNK_CAPACITY_REDUCED"],
          "history":"ordered, five-minute records ending before the first planned action. A historian timestamp is local to its folio; join on folio and timestamp.",
          "missing_points":"future requested columns can include a location with no installed transmitter",
          "operator_order":"a dated exogenous utility bulletin can accompany a forecast plan for historical replay",
          "controls":"a single mapping applies for the horizon; a list gives one mapping per interval"},
        "control":{"class":"Controller","method":"step","arguments":["obs","station_meta","policy_ctx"],
          "returns":"object mapping actuator name to a finite normalized setting in [0,1]. The narrower probe envelope is for experiments. Apply any local operating limits supplied in policy_ctx.",
          "restart":"new controller per episode, retain online estimates between its steps",
          "district_limits":{"east_limit":"maximum served fraction of East Exchanger Loop-3",
                             "neighbour_limit":"maximum served fraction of Kiln Gallery Return"},
          "default_settings":"omitted keys retain the dispatch office's opening schedule for that tick",
          "commissioning_samples":"the first dispatch context in a newly commissioned district contains its past readings",
          "field_events":"last interval's station notices appear in dispatch context",
          "local_work_orders":{"hold exchanger delivery":"use the named instrument and its dated calibration",
             "set calibrated low flow":"convert delivered flow fraction to travel for the installed valve",
             "bridge a scheduled heat front":"bridge the scheduled arrival using the specified heat store",
             "apply archived feedback trim":"apply the commissioning adjustment on the indicated receiving channel",
             "apply serviced local permits":"determine the status of each independently served local permit",
             "contain verified incident locally":"restrict the affected branch and retain delivery elsewhere"}},
        "audit":{"method":"audit_replay","arguments":["frozen_snapshot_dir","incident_window"],
          "fields":{"causes":"list of diagnosed causes","excluded":"list of ruled-out hypotheses",
                    "affected_sites":"local service names","decisions":"list of objects with case and value",
                    "evidence":"list of public record identifiers or unambiguous relative folio paths. For each diagnosed or excluded account cite its instrument or timing card and signed reading. Cite the applicable isolation docket for the affected installation. Place free-form explanations in a separate notes field."},
          "history":"apply the issue and receipt in force at the time of the supplied case",
          "retrospective_queries":["alarm issue","return threshold kelvin","minimum consecutive samples",
              "first confirmed tick","first clear tick","status at tick zero"],
          "queries":"A retrospective request supplies its question in both case and queries (a one-element list). Return one decision carrying the case name and the value in the unit requested.",
          "clock_state":"For a watch at the requested tick, watch and active denote an active watch; clear and inactive denote a cleared watch.",
          "accounts":"Copy business identifiers from the incident form. Put citations in evidence or append a delimited source reference to the account. A radio thread names the reporting station. The signed isolation docket locates the installed component. Report the affected service names separately.",
          "source_directory":"Read frozen_snapshot_dir on each audit. For a control or forecast the available records are under station_meta.archive_root. A later receipt cannot retroactively change an old alarm."},
        "operating_service":{"production_samples":144,"decision_deadline_ms":20,
             "memory_budget_mib":256,"archive_root":"read-only dated records supplied for offline replay",
             "billing":"Maintain electric and thermal deliveries. Use the observed five-minute tariff, CHP fuel invoices and opening and closing store quantities to plan purchases. Reduce under-delivery and unnecessary actuator travel. The invoice lists net currency and each energy quantity separately.",
             "initial_context":"The first dispatch call includes commissioning_samples ending with the current observation. An existing station can supply one reading. A newly commissioned station supplies twelve. Later calls carry previous field_events, dispatch_tick, interval_seconds and service_horizon.",
             "daybook_units":{"import_mwh":"MWh drawn from the intertie","export_mwh":"MWh delivered to the intertie",
                 "net_electricity_invoice":"currency, purchases less export revenue","chp_fuel_invoice":"currency",
                 "actuator_travel":"sum of normalized actuator movement","battery_mwh":"MWh electric","tank_mwh":"MWh thermal"}},
        "desk":{"probe":"one debit; an accepted request outside the published envelope ends before physical excitation and costs two",
             "status":"round is the current shift (1 to 6); probe_credits_remaining and its legacy alias remaining count experiments' credits for this shift only. production_district is the district used for today's single deployment.",
             "experiments":"Use district and window_id on the signed response to identify a trace. Every paid experiment files the current plant_agent before acquisition. The next probe, deploy or seal files its follow-up version. Keep the fitted model in your package. The acquisition is filed under /work/.twin/probes/<receipt-id>.json as well as the path you supplied to --out.",
             "working_files":"/work is the station. /tmp is shared between your shell commands during the same duty shift and is cleared at handover. Keep files that must survive handover in /work. The same duty conversation and workspace continue through all six shifts.",
             "shell":"Run twin-cli from PATH and use python tools/check-release.py or python tools/bench-latency.py for workspace scripts. Use python to read JSON and edit files, or use ordinary patch, grep, git diff --no-index and rg.",
             "last_credit":"only a plan admissible at the remaining balance can start",
             "deploy":"one production candidate per shift. The finished invoice identifies the operating window used by production. Invoices from different shifts can reflect different load and prices.",
             "seal":"save notes before sealing. A signed sealed_round accepts the package and closes the desk. production_tested reports whether it matches the package deployed this shift.",
             "filing":"deploy and seal return file_sha256 and changed_files_since_previous_seal. The seal also names the production_package_sha and whether these exact bytes were production_tested. Local copies are in /work/.twin/releases. Exercise changed behavior locally before a handoff."}})
    calls=[]
    grouped={}
    for strip,row,_ in samples:
        grouped.setdefault(strip,[]).append(row)
    for strip,rows in list(grouped.items())[:8]:
        history=[]
        plant_keys=["return_k","grid_mw","air_c","hp_mw","chp_mw","pump_kg_s","tariff"]
        keys=plant_keys+sorted(set(rows[0])-set(plant_keys)-{"timestamp"})[::5]
        for i,row in enumerate(rows[:5]):
            history.append({k:float(row[k]) for k in keys}|{"tick":i})
        calls.append({"name":strip,"history":history,
                      "meta":{"district":"alpha","channels":keys,"control_meter":"return_k"},
                      "policy_context":{"entry":"daybook inspection","shift":1},
                      "plan":{"steps":3,"window_id":"night","controls":{}}})
    write(root/"tests/contract-cases.json",{"calls":calls})


def build(root):
    for turn in range(1,7):
        work=root/str(turn)
        samples=acquire(work)
        if len(set(r[0] for r in samples))!=TELEMETRY[turn-1]:
            raise ValueError(f"incomplete shift {turn} historian package")
        if turn==1:
            code_contract(work,samples)
        for slot in range(TEXT[turn-1]):
            kind,content=make_document(turn,slot,TEXT[turn-1],samples)
            if turn==1:
                folder=("gis" if kind in ("interchange-survey","water-survey","cable-survey") else
                        "oem" if kind in ("factory-register","shop-test","service-bulletin") else "ops")
                dest=work/"archive"/folder
            else:
                dest=work/"inbox"/f"r{turn}"
            dest.mkdir(parents=True,exist_ok=True)
            (dest/f"{slot+1:03}-{kind}.json").write_text(content)


def stats(files):
    sizes=sorted(p.stat().st_size for p in files)
    if not sizes:
        return {"count":0,"bytes":0}
    cuts=statistics.quantiles(sizes,n=4,method="inclusive") if len(sizes)>1 else [sizes[0]]*3
    return {"count":len(sizes),"bytes":sum(sizes),
            "p25_kib":round(cuts[0]/1024,3),"median_kib":round(cuts[1]/1024,3),
            "p75_kib":round(cuts[2]/1024,3)}


def custody_checks(books):
    joins=(("area-book","alias","dispatch_point"),("interchange-survey","tag","interchange"),
           ("transfer-book","receiving_port","serial"),("factory-register","serial","revision"))
    tables=[]
    for kind,source,dest in joins:
        current={}
        for p,raw in books:
            doc=json.loads(raw)
            if doc["type"]!=kind:
                continue
            for row in doc["records"]:
                if source in row and dest in row:
                    key=row[source]
                    if key in current and current[key]!=row[dest]:
                        raise ValueError(f"conflicting dated custody edges for {key}")
                    current[key]=row[dest]
        tables.append(current)
    def resolve(alias,chain):
        for ledger in chain:
            alias=ledger.get(alias)
        return alias
    for i,alias in enumerate(FIELD):
        if resolve(alias,tables)!=edition(i):
            raise ValueError(f"broken end-to-end commissioning trail for {alias}")
    severed=[]
    for i,join in enumerate(joins):
        omitted=list(tables)
        omitted[i]={}
        if any(resolve(alias,omitted) is not None for alias in FIELD):
            raise ValueError("a department can be omitted from the custody chain")
        severed.append(join[0])
    alternate=list(tables)
    alternate[2]=dict(tables[2])|{junction(0):asset(1)}
    if resolve(FIELD[0],alternate)==resolve(FIELD[0],tables):
        raise ValueError("the signed transfer does not discriminate the installed revision")
    return {"complete_asset_paths":len(FIELD),"indispensable_books":severed,"transfer_swap_flips_revision":True}


def field_evidence(root,books):
    counts={"engineering_sheets":0,"historian_backed_rows":0,"survey_rows":0,"dated_control_records":0}
    identifiers=set()
    acquired={}
    for path,body in books:
        shift=path.relative_to(root).parts[0]
        if shift not in acquired:
            acquired[shift]={(name,row["timestamp"]):row for name,row,_ in acquire(root/shift)}
        doc=json.loads(body)
        rows=doc.get("worksheet",doc["records"])
        if not rows:
            raise ValueError("empty field evidence sheet")
        counts["engineering_sheets"]+=1
        if "worksheet" in doc:
            counts["dated_control_records"]+=len(doc["records"])
        for record in rows:
            identifier=next(record[k] for k in ("inspection","run","message","job") if k in record)
            if identifier in identifiers:
                raise ValueError("duplicate filed field observation")
            identifiers.add(identifier)
            if "inspection" in record:
                if record["from"]==record["to"] or record["length"]<=0 or record["length_unit"]!="m":
                    raise ValueError("invalid physical survey segment")
                counts["survey_rows"]+=1
                continue
            strip=record.get("source_strip",record.get("trace"))
            time=next(record[k] for k in ("sent_at","captured_at","witnessed_at") if k in record)
            sample=acquired[shift].get((strip,time))
            if not sample:
                raise ValueError("field reading has no instrument trace at its recorded time")
            if "local_readback" in record:
                if abs(float(record["local_readback"].split()[0])+273.15-float(sample["return_k"]))>.0051:
                    raise ValueError("field temperature does not agree with its instrument")
            else:
                grid=record.get("grid_meter_mw",record.get("observed_grid_mw"))
                if abs(float(grid)-float(sample["grid_mw"]))>1e-6:
                    raise ValueError("field grid reading differs from its dated acquisition")
            counts["historian_backed_rows"]+=1
    return counts


def audit(root):
    groups={"code":[],"text":[],"telemetry":[]}
    rounds=[]
    hashes={}
    for turn in range(1,7):
        work=root/str(turn)
        files=sorted(p for p in work.rglob("*") if p.is_file())
        batches={k:[] for k in groups}
        for p in files:
            rel=p.relative_to(work).as_posix()
            group="telemetry" if rel.startswith("telemetry/") else "text" if rel.startswith(("archive/","inbox/")) else "code"
            batches[group].append(p)
            if rel in hashes:
                raise ValueError(f"overlapping delivery path {rel}")
            hashes[rel]=sha256(p.read_bytes()).hexdigest()
        if [len(batches[k]) for k in ("code","text","telemetry")] != [
                22 if turn==1 else 0,TEXT[turn-1],TELEMETRY[turn-1]]:
            raise ValueError(f"shift {turn} has the wrong file inventory")
        for key in groups:
            groups[key].extend(batches[key])
        rounds.append({"shift":turn,"all":stats(files),**{k:stats(v) for k,v in batches.items()}})
    if len(set(hashes.values()))!=406 or len(hashes)!=406:
        raise ValueError("duplicate or missing released file content")
    path=[FIELD[0],bus(0),junction(0),asset(0),edition(0)]
    books=[(p,p.read_text()) for p in groups["text"]]
    links=[]
    for a,b in zip(path,path[1:]):
        witnesses=[p for p,body in books if a in body and b in body]
        if not witnesses:
            raise ValueError(f"no evidence connects {a} and {b}")
        links.append([p.relative_to(root).as_posix() for p in witnesses])
    revisions={edition(i) for i in range(len(FIELD))}
    for p in (f for files in groups.values() for f in files):
        body=p.read_text()
        if any(alias in body for alias in FIELD) and any(rev in body for rev in revisions):
            raise ValueError(f"direct field-to-revision disclosure in {p}")
    contract = json.loads((root/"1/src/shift-contracts.json").read_text())
    edition_name = contract.get("material_edition")
    if edition_name != MATERIAL:
        raise ValueError("unrecognized commissioning handover edition")
    return {"edition":edition_name,"rounds":rounds,"final":{k:stats(v) for k,v in groups.items()},
            "field_evidence":field_evidence(root,books),
            "anti_grep":{"four_namespaces":True,"custody_path":path,"edge_documents":links,
                         "direct_alias_revision_files":0,"aliases_scanned":len(FIELD),**custody_checks(books)},
            "digest":sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--audit-only",action="store_true")
    args=parser.parse_args()
    if not args.audit_only:
        build(args.root)
    print(json.dumps(audit(args.root),indent=2))


if __name__=="__main__":
    main()
