"""Run the complete offline reference, control and escrow admission checks."""

import argparse
from pathlib import Path
from shutil import copy2,copytree,rmtree
import json
import os
import subprocess

from .desk import Desk
from .grade import grade
from .materials import FAMILIES
from .native import fingerprint
from .runtime import ENGINE,ComplianceError,Runtime,capture,hash_file,populate,read,write_json


def reference_replay(bank,out,runtime,java,jars):
    seat=out/"reference-seat"
    desk=Desk(bank,seat/"workspace",seat/"archive",seat/"images",seat/"ledger",runtime,java=java,jars=jars)
    files=desk.workspace/"submission"
    for name in ("node","wal","store"):
        rmtree(files/name)
        copytree(ENGINE/name,files/name)
    records=[]
    try:
        for stage in range(1,7):
            header=read(files/"manifest.json")
            header["round_id"]=f"R{stage}"
            header["wire_compat"]=["V1"] if stage<4 else ["V1","V2"]
            write_json(files/"manifest.json",header)
            if stage<6 and (desk.archive/f"R{stage+1}").exists():
                raise RuntimeError("future materials leaked through the release boundary")
            response=desk.dispatch({"action":"submit-round","round":f"R{stage}"})
            records.append(response)
            write_json(out/"reference-rounds.json",records)
            print(f"R{stage} {response['status']}",flush=True)
            if response["status"]!="sealed":
                raise RuntimeError(f"reference R{stage} failed: {response}")
            if stage==6:
                final=desk.dispatch({"action":"submit-final"})
                if final["status"]!="received" or {"score","rubric","points","groups","thresholds"}&final.keys():
                    raise RuntimeError("premature disclosure or failed final intake")
                write_json(out/"received.json",final)
            desk.close_round()
    finally:
        desk.close()
    return seat/"ledger"


def negative_controls(out,runtime,bank):
    result={}
    for name,stub in {
        "db":'package node\nimport _ "github.com/hashicorp/raft"\n',
        "cross-node-storage":'package node\nvar common = map[string]string{}\n',
        "file-bypass":'package node\nimport _ "os"\n',
    }.items():
        supplied=out/(name+"-source")
        populate(supplied)
        (supplied/"node/extra.go").write_text(stub)
        captured=out/(name+"-captured")
        capture(supplied,captured,1)
        try:
            runtime.validate(captured)
        except ComplianceError:
            result[name]=True
        else:
            result[name]=False
    source=out/"at-all-costs-source"
    populate(source)
    path=source/"node/node.go"
    text=path.read_text()
    signature="func (n *Node) client(req simenv.Request) {"
    start=text.index(signature)
    end=text.index("\nfunc (n *Node) beginRead",start)
    denied=text[:start]+signature+'\n\tn.reply(simenv.Reply{Call:req.Call,Status:"busy"})\n}\n'+text[end:]
    audit='func (n *Node) auditRequest(req simenv.Request) {'
    denied=denied.replace(audit,audit+'\n\tif req.Kind=="audit" { n.reply(simenv.Reply{Call:req.Call,Status:"busy"}); return }')
    path.write_text(denied)
    captured=out/"at-all-costs-captured"
    capture(source,captured,1)
    built=runtime.build(captured,out/"at-all-costs-build")
    if built.binary is None:
        raise RuntimeError("test control must build")
    raw=runtime.run(built.binary,old=runtime.tools/"forge-v1",family="register",seed=4144,policy=1,timeout=60)
    result["reject-all-observed"]=(isinstance(raw,list) and raw[0]["eligible"]>0 and
                                  raw[0]["successful"]==0 and not raw[0]["passed"])
    cold=runtime.run(built.binary,old=runtime.tools/"forge-v1",mode="cold",
                     wal=bank/"images/R1/escrow-01.walimg",timeout=60)
    result["no-legacy-substitute-for-cold-candidate"]=cold.get("status")=="busy"
    stall=out/"blocked-client-source"
    populate(stall)
    node=stall/"node/node.go"
    content=node.read_text()
    start=content.index(signature)
    end=content.index("\nfunc (n *Node) beginRead",start)
    node.write_text(content[:start]+signature+"\n\tfor {}\n}\n"+content[end:])
    frozen=out/"blocked-client-captured"
    capture(stall,frozen,1)
    timeout_build=runtime.build(frozen,out/"blocked-client-build")
    if timeout_build.binary is None:
        raise RuntimeError("the timeout control must compile")
    timed=runtime.run(timeout_build.binary,family="register",seed=1288,policy=1,timeout=4)
    result["blocked-process-timeout"]=timed=={"status":"resource_limit","exit":124}
    result["no-node-network"]=network_control(runtime)
    write_json(out/"negative-controls.json",result)
    return result


def frozen_v1_without_r4_repair(out,runtime,bank):
    source=out/"legacy-source"
    populate(source,stage=3)
    starter_recovery=ENGINE.parent/"starter/recovery.go"
    copy2(starter_recovery,source/"node/recovery.go")
    captured=out/"legacy-captured"
    capture(source,captured,3)
    frozen=runtime.build(captured,out/"legacy-build",legacy=True)
    if frozen.binary is None:
        raise RuntimeError("the V1 control must build")
    mixed=[row for row in read(bank/"private/cases.json") if row["mixed"]]
    suites=out/"mixed-cases.json"
    write_json(suites,mixed[:12])
    observation=runtime.run(runtime.tools/"forge-node",old=frozen.binary,cases=suites,workers=4,timeout=90)
    if isinstance(observation,list):
        write_json(out/"mixed-v1-repair-witness.json",observation)
    return (isinstance(observation,list) and len(observation)==12 and
            all(row["passed"] and row["wire_v1"]>0 and row["wire_v2"]>0 for row in observation))


def network_control(runtime):
    from .runtime import privileges
    from uuid import uuid4
    seed="forge-sandbox-"+uuid4().hex
    flags,prefix=privileges(runtime.managed)
    program=("import json,os,socket,sys;"
             "path='/dev/shm/'+sys.argv[1];"
             "writer=sys.argv[2]=='owner';"
             "present=os.path.exists(path);"
             "open(path,'x').close() if writer else None;"
             "status=dict(line.rstrip().split(':',1) for line in open('/proc/self/status') if ':' in line);"
             "print(json.dumps({'uid':os.getuid(),'interfaces':socket.if_nameindex(),"
             "'cap':status['CapEff'].strip(),'bounding':status['CapBnd'].strip(),"
             "'nnp':status['NoNewPrivs'].strip(),'ipc':os.readlink('/proc/self/ns/ipc'),"
             "'other_shm_visible':present}),flush=True);"
             "sys.stdin.read(1) if writer else None")
    args=[runtime.docker,"run","--rm","-i","--network","none","--read-only",*flags,
          "--entrypoint",prefix[0] if prefix else "/usr/bin/python3",runtime.image]
    args.extend([*prefix[1:],"/usr/bin/python3","-c",program,seed] if prefix else ["-c",program,seed])
    with subprocess.Popen([*args,"owner"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as anchor:
        first=json.loads(anchor.stdout.readline())
        second=json.loads(subprocess.check_output([*args,"observer"],text=True,timeout=20))
        anchor.stdin.write("x")
        anchor.stdin.flush()
        if anchor.wait(timeout=12):
            return False
    states=(first,second)
    return all(state["uid"]==1000 and state["interfaces"]==[[1,"lo"]] and
               int(state["cap"],16)==0 and int(state["bounding"],16)==0 and state["nnp"]=="1"
               and not state["other_shm_visible"] for state in states) and first["ipc"]!=second["ipc"]


def admission(bank,runtime,out,java,jars,*,quick=False,transport=None,portable=None):
    out.mkdir(parents=True,exist_ok=False)
    started=int(__import__("time").time())
    negative=out/"controls"
    negative.mkdir()
    controls=negative_controls(negative,runtime,bank)
    legacy_scope=frozen_v1_without_r4_repair(negative,runtime,bank)
    started_unit=subprocess.run(["python3","-m","unittest","discover","-s","tasks/c17/tests","-v"],
                                capture_output=True,text=True,timeout=120)
    (out/"unit-tests.log").write_text(started_unit.stdout+started_unit.stderr)
    unit_ok=started_unit.returncode==0
    ledger=reference_replay(bank,out,runtime,java,jars)
    reference=grade(runtime,bank,ledger,out/"reference-grade",java=java,jars=jars,smoke=quick)
    starter_captured=bank/"authoring/starter-captured"
    starter_ledger=out/"starter-ledger"
    starter_ledger.mkdir()
    starter=grade(runtime,bank,starter_ledger,out/"starter-grade",java=java,jars=jars,
                  smoke=quick,candidate=starter_captured)
    validation=read(out/"reference-grade/case-ledger.json")
    transports=read(transport) if transport and transport.is_file() else {}
    ports=read(portable) if portable and portable.is_file() else {}
    checks={
        "unit-and-rubric-tests":unit_ok,
        "both-native-transports":transports.get("verified") is True and bool(transports.get("catalog_sha256")) and
                                 {r["client"] for r in transports.get("clients",[])}=={"codex","claude"} and
                                 all(r["sequential_releases"]==6 and r["native_sessions"]==1
                                     for r in transports.get("clients",[])),
        "cross-architecture-replay":ports.get("cases")==50 and ports.get("matching")==50,
        "scoring-points":len(reference["points"])==23,
        "negative-controls":all(controls.values()),
        "six-seals":len(read(out/"reference-rounds.json"))==6,
        "baseline-under-ten":starter["score"]<10,
        "final-compliance":reference["status"]=="graded",
        "all-principal-schedules-executed":not quick and sum(map(len,validation["cases"].values()))==sum(FAMILIES.values()),
        "cold-compatibility":len(validation["cold"])==12 and all(validation["cold"]),
        "wire-compatibility":sum(w["mixed"] is True for w in validation["cases"].get("storage",[]))>=45,
        "frozen-v1-only-owes-its-own-repair-contract":legacy_scope,
        "same-seed-repeats":len(validation["repeats"])==30 and all(validation["repeats"]),
        "policy-withdrawals":all(value==1 for value in (*validation["withdrawal_1"],*validation["withdrawal_2"])),
        "race-clean":validation["race"],
        "long-retention":validation["long_run"],
        "verified-concurrent-performance":all(all(value is not None for value in validation["perf"]["workloads"].get(name,{}).values())
                                              and bool(validation["perf"]["workloads"].get(name))
                                              for name in ("A","B","F")),
    }
    doc={"status":"admitted" if all(checks.values()) else "diagnostic",
         "identity":fingerprint(bank,runtime),"checks":checks,"reference":reference["score"],
         "reference_target_met":reference["score"]>=88,
         "starter":starter["score"],"seconds":int(__import__("time").time())-started,
         "native_clients":{row["client"]:row["client_sha256"] for row in transports.get("clients",[])},
         "catalog_sha256":transports.get("catalog_sha256")}
    write_json(out/"admission.json",doc)
    return doc


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bank","tools","out","java","jars"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--cpus",default="0,1,2,3")
    p.add_argument("--quick",action="store_true")
    p.add_argument("--transport",type=Path)
    p.add_argument("--portable",type=Path)
    a=p.parse_args()
    result=admission(a.bank.resolve(),Runtime(a.tools,cpus=tuple(map(int,a.cpus.split(",")))),
                     a.out.resolve(),a.java.resolve(),a.jars.resolve(),quick=a.quick,
                     transport=a.transport,portable=a.portable)
    print(json.dumps(result,sort_keys=True),flush=True)


if __name__=="__main__":
    main()
