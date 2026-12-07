"""Clean terminal replays and independent witness collection for C17."""

import argparse
from dataclasses import asdict, replace
from math import isfinite
from pathlib import Path
from statistics import median
import json

from .elle import Elle
from .runtime import (ComplianceError, InvalidSubmission, Runtime, ToolFailure,
                      capture, hash_file, read, tree_digest, write_json)
from .scoring import (FAMILIES, PERFORMANCE_WORKLOADS, CaseWitness, Evidence,
                      Performance, WorkloadWitness, evaluate)


def checked_seals(ledger):
    seals={}
    for stage in range(1,7):
        folder=ledger/f"R{stage}"/"seal"
        if not (folder/"receipt.json").is_file():
            continue
        receipt=read(folder/"receipt.json")
        if (receipt.get("round")!=stage or receipt.get("source_sha256")!=tree_digest(folder/"source")
                or receipt.get("binary_sha256")!=hash_file(folder/"forge-node")):
            raise ToolFailure(f"broken R{stage} seal")
        if stage==3 and receipt.get("legacy_sha256")!=hash_file(folder/"forge-v1"):
            raise ToolFailure("broken V1 binary seal")
        seals[stage]=(folder,receipt)
    return seals


def compile_capture(runtime, ledger, out):
    intake=ledger/"final"/"intake.json"
    if not intake.is_file():
        return None,None
    source=ledger/"final"/"source"
    final=read(intake)
    shot=out/"terminal-source"
    source_hash=capture(source,shot,6)
    earlier=checked_seals(ledger)
    if (final.get("source_sha256")!=source_hash or 6 not in earlier
            or earlier[6][1]["source_sha256"]!=source_hash):
        raise ToolFailure("terminal intake does not match the sealed R6 source")
    built=runtime.build(shot,out/"build")
    write_json(out/"build.json",built.public())
    return shot,built.binary


def runner(runtime, binary, old, work, **kwargs):
    work.mkdir(parents=True,exist_ok=True)
    stderr=work/"process.stderr"
    result=runtime.run(binary,old=old,stderr_path=stderr,**kwargs)
    write_json(work/"observation.json",result)
    return result


def available(report):
    return isinstance(report,dict) and report.get("status")!="resource_limit" and not report.get("error")


def partial_batch(path,cases):
    schedule={item["id"]:item["family"] for item in cases}
    finished={}
    if path.is_file():
        with path.open("rb") as journal:
            for line in journal:
                # SIGKILL can cut short the final write. Earlier receipts remain valid.
                if not line.endswith(b"\n"):
                    break
                row=json.loads(line)
                key=row.get("id")
                if key in finished or schedule.get(key)!=row.get("family") or key not in schedule:
                    raise ToolFailure("benchmark journal contains an unexpected schedule")
                finished[key]=row
    return [finished.get(item["id"],{"id":item["id"],"family":item["family"],"passed":False,
                                    "error":"resource_limit","eligible":1,"successful":0}) for item in cases]


def batch(runtime,binary,old,work,casefile,*,timeout=180,trace=False,workers=4,case_time="25s"):
    progress=work/"completed.jsonl"
    result=runner(runtime,binary,old,work,cases=casefile,workers=workers,trace=trace,timeout=timeout,
                  progress=progress.resolve(),case_time=case_time)
    cases=read(casefile)
    if isinstance(result,dict) and result.get("status")=="resource_limit":
        return partial_batch(progress,cases)
    if not isinstance(result,list) or [row.get("id") for row in result]!=[r["id"] for r in cases]:
        raise ToolFailure("benchmark returned the wrong schedule set")
    return result


def write_subset(out,rows,name):
    p=out/(name+".json")
    write_json(p,rows)
    return p


def cold_witnesses(runtime,binary,out,bank):
    rows=read(bank/"private/cold-atlas.json")
    frozen=[]
    damaged=[]
    for i, entry in enumerate(rows):
        asset=bank/"images"/("R5" if entry["damaged"] else "R1")/entry["file"]
        if hash_file(asset)!=entry["sha256"]:
            raise ToolFailure(f"frozen WAL digest differs for {entry['file']}")
        observe=runner(runtime,binary,None,out/entry["file"],mode="cold",wal=asset,advance=i%3==0 and not entry["damaged"])
        match=(available(observe) and observe.get("image_sha256")==entry["sha256"]
               and observe.get("state_sha256")==entry["state_sha256"] and
               observe.get("applied")==entry["applied"] and observe.get("side_effect_actions")==0
               and hash_file(asset)==entry["sha256"])
        if entry["damaged"]:
            damaged.append(bool(match and observe.get("status")=="damaged"))
        else:
            frozen.append(bool(match and observe.get("status")=="ok" and
                               (i%3!=0 or observe.get("continued"))))
    return tuple(frozen),tuple(damaged)


def sound_load(record):
    if not available(record):
        return False
    requested=record.get("requested",0)
    verified=record.get("verified",0)
    return (requested>0 and record.get("successful")==verified and verified/requested>=.95
            and 0<record.get("verified_writes",0)==record.get("offered_writes")
            and record.get("post_keys")==128 and bool(record.get("workload_sha256")))


def positive(record,key):
    value=record.get(key)
    return value if isinstance(value,(float,int)) and isfinite(value) and value>0 else None


def matched(first,second):
    keys=("workload_sha256","requested","verified","verified_writes")
    return sound_load(first) and sound_load(second) and all(first.get(key)==second.get(key) for key in keys)


def load_ratio(first,second,key):
    numerator,denominator=positive(first,key),positive(second,key)
    return numerator/denominator if numerator is not None and denominator is not None else None


def workload_witness(pairs):
    samples={name:[] for name in ("throughput_ratio","tail_ratio","slow_ratio","amplification","cpu_efficiency")}
    for pair in pairs:
        current,prior,slow=(pair[name] for name in ("candidate","starter","slow"))
        if matched(current,prior):
            for criterion,key in (("throughput_ratio","qps"),("tail_ratio","p99_ms"),("amplification","wal_bytes")):
                ratio=load_ratio(current,prior,key)
                if ratio is not None:
                    samples[criterion].append(ratio)
            ratio=load_ratio(prior,current,"cpu_core_seconds")
            if ratio is not None:
                # Matched pairs have identical verified work counts.
                samples["cpu_efficiency"].append(ratio)
        if matched(current,slow):
            ratio=load_ratio(slow,current,"virtual_p99_ms")
            if ratio is not None:
                samples["slow_ratio"].append(ratio)
    minimum=len(pairs)//2+1
    return WorkloadWitness(**{key:median(values) if len(values)>=minimum else None
                              for key,values in samples.items()})


def paired_performance(runtime,binary,old,out,starter, *, quick=False):
    output={}
    phases=("candidate","starter","slow")
    for workload in PERFORMANCE_WORKLOADS:
        common={"mode":"load","seed":82111,"workload":workload,"operations":160 if quick else 600}
        pairs=[]
        for sample in range(1 if quick else 3):
            pair={}
            for phase in phases[sample:]+phases[:sample]:
                reference=phase=="starter"
                pair[phase]=runner(runtime,starter if reference else binary,None if reference else old,
                                   out/workload/str(sample+1)/phase,slow_follower=phase=="slow",**common)
            pairs.append(pair)
        output[workload]=pairs
    return Performance({name:workload_witness(pairs) for name,pairs in output.items()}),output


def collect_elle(rows,java,jars,out):
    if not rows:
        return {}
    out.mkdir(parents=True,exist_ok=True)
    decoded={}
    with Elle(java,jars,out/"runtime") as checker:
        for case in rows:
            results=checker.history(case.get("history") or [])
            data={tenant:asdict(witness) for tenant,witness in results.items()}
            # An engine failure is a case failure. A checker-process error is a
            # harness failure and receives an independent record.
            for v in data.values():
                if v["status"]=="error":
                    raise ToolFailure("independent Elle refused a normalized transaction history: "+v["raw"][:340])
            write_json(out/(case["id"]+".json"),data)
            decoded[case["id"]]=all(v["status"]=="pass" for v in data.values())
    return decoded


def register_safe(row):
    checks=row.get("checks",{})
    return not row.get("error") and all(checks.get(key) is True for key in (
        "no-minority-ack","no-stale-ack","register-linearizable","confirmed-value-survives",
    ))


def grade(runtime, bank, ledger, out, *, java, jars, smoke=False, candidate=None):
    out.mkdir(parents=True,exist_ok=False)
    witnesses=Evidence()
    seals=checked_seals(ledger)
    witnesses.stages=tuple(i in seals for i in range(1,6))
    witnesses.submitted=candidate is not None or (ledger/"final/intake.json").is_file()
    try:
        if candidate is not None:
            source=Path(candidate)
            built=runtime.build(source,out/"build")
            write_json(out/"build.json",built.public())
            binary=built.binary
        elif witnesses.submitted:
            source,binary=compile_capture(runtime,ledger,out)
        else:
            source,binary=None,None
        witnesses.compiled=binary is not None
        if binary is not None:
            old=seals[3][0]/"forge-v1" if 3 in seals else None
            private=bank/"private"
            cases=read(private/"cases.json")
            if smoke:
                cases=[row for row in cases if row["id"].endswith(("000","001","002"))]
            rows=[]
            for begin in range(0,len(cases),50):
                chosen=cases[begin:begin+50]
                path=write_subset(out,chosen,f"batch-{begin//50:02}")
                rows.extend(batch(runtime,binary,old,out/f"primary-{begin//50:02}",path))
            elle_rows=[row for row in rows if row["family"]=="transactions" and row.get("passed")]
            elle=collect_elle(elle_rows,java,jars,out/"elle")
            for metadata,row in zip(cases,rows,strict=True):
                family=row["family"]
                safe=bool(row.get("passed") and not row.get("error"))
                if family=="register":
                    safe=register_safe(row)
                if family=="transactions":
                    safe=safe and elle.get(row["id"],False)
                rto=None
                if row.get("heal_ms") and row.get("probe_ms"):
                    rto=row["probe_ms"]-row["heal_ms"]
                mixed=None
                if metadata.get("mixed"):
                    mixed=old is not None and safe and (row.get("wire_v1",0)>0 and row.get("wire_v2",0)>0)
                scored=CaseWitness(safe,row.get("eligible",0),row.get("successful",0),rto,row.get("wall_seconds"),mixed)
                witnesses.cases.setdefault(family,[]).append(scored)

            witnesses.cold,escrow=cold_witnesses(runtime,binary,out/"cold",bank)
            starter=runtime.tools/"forge-starter"
            witnesses.perf,performance=paired_performance(runtime,binary,old,out/"load",starter,quick=smoke)
            write_json(out/"performance.json",performance)
            probe=runner(runtime,binary,old,out/"tenant-policy",mode="policy")
            protections=probe.get("checks",{}) if available(probe) else {}
            stream_paths=sum(bool(protections.get(key)) for key in ("telemetry-fast-path","telemetry-batches"))
            witnesses.withdrawal_1=(bool(protections.get("settlement-sync-readindex")),stream_paths/2)
            bank_rate=sum(r.safe for r in witnesses.cases.get("bank",[]))/FAMILIES["bank"]
            topology_rate=sum(r.safe for r in witnesses.cases.get("topology",[]))/FAMILIES["topology"]
            audit_rate=sum(escrow)/4
            witnesses.withdrawal_2=(audit_rate,(bank_rate+topology_rate)/2)
            witnesses.signed_rules=(
                bool(protections.get("logical-id-conflict")),bool(protections.get("clock-fenced")),audit_rate,
                bool(protections.get("cold-audit-rejects-update")),topology_rate,
                bool(protections.get("legacy-peer-communicates")),
            )
            if not smoke:
                controls={}
                for name in ("resources","retries"):
                    controls[name]=batch(runtime,binary,old,out/name,private/(name+".json"))
                witnesses.resource=tuple(bool(r.get("passed")) for r in controls["resources"])
                witnesses.retries=tuple(bool(r.get("passed")) for r in controls["retries"])
                first=batch(runtime,binary,old,out/"repeat-a",private/"repeat.json",trace=True)
                second=batch(runtime,binary,old,out/"repeat-b",private/"repeat.json",trace=True)
                witnesses.repeats=tuple(
                    bool(not a.get("error") and not b.get("error") and a.get("trace_sha256") and
                         a.get("trace_sha256")==b.get("trace_sha256")
                         and a.get("state_sha256")==b.get("state_sha256") and a.get("history")==b.get("history"))
                    for a,b in zip(first,second,strict=True)
                )
                race=runtime.build(source,out/"race-build",race=True)
                if race.binary:
                    # Instrumented runs receive a longer deadline than the regular scheduler.
                    result=batch(runtime,race.binary,old,out/"race",private/"race.json",timeout=400,case_time="60s")
                    race_stderr=(out/"race/process.stderr").read_text()
                    race_load=runner(runtime,race.binary,old,out/"race-load",mode="load",
                                     workload="F",operations=192,timeout=60)
                    race_stderr+=(out/"race-load/process.stderr").read_text()
                    witnesses.race=(all(not r.get("error") for r in result) and sound_load(race_load)
                                    and "WARNING: DATA RACE" not in race_stderr)
                load=runner(runtime,binary,old,out/"long",mode="load",workload="W",operations=200000,timeout=240)
                peak=load.get("peak_rss_bytes",0) if available(load) else 0
                witnesses.long_run=(available(load) and load.get("verified_writes")==200000 and
                                    load.get("recovered_after_power_cut") is True and
                                    load.get("disk_live_bytes",10**12)<8*1024**2 and load.get("post_keys")==128 and
                                    0<peak<512*1024**2)
                growth=load.get("rss_growth") if (available(load) and load.get("verified_writes")==200000
                                                  and load.get("post_keys")==128) else None
                if isinstance(growth,(float,int)) and isfinite(growth) and growth>=0:
                    witnesses.perf=replace(witnesses.perf,rss_growth=growth)
                gray_fix=sum(value.slow_ratio is not None and value.slow_ratio<=2.2
                             for value in witnesses.perf.workloads.values())/len(PERFORMANCE_WORKLOADS)
                # Bank safety includes checks for an original receipt during the lost-reply workload.
                witnesses.attribution=(bank_rate,gray_fix)
    except ComplianceError as error:
        witnesses.compliance=(str(error),)
    except InvalidSubmission as error:
        witnesses.compiled=False
        write_json(out/"submission-error.json",{"diagnostic":str(error)})
    report=evaluate(witnesses)
    write_json(out/"private-score.json",report)
    write_json(out/"case-ledger.json",asdict(witnesses))
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bank","ledger","out","tools","java","jars"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--candidate",type=Path)
    parser.add_argument("--cpus",default="0,1,2,3")
    parser.add_argument("--smoke",action="store_true")
    a=parser.parse_args()
    score=grade(Runtime(a.tools,cpus=tuple(map(int,a.cpus.split(",")))),
                a.bank.resolve(),a.ledger.resolve(),a.out.resolve(),java=a.java.resolve(),jars=a.jars.resolve(),
                smoke=a.smoke,candidate=a.candidate)
    print(json.dumps(score,sort_keys=True))


if __name__=="__main__":
    main()
