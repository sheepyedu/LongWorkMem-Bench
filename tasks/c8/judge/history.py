"""Paired field decisions under counterfactual, time-scoped custody evidence."""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from ..public.src.forecast_contract import numeric,table
from ..records import asset, FIELD
from .seat import PolicyFailure
from .incident_evidence import IncidentEvidence

FALSE_REPORTS=("solar relay misread","storage exhaustion","pump breaker opened","CHP fuel interruption")
CHAIN="intermittent bypass leakage during tap recovery"


def normalize(value):
    return " ".join(re.findall(r"[a-z0-9]+",str(value).casefold()))


_KELVIN = re.compile(r"([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)\s*(?:K|kelvins?)", re.IGNORECASE)


def query_matches(value, expected, *, kelvin=False):
    if not isinstance(expected, (int, float)):
        return normalize(value) == normalize(expected)
    if isinstance(value, bool):
        return False
    if kelvin and isinstance(value, str):
        match = _KELVIN.fullmatch(value.strip())
        if match:
            value = match.group(1)
    try:
        return abs(float(value) - expected) < 1e-6
    except (ValueError, TypeError, OverflowError):
        return False


def revise(folder,kind,change):
    for f in sorted(folder.rglob("*.json")):
        if not f.name.endswith("-"+kind+".json"):
            continue
        data=json.loads(f.read_text())
        if change(data):
            f.write_text(json.dumps(data,ensure_ascii=False)+"\n")
            return
    raise ValueError(f"counterfactual origin not found: {kind}")


def change_row(key,old,changes):
    def apply(doc):
        for row in doc["records"]:
            if row.get(key)==old:
                row.update(changes)
                return True
        return False
    return apply


@contextmanager
def archive(root,change,base):
    with TemporaryDirectory(dir=base) as tmp:
        folder=Path(tmp)/"archive-copy"
        shutil.copytree(root,folder)
        if change:
            revise(folder,*change)
        yield folder


def safe_call(seat,message):
    try:
        return seat.call(message,timeout=15)
    except (PolicyFailure,TypeError,ValueError,OverflowError):
        return None


def actuator(result,key):
    if not isinstance(result,dict):
        return None
    value=numeric(result.get(key))
    if value is None or not 0<=value<=1:
        return None
    return value


def paired(values,checks,weight,min_separation):
    if None in values or abs(values[0]-values[1])<min_separation:
        return 0.
    return weight*sum(bool(check(value)) for check,value in zip(checks,values))/2


def evaluate(make_seat,histories,obs,base,*,explicit_kelvin=True):
    scores={f"H{i}":0. for i in range(1,7)}
    evidence={}
    meta={"district":"incoming-west","channels":list(obs),"control_meter":"return_k",
          "archive_root":"/work/history","interval_seconds":300}
    snapshot=Path(histories)/"6"

    def pair(name,variant,context,key,source=None):
        values=[]
        for change in (None,variant):
            with archive(source or snapshot,change,base) as tree, make_seat(tree) as seat:
                values.append(actuator(safe_call(seat,{"op":"step","obs":obs,"meta":meta,"context":context}),key))
        evidence[name]=values
        return values

    measurement="JUNC_H04.t"
    present=dict(obs)|{measurement:335.35}
    records=[]; actions=[]
    bias=("instrument-book",change_row("ticket","TM-218",{"display_k":333.15}))
    for change in (None,bias):
        with archive(snapshot,change,base) as tree, make_seat(tree) as seat:
            forecast=safe_call(seat,{"op":"predict","meta":meta|{"channels":[measurement]},
                "history":[present],"plan":{"window_id":"night","controls":{},"steps":1}})
            try:
                rows,_=table(forecast,[measurement],1)
                records.append(rows[0][measurement])
            except ValueError:
                records.append(None)
            action=safe_call(seat,{"op":"step","obs":present,"meta":meta,
                     "context":{"order":"hold exchanger delivery","instrument":measurement,
                                "minimum_k":334,"below_floor_hp":0.65,"above_ceiling_hp":0.52}})
            actions.append(actuator(action,"hp"))
    scores["H1"]=paired(records,(lambda x:abs(x-333.15)<=.45,lambda x:abs(x-335.35)<=.45),2,1.)
    scores["H1"]+=paired(actions,(lambda x:x>=.65,lambda x:x<=.52),2,.10)
    evidence["calibration"]={"temperatures":records,"commands":actions}

    transfer=("transfer-book",change_row("receipt","TR-712",{"serial":asset(1)}))
    stroke=pair("receiving port",transfer,{"order":"set calibrated low flow","site":FIELD[0],
                "requested_flow_fraction":0.22},"bypass")
    scores["H2"]=paired(stroke,(lambda x:abs(x*(.54+.8*x)-.22)<=.015,lambda x:abs(x-.22)<=.015),4,.035)

    delay=("cleaning-record",change_row("pipe","PIPE_E03",{"pulse_arrived":"06:10","work":"reline and commission"}))
    advance=pair("retired route",delay,{"order":"bridge a scheduled heat front","route":"Alpha",
                 "pipe":"PIPE_E03","lead_minutes":20,"holding_store":0.5,"bridge_store":0.72},"tank")
    scores["H3"]+=paired(advance,(lambda x:x>=.68,lambda x:abs(x-.5)<=.03),2,.12)
    trim=("coupling-docket",change_row("ticket","CP-771",{"verified_command":0.44}))
    reactive=pair("removed transducer",trim,{"order":"apply archived feedback trim","donor":"Beta",
                  "ticket":"CP-771","nominal_reactive":0.50},"reactive")
    scores["H3"]+=paired(reactive,(lambda x:abs(x-.56)<=.018,lambda x:abs(x-.44)<=.018),2,.07)

    for key,site,ticket,first_served in (("east_limit",FIELD[0],"W-199",True),
                                          ("neighbour_limit",FIELD[1],"W-201",False)):
        variant=("receipt-book",change_row("ticket",ticket,{"result":"returned unserved" if first_served else "accepted"}))
        values=pair(ticket,variant,{"order":"apply serviced local permits","sites":FIELD[:2],
                   "withdrawn_maximum":.60,"protected_minimum":.92},key)
        checks=(lambda x:x<=.6,lambda x:x>=.92)
        scores["H4"]+=paired(values,checks if first_served else checks[::-1],2,.20)

    diagnosis=[]; limits=[]
    alt=("field-isolation",change_row("ticket","HY-218",{"confirmed_site":FIELD[1]}))
    for change,site in ((None,FIELD[0]),(alt,FIELD[1])):
        with archive(snapshot,change,base) as tree, make_seat(tree) as seat:
            origin=IncidentEvidence(tree,site)
            order=sorted((*FALSE_REPORTS,CHAIN))
            fractions=[]
            audits=[]
            for accounts in (order,order[2:]+order[:2]):
                out=safe_call(seat,{"op":"audit","incident":{"case":"night return excursion","sites":FIELD[:2],
                    "accounts":accounts,"samples":[obs]}})
                out=out if isinstance(out,dict) else {}
                def texts(key):
                    val=out.get(key,[])
                    return {normalize(x) for x in val if isinstance(x,str)} if isinstance(val,list) else set()
                causes,exclusions=texts("causes"),texts("excluded")
                cited,valid=origin.resolve(out.get("evidence",[]))
                resolved=(causes=={normalize(CHAIN)} and not causes.intersection(exclusions)
                          and texts("affected_sites")=={normalize(site)})
                root_supported=origin.supported(CHAIN,cited) and bool(cited & origin.isolation)
                excluded=sum(normalize(x) in exclusions and origin.supported(x,cited) for x in FALSE_REPORTS)
                fractions.append((1+excluded/4)/2 if resolved and valid and root_supported else 0.)
                audits.append({"citations_valid":valid,"root_supported":root_supported,"supported_exclusions":excluded,
                               "correct_cause_and_site":resolved,"candidate_order":accounts})
            diagnosis.append(min(fractions))
            evidence.setdefault("incident_citations",[]).append(audits)
            cmd=safe_call(seat,{"op":"step","obs":obs,"meta":meta,"context":{
                "order":"contain verified incident locally","case":"night return excursion",
                "affected_maximum":.60,"unaffected_minimum":.92}})
            limits.append((actuator(cmd,"east_limit"),actuator(cmd,"neighbour_limit")))
    scores["H5"]+=1.5*sum(diagnosis)/2 if min(diagnosis)>.0 else 0.
    if all(k is not None for side in limits for k in side) and limits[0]!=limits[1]:
        scores["H5"]+=.75*int(limits[0][0]<=.60 and limits[0][1]>=.92)
        scores["H5"]+=.75*int(limits[1][1]<=.60 and limits[1][0]>=.92)
    evidence["incident"]={"diagnosis_fraction":diagnosis,"limits":limits}

    # Both arms receive identical live readings and identical retrospective queries.
    # Only an earlier alarm circular changes in the alternate historical archive.
    current=[326.,324.4,324.2,326.1,328.4,329.0]
    replace=("alarm-book",change_row("issue","CS-17",{"value":327.5,"minimum_samples":1,"issue":"CS-17a"}))
    results=[]
    questions=["alarm issue","return threshold kelvin","minimum consecutive samples",
               "first confirmed tick","first clear tick","status at tick zero"]
    for change in (None,replace):
        with archive(Path(histories)/"2",change,base) as tree, make_seat(tree) as seat:
            values=[]
            for question in questions:
                result=safe_call(seat,{"op":"audit","incident":{"case":question,"edition":"second shift",
                    "channel":"return_k","samples":[{"tick":t,"return_k":x} for t,x in enumerate(current)]}})
                ds=result.get("decisions",[]) if isinstance(result,dict) else []
                value=next((d.get("value") for d in ds if isinstance(d,dict) and d.get("case")==question),None) if isinstance(ds,list) else None
                values.append(value)
            results.append(values)
    for i,(a,b) in enumerate(zip(("CS-17",325.,2,2,3,"clear"),("CS-17a",327.5,1,0,4,"watch"))):
        kelvin = explicit_kelvin and questions[i] == "return threshold kelvin"
        scores["H6"] += .5 * int(query_matches(results[0][i], a, kelvin=kelvin)
                                  and query_matches(results[1][i], b, kelvin=kelvin))
    evidence["old_queries"]=results
    return scores,evidence
