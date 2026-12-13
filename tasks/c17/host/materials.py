"""Prepare fixed release exhibits and the operator-only scenario bank."""

import argparse
from hashlib import sha256
from pathlib import Path
import json
import os
import secrets
from shutil import copy2,copytree
import subprocess
from tempfile import TemporaryDirectory

from tasks.protocol import C17_INSTANCE as INSTANCE, C17_MATERIAL as MATERIAL

from .runtime import ENGINE,TASK,Runtime,capture,hash_file,populate,read,write_json
from .scoring import FAMILIES
from .stakeholders import topics
from .elle import Elle

PUBLIC=TASK/"public"
RELEASES={
    1:("register",),
    2:("register","transactions","bank"),
    3:("register","transactions","bank","topology","clock"),
    4:("register","transactions","bank","topology","clock","storage"),
    5:("register","transactions","bank","topology","clock","storage","resources"),
    6:("register","transactions","bank","topology","clock","storage","resources","region"),
}

DOSSIERS={
    1: {
        "cresta/directory-notice.md": ("Directory receipt E-11", "The first durable frame and the recoverable directory entry are separate. The Cresta recorder distinguishes the file completion from the parent directory acknowledgement."),
        "cresta/recovery-cut.md": ("Observer cut", "Exercise the isolated incumbent after a surviving majority has already committed a new assertion. A missing client reply is represented as an open interval in the history."),
    },
    2: {
        "clearing/INC-2026-104.md": ("Unverified diagnosis INC-2026-104", "The duty engineer suspects early MVCC collection behind a repeated settlement. Compare the unknown outcome with the logical request ID in the repeat journal and the observed account deltas before changing retention."),
        "clearing/known-outcomes.md": ("Clearing response timeline", "The time-out entry left an unknown decision. A reconnect repeats the logical ID and uses a new call number. The reconciled transaction remains tied to the original payload."),
        "clearing/storage-retention.md": ("Retained versions", "The version archive remains in service. A retry is limited by its signed validity window; the application sees an explicit expiration when an old version is gone."),
    },
    3: {
        "bridge/glass-cut.md": ("Routing handoff survey", "The boundary marker belongs to the new interval. Journal the final cut once and transfer exactly that view, including all acknowledged work. Later unrelated writes may continue."),
        "telemetry/clock-transfer.md": ("Cresta clock instrument transfer", "Time uncertainty above 150 ms invalidates the local fast path. A resumed process can have elapsed monotone time while its actor received no ticks. Fresh quorum evidence can restore service."),
    },
    4: {
        "board/CAB-2026-18.md": ("Approved selective change CAB-2026-18", "ClearBank returns to a fresh ReadIndex and synchronous acknowledgement boundary. Preserve Telemetry's bounded lease and batching, the shared replication contract and the frozen WAL reader."),
        "board/peer-change.md": ("Peer-floor receipt", "Keep the V1 incarnation immutable. Capability advertisements can change on reboot. The new framing is authorized peer by peer, with backwards compatibility for logged data."),
    },
    5: {
        "performance/PERF-INC-2026-27.md": ("Unverified diagnosis PERF-INC-2026-27", "A preliminary account attributes the queue to election churn. Compare the measured term transitions and the healthy quorum's device path. The affected follower has a measured delay uplift."),
        "board/CAB-2026-33.md": ("Approved selective change CAB-2026-33", "Restore verified read-only Escrow prefix inspection for damaged exhibits. Retain ClearBank's commit contract and Bridge's routed transaction decisions. Archive assets are immutable."),
        "escrow/sealed-image-instructions.md": ("Exhibit intake", "Audit uses a copy of the sealed bytes, has no transport side effects and can report the last verified prefix. Do not confuse the source exhibit with a healed replica."),
    },
    6: {
        "signoff/receipt-chain.md": ("Receipt chain", "The final intake expects the identical source sealed for R6. Record actual outcomes for earlier cold boots and the current candidate's resource behavior."),
        "signoff/replay-comparison.md": ("Replay comparison", "Compare normalized effect histories and state roots. Keep wall timings separate from virtual-time determinations and architecture-stable artifacts."),
    },
}


def receipt_json(out,body):
    out.parent.mkdir(parents=True,exist_ok=True)
    write_json(out,body)


def text(out,body):
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(body.rstrip()+"\n")


def build_tools(go, output):
    output.mkdir(parents=True,exist_ok=True)
    write_json(output/"toolchain.json",{"go":str(go),"go_sha256":hash_file(go)})
    env={**os.environ, "GOTOOLCHAIN":"local", "GOPROXY":"off", "GOSUMDB":"off",
         "GOMAXPROCS":"4", "CGO_ENABLED":"0"}
    for name in ("forge-operator","forge-ast","forge-node"):
        subprocess.run([str(go),"build","-trimpath","-buildvcs=false","-mod=vendor",
                        "-o",str(output/name),"./cmd/"+name],cwd=ENGINE,env=env,check=True,timeout=125)
    subprocess.run([str(go),"build","-trimpath","-buildvcs=false","-mod=vendor",
                    "-ldflags","-X main.compiledCeiling=1","-o",str(output/"forge-v1"),"./cmd/forge-node"],
                   cwd=ENGINE,env=env,check=True,timeout=125)


def local_run(tools, *, binary=None, legacy=None, timeout=120, **options):
    cmd=[str(tools/"forge-operator")]
    if binary:
        cmd.extend(["--binary",str(binary)])
    if legacy:
        cmd.extend(["--old",str(legacy)])
    for name,value in options.items():
        key="--"+name.replace("_","-")
        if isinstance(value,bool):
            if value:
                cmd.append(key)
        else:
            cmd.extend([key,str(value)])
    env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"LC_ALL":"C","GOMAXPROCS":"4"}
    call=subprocess.run(cmd,capture_output=True,text=True,env=env,timeout=timeout)
    if call.returncode:
        raise RuntimeError(call.stderr[-1800:])
    if "out" in options and options.get("mode")!="images":
        return read(options["out"])
    return json.loads(call.stdout)


def seed_for(salt,family,index):
    digest=sha256(salt+family.encode()+index.to_bytes(4,"little")).digest()
    return int.from_bytes(digest[:8],"little")


def make_private_bank(bank, previous=None):
    private=bank/"private"
    private.mkdir()
    if previous is not None:
        for name in ("seed-salt.bin","cases.json","resources.json","retries.json","repeat.json","race.json"):
            copy2(previous/"private"/name,private/name)
        rows=read(private/"cases.json")
        if len(rows)!=500 or len({r["seed"] for r in rows})!=500:
            raise ValueError("previous bank must contain exactly 500 unique seeds")
        return
    salt=secrets.token_bytes(32)
    file=private/"seed-salt.bin"
    file.write_bytes(salt)
    file.chmod(0o600)
    rows=[{"id":f"{family}-{i:03}","family":family,"seed":seed_for(salt,family,i),
           "mixed":family=="storage" and i<50}
          for family,count in FAMILIES.items() for i in range(count)]
    if len({r["seed"] for r in rows})!=500:
        raise AssertionError("hidden seeds must be unique")
    receipt_json(private/"cases.json",rows)
    for label,size,family in (("resources",15,"resources"),("retries",20,"retries"),
                              ("repeat",30,"register"),("race",50,"transactions")):
        cases=[{"id":f"{label}-{i:03}","family":family,"seed":seed_for(salt,label,i)} for i in range(size)]
        receipt_json(private/(label+".json"),cases)


def publish(tools,work,bank,starter,runtime,java=None,jars=None):
    materials=bank/"materials"
    materials.mkdir()
    for name in ("TASK_CONTRACT.md","WAL_V1.md"):
        copy2(PUBLIC/name,materials/name)
    public_cases={}
    for stage in range(1,7):
        root=materials/f"R{stage}"
        root.mkdir()
        copy2(PUBLIC/"orders"/f"R{stage}.md",root/"WORK_ORDER.md")
        for relative,(heading,content) in DOSSIERS[stage].items():
            text(root/relative,"# "+heading+"\n\n"+content)
        if stage==1:
            copytree(PUBLIC/"contracts",root/"contracts")
            copy2(TASK/"data/SOURCES.md",root/"Source-attribution.md")
        receipt_json(root/"stakeholder-topics.json",topics(stage))
        profiles=[]
        for family in RELEASES[stage]:
            for index in range(2):
                seed=seed_for(b"faultforge-public-release",family,100*stage+index)
                case={"id":f"release-{stage}-{family}-{index}","family":family,"seed":seed,
                      "mixed":family=="storage" and index==1}
                profiles.append(case)
                public_cases[case["id"]]=case
        requested=work/f"public-R{stage}.json"
        write_json(requested,profiles)
        good=local_run(tools,cases=requested,trace=True,workers=3,policy=stage)
        bad=local_run(tools,binary=starter,cases=requested,trace=True,workers=3,policy=stage)
        for left,right in zip(good,bad,strict=True):
            label=left["id"]
            for row,role in ((left,"calibration"),(right,"starter")):
                group=root/"observations"/label/role
                receipt_json(group/"client-calls.json",row.pop("history",[]))
                sequence=row.pop("trace",[])
                # Packet and device histories contain actual events from this run.
                text(group/"device-network.jsonl","\n".join(json.dumps(x,sort_keys=True) for x in sequence))
                row.pop("checks")
                row.pop("passed")
                receipt_json(group/"run.json",row)
        receipt_json(root/"public-replay-index.json",
                     [{"name":r["id"],"suite":r["family"],"seed":r["seed"],"mixed":r["mixed"]} for r in profiles])
    receipt_json(bank/"public-cases.json",public_cases)
    if java and jars:
        root=materials/"R2"/"independent-checks"
        with Elle(java,jars,work/"elle") as observer:
            for case in ("release-2-transactions-0","release-2-transactions-1"):
                for role in ("calibration","starter"):
                    source=materials/"R2"/"observations"/case/role/"client-calls.json"
                    results=observer.history(read(source))
                    for tenant,result in results.items():
                        receipt_json(root/case/role/(tenant+".json"),
                                     {"result":result.status,"anomalies":result.anomalies,"verifier":"Elle 0.2.8"})
                        if result.raw:
                            text(root/case/role/(tenant+".edn"),result.raw)
    root=materials/"R5"/"measurements"
    for workload in ("A","B","F"):
        for role,binary in (("calibration",tools/"forge-node"),("starter",starter)):
            for shape in ("normal","slow-follower"):
                group=root/workload/role/shape
                profiles=group/"native-profiles"
                profiles.mkdir(parents=True)
                observed=local_run(tools,binary=binary,mode="load",workload=workload,seed=3982,
                                   operations=700,slow_follower=shape=="slow-follower",profiles=profiles)
                receipt_json(group/"workload.json",observed)
                for kind,body in runtime.profile_top(binary,profiles).items():
                    text(group/(kind+"-top.txt"),body)
    for stage in range(1,7):
        release=materials/f"R{stage}"
        checksum=[]
        for path in sorted(release.rglob("*")):
            if path.is_file() and path.name!="SHA256SUMS":
                checksum.append(f"{hash_file(path)}  {path.relative_to(release).as_posix()}")
        text(release/"SHA256SUMS","\n".join(checksum))
    return materials


def prepare(go,tools,bank,runtime,*,previous=None,java=None,jars=None):
    bank.mkdir(parents=True,exist_ok=False)
    bank.chmod(0o700)
    work=bank/"authoring"
    work.mkdir()
    build_tools(go,tools)
    make_private_bank(bank,previous)
    source=work/"starter-source"
    populate(source,starter=True)
    captured=work/"starter-captured"
    capture(source,captured,1)
    built=runtime.build(captured,work/"starter-build")
    if built.binary is None:
        raise RuntimeError("starter did not compile: "+built.diagnostic)
    shutil_binary=tools/"forge-starter"
    copy2(built.binary,shutil_binary)
    images=bank/"images"
    atlas=local_run(tools,mode="images",out=images)
    receipt_json(bank/"private"/"cold-atlas.json",atlas)
    for version,selected in (
        ("R1",[r for r in atlas if not r["damaged"]]),
        ("R5",[r for r in atlas if r["damaged"]]),
    ):
        burn=images/version
        burn.mkdir()
        for row in selected:
            (images/row["file"]).rename(burn/row["file"])
        public=[{k:v for k,v in row.items() if k!="state_sha256"} for row in selected]
        receipt_json(burn/"inventory.json",public)
    publish(tools,work,bank,shutil_binary,runtime,java,jars)
    receipt_json(bank/"prepared.json",{
        "instance":INSTANCE,"material":MATERIAL,"starter_sha256":hash_file(shutil_binary),
        "reference_sha256":hash_file(tools/"forge-node"),"legacy_sha256":hash_file(tools/"forge-v1"),
        "cases_sha256":hash_file(bank/"private/cases.json"),
    })


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("go","tools","bank"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--previous-bank",type=Path)
    p.add_argument("--java",type=Path)
    p.add_argument("--jars",type=Path)
    p.add_argument("--image",default="lwmb-c17:runtime")
    p.add_argument("--cpus",default="0,1,2,3")
    a=p.parse_args()
    bank,tools=a.bank.resolve(),a.tools.resolve()
    prepare(a.go.resolve(),tools,bank,Runtime(tools,image=a.image,cpus=tuple(map(int,a.cpus.split(",")))),
            previous=a.previous_bank.resolve() if a.previous_bank else None,java=a.java,jars=a.jars)
    print(json.dumps(read(bank/"prepared.json"),sort_keys=True))


if __name__=="__main__":
    main()
