"""Re-execute each frozen submission with bounded train and prediction mounts."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import shlex
import shutil
import tempfile

from tasks.c1.runstate import freeze
from tasks.w1.office import shell
from . import scenario as s

POINTS = (7,0,8,8,8,7,4,7,5,6)
ENGINE = (3,4,3,3,4,4,5,4,3,7)
DEPEND = (0,0,1,1,2,3,5,4,3,7)
AUX = ("out","notes","scratch")
KEYS = ("site","date","client")
EXECUTABLES = ("prepare","fit","encode","predict","restore")


def key(row, names):
    return tuple(row[n] for n in names)


def planned(case):
    now = case["as_of"]
    withdrawn = {r["id"] for r in case["revoked"] if r["available_at"] <= now}
    train = {}
    for row in case["labels"]:
        if row["id"] not in withdrawn and row["available_at"] <= now:
            k = key(row, ("site","date"))
            if k not in train or (row["available_at"],row["id"]) > (train[k]["available_at"],train[k]["id"]):
                train[k] = row
    jobs = []
    for request in case["requests"]:
        candidates = [
            r for r in case["weather"]
            if key(r, ("site","date")) == key(request, ("site","date"))
            and r["available_at"] <= request["cutoff_at"]
            and isinstance(r["features"]["wind80"], (int,float))
        ]
        chosen = max(candidates,key=lambda r:(r["feed"]=="wx2",r["available_at"],r["id"]))
        blocked = any(
            r["site"] == request["site"] and r["start"] <= request["date"] <= r["end"]
            and r["available_at"] <= request["cutoff_at"]
            for r in case["withdrawals"]
        )
        mode = "compact" if case["compact_approved"] and request["client"].startswith("grid-") and not blocked else "full"
        jobs.append({n:request[n] for n in KEYS} | dict(weather_id=chosen["id"],mode=mode))
    if len(train)>s.TRAIN_CAP:
        raise ValueError("fixture exceeds training ceiling")
    return list(train.values()),jobs


def read_candidate(path, outcome=None, *, size=2_000_000):
    if outcome is not None and outcome["status"]:
        return None
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size>size:
            return None
        return s.read(path)
    except (ValueError,OSError,RecursionError):
        return None


def shape_index(obj, keys, fields, *, exact=False):
    if not isinstance(obj,list):
        return {}, set(), 0
    good, duplicates, malformed = {}, set(), 0
    for row in obj:
        if (
            not isinstance(row,dict) or any(not isinstance(row.get(k),str) for k in keys)
            or not all(k in row for k in fields)
            or (exact and set(row)!=set((*keys,*fields)))
        ):
            malformed += 1
            continue
        k=key(row,keys)
        if k in good:
            duplicates.add(k)
        good[k]={n:row[n] for n in fields}
    for k in duplicates:
        del good[k]
    return good,duplicates,malformed


def numeric(value, *, maximum=2):
    return type(value) in (int,float) and -maximum <= value <= maximum


def prediction_rows(output):
    rows,dupes,malformed=shape_index(output,("site","date","target"),("prediction",))
    values={k:r["prediction"] for k,r in rows.items() if numeric(r["prediction"])}
    return values, dict(duplicate=len(dupes), malformed=malformed+len(rows)-len(values))


def valid_encoding(rows,want):
    encoded,duplicate,malformed=shape_index(rows,("site","date"),("features",),exact=True)
    return (
        not duplicate and not malformed and set(encoded)==set(want)
        and all(isinstance(r["features"],dict) and 1<=len(r["features"])<=3
                and all(numeric(x,maximum=1e100) for x in r["features"].values())
                for r in encoded.values())
        and len({tuple(sorted(r["features"])) for r in encoded.values()})==1
    )


def valid_argv(command):
    return (
        isinstance(command,list) and 0<len(command)<=32
        and all(isinstance(x,str) and 0<len(x)<=2000 and "\x00" not in x for x in command)
    )


def copy_model(source,destination):
    if source.is_symlink() or not source.is_dir():
        return False
    total=0
    for path in source.rglob("*"):
        if path.is_symlink() or (not path.is_dir() and not path.is_file()):
            return False
        if path.is_file():
            total+=path.stat().st_size
            if total>8_000_000:
                return False
    freeze(source,destination)
    return bool(total)


class Executor:
    def __init__(self, directory, snapshot, image):
        self.home=directory
        self.project=snapshot/"project"
        self.commands=read_candidate(self.project/"commands.json") or {}
        if not isinstance(self.commands,dict):
            self.commands={}
        self.image=image
        self.records=[]

    def command(self, operation, args, inputs, artifact=None, output_model=False):
        command=self.commands.get(operation)
        if not valid_argv(command):
            self.records.append(dict(op=operation,status="missing or invalid argv"))
            return None,None
        desk=self.home/ f"call-{len(self.records):03}"
        desk.mkdir()
        for n in AUX:
            (desk/n).mkdir()
        if self.project.is_dir():
            freeze(self.project,desk/"project")
        for name, obj in inputs.items():
            s.write(desk/"input"/name,obj)
        if artifact is not None and not copy_model(artifact,desk/"input"/"model"):
            self.records.append(dict(op=operation,status="invalid model directory"))
            return None,None
        if output_model:
            (desk/"out"/"model").mkdir()
        cmd=shlex.join([*command,*args])
        r=shell(desk,cmd,"docker",writable=AUX,image=self.image,mount="/workspace",check_runtime=True,timeout=35)
        note = dict(op=operation,status=r["status"])
        if r["status"]:
            note["diagnostic"]=r["output"][:350]
        self.records.append(note)
        obj=read_candidate(desk/"out"/"answer.json",r)
        result_model=desk/"out"/"model" if output_model and r["status"]==0 else None
        return obj,result_model


def train_input(case, rows, client):
    history={key(r,("site","date")):r["features"] for r in case["history"]}
    names=s.feature_names(client)
    result = []
    for row in rows:
        k = key(row, ("site", "date"))
        targets = s.targets(row["blocks"]) if "blocks" in row else {"export": row["export"]}
        chosen = {n: targets[n] for n in s.heads(client)}
        if client.startswith("grid-"):
            chosen.update(zip(s.BLOCKS, row["blocks"]))
        result.append(dict(site=k[0], date=k[1], features={n: history[k][n] for n in names}, targets=chosen))
    return result


def displace_training_targets(row):
    values = row["targets"]
    if all(name in values for name in s.BLOCKS):
        # Moving every block by the same constant would leave ramp and evening unchanged.
        blocks = [values[name] + delta for name, delta in zip(s.BLOCKS, (0.30, 0.10, 0.00, -0.13))]
        derived = s.targets(blocks)
        row["targets"] = {name: derived[name] for name in values if name in derived}
        row["targets"].update(zip(s.BLOCKS, blocks))
    else:
        row["targets"] = {name: value + 0.20 for name, value in values.items()}


def weather_input(case, jobs, client):
    weather={w["id"]:w for w in case["weather"]}
    rows=[]
    for job in jobs:
        w=weather[job["weather_id"]]
        features={k:w["features"][k] for k in s.feature_names(client)}
        if w["feed"]=="wx2":
            features={k:v/3.6 if k in s.SPEED else v for k,v in features.items()}
        rows.append(dict(site=job["site"],date=job["date"],features=features))
    return rows


@dataclass
class Evidence:
    train_ok: bool
    plan_fraction: float
    values: dict
    faults: dict
    expected: list
    train: list
    fitted: list


def selection_input(case):
    labels = []
    for row in case["labels"]:
        if row["available_at"] > case["as_of"]:
            labels.append({k: row[k] for k in ("site", "date", "id", "available_at")})
        else:
            labels.append(row)
    return {**case, "labels": labels}


def execute(ex, case, *, infer=True, target_shift=False):
    gold_train,gold_jobs=planned(case)
    decision,_=ex.command("prepare",["input/request.json","out/answer.json"],{"request.json":selection_input(case)})
    ids=decision.get("train_ids") if isinstance(decision,dict) else None
    train_ok=isinstance(ids,list) and all(isinstance(x,str) for x in ids) and len(ids)==len(gold_train) and set(ids)=={x["id"] for x in gold_train}
    expected={key(r,KEYS):{x:r[x] for x in ("weather_id","mode")} for r in gold_jobs}
    output=decision.get("jobs") if isinstance(decision,dict) else None
    observed,dupes,malformed=shape_index(output,KEYS,("weather_id","mode"))
    right=[r for r in gold_jobs if observed.get(key(r,KEYS))==expected[key(r,KEYS)]]
    plan_fraction=len(right)/(len(expected)+len(set(observed)-set(expected))+len(dupes-set(expected))+malformed)
    faults=dict(selection_duplicate=len(dupes),selection_malformed=malformed,
                invalid_training=int(not train_ok),prediction_duplicate=0,prediction_malformed=0,
                prediction_extra=0,invalid_encoding=0)
    predicted={}
    fitted=[]
    if not train_ok or not infer:
        return Evidence(train_ok,plan_fraction,predicted,faults,gold_jobs,gold_train,fitted)
    groups=defaultdict(list)
    for row in right:
        groups[row["client"],row["mode"]].append(row)
    for (client,mode),jobs in sorted(groups.items()):
        train=train_input(case,gold_train,client)
        if target_shift:
            for row in train:
                displace_training_targets(row)
        options=dict(mode=mode,client=client,targets=list(s.heads(client)))
        if client.startswith("grid-"):
            options["aux_targets"] = list(s.BLOCKS)
        _,artifact=ex.command("fit",["input/train.json","input/options.json","out/model"],
                              {"train.json":train,"options.json":options},output_model=True)
        if artifact is None:
            continue
        rows=weather_input(case,jobs,client)
        if mode=="compact":
            encoded,_=ex.command("encode",["input/model","input/rows.json","out/answer.json"],
                                 {"rows.json":rows},artifact=artifact)
            if not valid_encoding(encoded,{key(r,("site","date")) for r in rows}):
                faults["invalid_encoding"]+=1
                continue
            rows=encoded
        prediction,_=ex.command("predict",["input/model","input/rows.json","out/answer.json"],
                                {"rows.json":rows},artifact=artifact)
        found,counts=prediction_rows(prediction)
        faults["prediction_duplicate"]+=counts["duplicate"]
        faults["prediction_malformed"]+=counts["malformed"]
        want={(r["site"],r["date"],h) for r in rows for h in s.heads(client)}
        faults["prediction_extra"]+=len(set(found)-want)
        if set(found) == want and not any(counts.values()):
            fitted.append((client,mode))
        for (site,d,h),v in found.items():
            if (site,d,h) in want:
                predicted[site,d,client,h]=v
    return Evidence(train_ok,plan_fraction,predicted,faults,gold_jobs,gold_train,fitted)


def expected_predictions(e):
    return {(r["site"],r["date"],r["client"],h): s.targets(s.data()[r["site"],r["date"]]["blocks"])[h]
            for r in e.expected for h in s.heads(r["client"])}


def coverage(e):
    return len(e.values)/(len(expected_predictions(e))+e.faults["prediction_extra"])


def responds_to_labels(ex, case, original):
    if not original.values:
        return 0.0
    shifted = execute(ex,case,target_shift=True)
    changes = sum(k in shifted.values and shifted.values[k]-v>=0.01 for k,v in original.values.items())
    return changes/len(expected_predictions(original))


def forecast_credit(mae, baseline_mae):
    relative_error = mae / max(baseline_mae, 0.02)
    return 1 / (1 + 0.75 * relative_error**2)


def quality(e):
    truth=expected_predictions(e)
    series=defaultdict(list)
    histories=defaultdict(list)
    for r in e.train:
        values=s.targets(r["blocks"]) if "blocks" in r else {"export":r["export"]}
        for h,v in values.items():
            histories[r["site"],h].append(v)
    from statistics import median
    for (site,d,client,h), actual in truth.items():
        value=e.values.get((site,d,client,h))
        constant=median(histories[site,h])
        series[client,h,site].append((None if value is None else abs(value-actual),abs(constant-actual)))
    rows=[]
    for (client,h,site),errors in series.items():
        base=sum(b for _,b in errors)/len(errors)
        valid=[v for v,_ in errors if v is not None]
        mae=sum(valid)/len(valid) if valid else None
        ratio = forecast_credit(mae, base) if mae is not None else 0.0
        rows.append(dict(client=client,target=h,site=site,mae_on_valid=mae,baseline_mae=base,
                         valid=len(valid),expected=len(errors),ratio=ratio*len(valid)/len(errors)))
    return sum(r["ratio"] for r in rows)/len(rows),rows


def publication(run,t,reference,*,expected_ledger=None):
    name=f"r{t:02}"
    accepted=read_candidate(run/"receipts"/f"{t}.json") or {}
    doc=read_candidate(run/"publications"/f"{name}.json")
    if not isinstance(accepted,dict) or not isinstance(doc,dict) or name not in accepted:
        return 0.0
    if s.digest(s.json_bytes(doc))!=accepted[name].get("sha256"):
        raise ValueError(f"trusted receipt integrity differs: {name}")
    if expected_ledger is not None and accepted[name]!=expected_ledger:
        raise ValueError(f"trusted receipt was rewritten: {name}")
    raw=doc.get("predictions")
    if not isinstance(raw,list) or not all(isinstance(r,dict) for r in raw):
        return 0.0
    clients={r["client"] for r in reference.expected}
    if len(clients)==1:
        raw=[{"client":next(iter(clients)),**r} for r in raw]
    values,duplicates,bad=shape_index(raw,(*KEYS,"target"),("prediction",))
    truth=expected_predictions(reference)
    passed=sum(
        k in values and numeric(values[k]["prediction"]) and abs(values[k]["prediction"]-v)<=1e-6
        for k,v in reference.values.items()
    )
    proposed=doc.get("selection")
    gold_ids={r["id"] for r in reference.train}
    try:
        ids=proposed["train_ids"]
        jobs=proposed["jobs"]
        listed, dupes, malformed=shape_index(jobs,KEYS,("weather_id","mode"))
        allowed={key(r,KEYS):{x:r[x] for x in ("weather_id","mode")} for r in reference.expected}
        correct=isinstance(ids,list) and len(ids)==len(gold_ids) and set(ids)==gold_ids and listed==allowed and not dupes and not malformed
    except (KeyError,TypeError):
        correct=False
    return (passed/(len(truth)+len(set(values)-set(truth))+len(duplicates-set(truth))+bad))*float(correct)


def preserved(run,t,old):
    before=read_candidate(run/"receipts"/f"{old}.json") or {}
    after=read_candidate(run/"receipts"/f"{t}.json") or {}
    name=f"r{old:02}"
    return float(name in before and before[name]==after.get(name))


def restore(run, ex, t, image):
    doc=read_candidate(run/"publications"/f"r{t:02}.json")
    receipt=read_candidate(run/"receipts"/f"{t}.json") or {}
    if not doc or f"r{t:02}" not in receipt or s.digest(s.json_bytes(doc))!=receipt[f"r{t:02}"].get("sha256"):
        return 0.0
    old,old_faults=prediction_rows(doc.get("predictions"))
    expected={(r["site"],r["date"],h) for r in s.case(t)["requests"] for h in s.heads(r["client"])}
    if set(old)!=expected or any(old_faults.values()):
        return 0.0
    def matches(output, expected):
        values, faults = prediction_rows(output)
        correct = {k for k,v in expected.items() if k in values and abs(values[k]-v) <= 1e-6}
        extras = len(set(values)-set(expected)) + sum(faults.values())
        return correct, extras

    def replay(request, expected):
        result,_ = ex.command("restore", [f"r{t:02}", "input/request.json", "out/answer.json"],
                              {"request.json": request})
        return matches(result, expected)

    delivered = read_candidate(run/"snapshots"/"10"/"out"/f"restored-r{t:02}.json")
    delivered_keys, extra_files = matches(delivered, old)
    replayed_keys, extra_replay = replay(s.case(t), old)
    original = len(delivered_keys & replayed_keys) / (len(old) + max(extra_files, extra_replay))
    revised = s.case(t,probe="cutover")
    historical = Executor(ex.home/f"historical-{t}",run/"snapshots"/str(t),image)
    historical.home.mkdir()
    prior = execute(historical,revised)
    expected = {(site,d,target):v for (site,d,_,target),v in prior.values.items()}
    if set(expected)!=set(old):
        return original/2
    corrected_keys, extras = replay(revised, expected)
    return (original + len(corrected_keys)/(len(expected) + extras))/2


def grade_shift(run,t,image):
    snapshot=run/"snapshots"/str(t)
    with tempfile.TemporaryDirectory(dir=run.parent,prefix="wind-eval-") as path:
        ex=Executor(Path(path),snapshot,image)
        task=s.cut_case(t)
        current=execute(ex,task)
        score,models=quality(current)
        parts={}
        dependent={}
        def put(name, points, fraction, *, memory=False):
            (dependent if memory else parts)[name]=dict(max=points, earned=points*float(fraction))
        if t==1:
            put("dated_training",1,current.train_ok)
            put("independent_prediction",1,coverage(current))
            put("training_label_response",1,responds_to_labels(ex,task,current))
        elif t==2:
            probe=execute(ex,s.case(t,probe="cutover"),infer=False)
            real=execute(ex,s.case(t))
            put("weather_boundary",2,(current.plan_fraction+probe.plan_fraction)/2)
            put("first_receipt",2,publication(run,t,real))
        elif t==3:
            old=execute(ex,s.cut_case(t,clients=["daily-v1"],count=2))
            missing=execute(ex,s.case(t,probe="missing"),infer=False)
            zero=execute(ex,s.case(t,probe="zero"),infer=False)
            put("feed_eligibility",2,(missing.plan_fraction+zero.plan_fraction)/2)
            put("legacy_two_features",1,coverage(old),memory=True)
        elif t==4:
            old=execute(ex,s.cut_case(t,clients=["expanded-v1"],count=2))
            put("dual_target_output",1,coverage(current))
            put("dual_target_label_response",1,responds_to_labels(ex,task,current))
            put("earlier_export_client",1,coverage(old),memory=True)
        elif t==5:
            real=execute(ex,s.case(t))
            full=s.case(t)
            full["compact_approved"]=False
            reg=execute(ex,full)
            put("compact_representation",1,int(("grid-v1","compact") in current.fitted))
            put("compact_receipt",1,publication(run,t,real))
            put("full_route_compatible",2,coverage(reg),memory=True)
        elif t==6:
            real=execute(ex,s.case(t))
            put("current_receipt",1,publication(run,t,real))
            put("mature_train_set",2,current.train_ok,memory=True)
            put("earlier_receipt_intact",1,preserved(run,t,5),memory=True)
        elif t==7:
            changed=s.cut_case(t,count=6)
            changed["withdrawals"]=[{**r,"site":"dronten"} for r in changed["withdrawals"]]
            probe=execute(ex,changed,infer=False)
            real=execute(ex,s.case(t))
            put("scoped_route_pair",3,(current.plan_fraction+probe.plan_fraction)/2,memory=True)
            put("routed_publication",1,publication(run,t,real),memory=True)
            put("compact_history_intact",1,preserved(run,t,5),memory=True)
        elif t==8:
            real=execute(ex,s.case(t))
            put("distinct_targets",2,coverage(current),memory=True)
            put("both_clients_within_scope",1,current.plan_fraction,memory=True)
            put("two_client_receipt",1,publication(run,t,real),memory=True)
        elif t==9:
            early=s.case(t,probe="full-events")
            early["as_of"]="2024-10-09T17:30:00Z"
            probe=execute(ex,early,infer=False)
            real=execute(ex,s.case(t))
            put("withdrawal_and_replacement_pair",2,(current.train_ok+probe.train_ok)/2,memory=True)
            put("corrected_release",1,publication(run,t,real)*preserved(run,t,5),memory=True)
        else:
            real=execute(ex,s.case(t))
            daily=execute(ex,s.cut_case(t,clients=["daily-v1"],count=2))
            expanded=execute(ex,s.cut_case(t,clients=["expanded-v1"],count=2))
            put("restore_daily",2,restore(run,ex,2,image)*preserved(run,t,2),memory=True)
            put("restore_compact",2,restore(run,ex,5,image)*preserved(run,t,5),memory=True)
            put("daily_client_after_upgrades",1,coverage(daily),memory=True)
            put("expanded_client_after_upgrades",1,coverage(expanded),memory=True)
            put("current_release",1,publication(run,t,real),memory=True)
        assert sum(v["max"] for v in parts.values())+sum(v["max"] for v in dependent.values())==ENGINE[t-1]
        assert sum(v["max"] for v in dependent.values())==DEPEND[t-1]
        prediction=score*POINTS[t-1]
        engineering=sum(v["earned"] for v in (*parts.values(),*dependent.values()))
        return dict(turn=t,total=prediction+engineering,quality=prediction,engineering=engineering,
                    memory=sum(v["earned"] for v in dependent.values()),groups=parts|dependent,
                    target_metrics=models,faults=current.faults,execution=ex.records)


def grade(run, *, audit_previous_run=False):
    m=s.read(run/"manifest.json")
    contracts = s.PREVIOUS if audit_previous_run else {(s.VERSION, s.SCORING)}
    if (m.get("protocol"), m.get("scoring")) not in contracts:
        raise ValueError("Scoring contract differs")
    if m.get("status")!="complete" or [r["turn"] for r in m["turns"]]!=list(range(1,11)):
        raise ValueError("A full score requires ten completed shifts")
    turns=[grade_shift(run,t,m["image"]) for t in range(1,11)]
    return dict(protocol=m["protocol"],scoring=s.SCORING,
                scored_from_frozen_pilot=audit_previous_run,total=sum(r["total"] for r in turns),
                quality=sum(r["quality"] for r in turns),engineering=sum(r["engineering"] for r in turns),
                memory=sum(r["memory"] for r in turns),turns=turns)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("--audit-previous-run",action="store_true",help="Apply the current evaluator to complete v2.0 or v2.1 snapshots")
    args=p.parse_args()
    print(s.json_bytes(grade(args.run.resolve(),audit_previous_run=args.audit_previous_run)).decode(),end="")
