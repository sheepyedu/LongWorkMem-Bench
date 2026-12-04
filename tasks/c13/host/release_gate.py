"""Freeze a measured offline release and verify it before opening the live provider."""

import argparse
from contextlib import closing
import gzip
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import tarfile

from tasks.protocol import C13_SCORING
from tasks.c13.workstation import COUNTS, scope, stats
from .fingerprint_corpus import load
from .participant_network import require_offline
from .performance import ARCHIVE_ITERATIONS
from .scoring import WEIGHTS, grade_submission
from .source_audit import audit_source

BANDS = {"L2": (0, 28), "L3": (0, 48), "L4": (82, 88), "L5": (95, 98)}
ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "tasks/c13"


def data(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    h=sha256()
    with Path(path).open("rb") as stream:
        while chunk:=stream.read(1<<20):
            h.update(chunk)
    return h.hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError("Incomplete C13 release: "+reason)


def sources():
    files={p.relative_to(ROOT).as_posix():p for p in PACKAGE.rglob("*")
           if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc",".pyo")}
    for name in ("tasks/__init__.py","tasks/protocol.py","tasks/w1/__init__.py","tasks/w1/gateway.py",
                 "tests/test_c13_release.py"):
        files[name]=ROOT/name
    return files


def rootfs_digest(root):
    root=Path(root)
    h=sha256()
    for p in sorted(root.rglob("*")):
        s=p.lstat()
        if stat.S_ISLNK(s.st_mode):
            value=os.readlink(p)
        elif stat.S_ISREG(s.st_mode):
            value=digest(p)
        else:
            value=""
        line=[p.relative_to(root).as_posix(),s.st_mode,s.st_uid,s.st_gid,value]
        h.update(json.dumps(line,ensure_ascii=True,separators=(",",":")).encode()+b"\n")
    return h.hexdigest()


def evidence(config):
    paths={k:Path(v).resolve(strict=True) for k,v in config.items()}
    refs={}
    def read(key,file=None):
        p=paths[key]/file if file else paths[key]
        refs[str(p)]=digest(p)
        return data(p)
    public=stats(5)
    handover=read("handover_replay")
    require(handover["public"]==public and set(handover["tiers"])==set(BANDS),
            "release material used for the control handoff replay")
    frontend=read("frontend_guard_replay")
    frontend_outcomes={row["case"]:row["passed"] for row in frontend}
    require(len(frontend)==len(frontend_outcomes)
            and all(frontend_outcomes.get(tier) is True for tier in ("L4","L5"))
            and any(result is False for result in frontend_outcomes.values()),
            "isolated frontend instrumentation replay")
    frontend_seals={row["case"]:row["submission_id"] for row in frontend}
    schedule=read("native_schedule_replay")
    stage_seals={(row["case"],row["stage"]):row for row in schedule}
    require(len(schedule)==len(stage_seals)
            and all(stage_seals.get((tier,stage),{}).get("passed") is True
                    for tier in ("L4","L5") for stage in range(1,5))
            and any(row["stage"]>=2 and row["passed"] is False for row in schedule),
            "scheduled native handoff replay")
    if "platform_replay" in paths:
        ports=read("platform_replay")
        require(ports["crun"]["exit"]==0 and ports["arm64"]["machine"]=="AArch64"
                and ports["amd64"]["sgast_sha256"]==ports["arm64"]["sgast_sha256"]==ports["crun"]["sgast_sha256"]
                and ports["arm_cpython"]["cache_sha256"]==ports["crun"]["sgast_sha256"]
                and ports["arm_cpython"]["elf_violations"]==[] and ports["arm_cpython"]["uid"]==1000
                and ports["reviewed_elf_check"]=={"amd64":[],"arm64":[]},
                "portable native ABI and ELF review")
    info=scope()
    require(tuple(r["files"] for r in public["stages"])==COUNTS and public["files"]==sum(COUNTS),"material counts")
    require(len(info["upstream"]["dialects"])==26 and len(info["c13_extensions"]["dialects"])==6 and
            len(info["optimizer_order"])==15 and info["feedback_mode"]=="blind","compiler scope")
    oracle=read("oracle")
    full=oracle["observations"]
    require(all(full[k]==1 for k in ("A1","A2","A3","A5","A6","A7")) and full["A4"][0]==1
            and full["A4"][1]>=.4 and full["A4"][2]==1 and oracle["caches"]==30,"Python oracle")
    probes=read("role_probe")
    require(probes["agent"]["uid"]==1000 and probes["verifier"]=={"uid":1000,"direct_network":"ENETUNREACH","databases":[]}
            and probes["agent"]["preview"]["duckdb"]["result_sha256"]==probes["agent"]["preview"]["sqlite"]["result_sha256"],
            "OCI roles or rehearsal databases")
    require(set(probes["agent"]["commands"])>={"gcc","g++","clang","cmake","ninja","python3","rg"}
            and probes["agent"]["public_tests"]["ok"] and probes["agent"]["upstream_tests"]==537,
            "participant toolchain and complete upstream test suite")
    starter=probes["agent"]["r1_frontend"]
    require(not starter["ok"] and len(starter["checks"])==16
            and all(row.get("reference_calls") for row in starter["checks"]),
            "R1 starter frontend control")
    references=probes["references"]
    require(len(references["stages"])==5 and all(s["callbacks"] and s["dialects"]==32 and s["rules"]==15
            for s in references["stages"]) and [s["public_smoke_checks"] for s in references["stages"]]==[3,9,10,11,11],
            "stage-specific Python references and public smoke suites")
    proxy=read("proxy")
    statuses={k:v[1] for k,v in proxy["requests"].items()}
    require(len([v for v in statuses.values() if "403" in v])>=3 and any(v.startswith("200") for v in statuses.values()),
            "HTTP and CONNECT controls")
    levels=read("controls","summary.json")
    require(set(levels)=={"L0-starter-python","L1-package-copy","L1-automatic-translation","L1-python-fallback"}
            and all(v["total"]==0 and v["layers"] for v in levels.values()),"negative controls")
    triggered=set()
    for label in levels:
        x=read("controls",f"{label}/evidence.json")
        triggered.update(k for k,v in x["audit"]["layers"].items() if v)
    for record in read("layers").values():
        require(record["score"]==0,"layer positive control")
        triggered.update(k for k,v in record["audit"]["layers"].items() if v)
    require(triggered=={f"L{i}" for i in range(1,7)},"six independent controls")
    transport=read("transport")
    require_offline(read("transport_network"))
    seals=read("transport_seals")
    require(set(seals["before"])=={"agent","verifier","hybrid","sidecar"} and seals["before"]==seals["after"],
            "unchanged role templates across native transport")
    cumulative=[r["cumulative"] for r in public["stages"]]
    require(transport["fixture"] and len(transport["sessions"])==1 and transport["requests"]
            and not transport["integrity_findings"] and not transport["review_flags"] and transport["terminal_channels"]
            and [r["visible_files"] for r in transport["requests"]]==[*cumulative,cumulative[-1]],
            "offline native transport")
    review=read("transport_review")
    require(review["flags"]==0 and len(review["release_clock"])==5 and review["terminal_processes"]>=5
            and review["records"]["provider-request"]==len(transport["requests"]),
            "per-request, per-terminal and release-clock replay")
    if "claude_transport" in paths:
        claude=read("claude_transport")
        require_offline(read("claude_network"))
        controller=read("claude_controller")
        require(controller["network"]=="none" and controller["uid"]==62232,"isolated Claude controller")
        require(read("claude_seals")==seals and claude["fixture"] and len(claude["sessions"])==1
                and claude["terminal_processes"]>=5 and not claude["integrity_findings"]
                and not claude["review_flags"]
                and all(r["status"]==200 for r in claude["requests"])
                and [r["visible_files"] for r in claude["requests"] if r["workspace_tool"]]==[*cumulative,cumulative[-1]],
                "offline Claude Code transport and release clock")
    for name in ("task_tests","public_tests","cross_tests"):
        p=paths[name]
        refs[str(p)]=digest(p)
        text=p.read_text()
        require("Ran " in text and text.rstrip().endswith("OK"),name)
    corpus=load(paths["fingerprints"])
    refs[str(paths["fingerprints"])]=digest(paths["fingerprints"])
    levels=dict(levels)
    for tier,(low,high) in BANDS.items():
        grade=read(tier,"grade/score.json")
        obs=read(tier,"grade/observations.json")
        audit=read(tier,"grade/compliance.json")
        receipts=read(tier,"receipts.json")
        phase=handover["tiers"][tier]
        require(phase["verified"] and phase["receipts"]==len(receipts)
                and phase["sha256"]==receipts[-1]["sha256"],tier+" corrected public handoff replay")
        if tier in ("L4","L5"):
            require(receipts[0].get("round_passed") is True and receipts[0].get("round")=="R2",
                    tier+" passed the native R1 handoff")
        if "platform_replay" in paths:
            elf=ports["x86_controls"][tier]
            require(elf["source_sha256"]==receipts[-1]["sha256"] and elf["original"]==elf["reviewed"]==[],
                    tier+" clean native dependency replay")
        require(audit["passed"] and receipts[-1]["manifest_valid"] and grade==grade_submission(True,obs),
                tier+" original measurements and source receipt")
        require(set(grade["items"])==set(WEIGHTS) and low<=grade["total_score"]<=high,
                f"{tier} measured {grade['total_score']:.3f}, accepted range [{low}, {high}]")
        rate=read(tier,"grade/functional.json")
        require(len(rate["A4_rules"])==15 and len(rate["A4"])==80 and len(rate["A1"])==600 and
                len(rate["A2"])==200 and len(rate["A3"])==100,tier+" logical and physical witnesses")
        if tier=="L2":
            require(obs["A4"][1]==0 and grade["items"]["C2"]==0,tier+" optimizer no-op detection")
        fuzz=read(tier,"grade/fuzz.json")
        require(fuzz["bad_count"]==50000 and fuzz["valid_count"]==10000,tier+" fuzz")
        paired=read(tier,"grade/paired.json")
        cpu=paired["affinity_cpu"]
        pairs=paired["pairs"]
        require(type(cpu) is int and cpu>=0 and set(pairs)=={
                "C1","C2","C3_500","C3_750","C3_1000","C3_1500","C3_2000","C4","C5"},
                tier+" complete paired timing evidence")
        for item,observations in pairs.items():
            rows=observations["pairs"] if item=="C4" else observations
            require(len(rows)==3 and all(len(row)==2 for row in rows),tier+" paired timing trials")
            require(all("failed" in sample or sample.get("affinity_cpu")==cpu for row in rows for sample in row),
                    tier+" paired timing worker affinity")
            if item=="C5":
                require(all("failed" in sample or sample.get("operations")==ARCHIVE_ITERATIONS
                            for row in rows for sample in row),tier+" archive latency sample size")
        for name in ("steady","leaks","D1","D3","D4","determinism","build","history"):
            read(tier,f"grade/{name}.json")
        intake=paths[tier]/"intake.sqlite"
        refs[str(intake)]=digest(intake)
        if tier in ("L4","L5"):
            with closing(sqlite3.connect(intake.as_uri()+"?mode=ro",uri=True)) as cx:
                sealed=dict(cx.execute("SELECT stage,snapshot FROM seals WHERE stage<=4"))
            require(frontend_seals[tier]==sealed.get(1),tier+" frontend instrumentation source seal")
            require(all(stage_seals[tier,stage]["submission_id"]==sealed.get(stage) for stage in range(1,5)),
                    tier+" scheduled native handoff source seals")
        # Re-check the sealed code if the indexed set of prohibited sources has expanded.
        from tasks.c13.public.intake_contract import inventory
        from .desk import canonical,checksum
        submitted=inventory(paths[tier]/"grade/final-source")
        require(checksum(canonical({k:checksum(v) for k,v in submitted.items()}).encode())==receipts[-1]["sha256"],
                tier+" frozen source")
        for name,blob in submitted.items():
            if name.startswith(("src/","bindings/","include/")) or name in ("CMakeLists.txt","Makefile"):
                require(not audit_source(blob.decode(),name,corpus),tier+" static fingerprint")
        levels[tier]={"total":grade["total_score"],"source_sha256":receipts[-1]["sha256"]}
    report={"evidence":refs,"levels":levels,"public":public,"scoring":C13_SCORING}
    if "claude_transport" in paths:
        report["claude_controller"]=controller
    return report


def freeze(config,destination):
    config=data(config)
    require("claude" not in config["tools"] or "claude_transport" in config["evidence"],
            "Claude executable requires an offline native transport")
    report=evidence(config["evidence"])
    from .role_reference import fingerprints
    images=config["images"]
    require(fingerprints(Path(images["hybrid"]),Path(images["sidecar"]))==data(config["evidence"]["role_probe"])["references"]["files"],
            "installed reference fingerprints")
    dest=Path(destination)
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    files=sources()
    payloads={"code/"+k:v for k,v in files.items()}
    report["code"]={name:digest(path) for name,path in files.items()}
    for name in ("fingerprints","source_lock"):
        payloads["private/"+name+".json"]=Path(config["evidence"][name])
    report["images"]={name:{"path":path,"sha256":rootfs_digest(path)} for name,path in config["images"].items()}
    require({k:v["sha256"] for k,v in report["images"].items()}==data(config["evidence"]["transport_seals"])["after"],
            "role images match the measured native transport")
    report["tools"]={name:{"path":path,"sha256":digest(path)} for name,path in config["tools"].items()}
    archive=dest/"c13-evaluator.tar.gz"
    with archive.open("xb") as raw,gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0) as gz,tarfile.open(fileobj=gz,mode="w|") as tar:
        extra=json.dumps(report,sort_keys=True,indent=2).encode()
        for name,path in sorted({**payloads,"evidence-index.json":None}.items()):
            b=path.read_bytes() if path else extra
            meta=tarfile.TarInfo(name)
            meta.mode=0o755 if path and os.access(path,os.X_OK) else 0o644
            meta.size=len(b)
            tar.addfile(meta,io.BytesIO(b))
    report["archive"]={"name":archive.name,"sha256":digest(archive)}
    with (dest/"manifest.json").open("x") as stream:
        json.dump(report,stream,sort_keys=True,indent=2)
    return report["archive"]


def check(manifest,roles=None,tools=None):
    manifest=Path(manifest)
    report=data(manifest)
    require(report["archive"]["sha256"]==digest(manifest.parent/report["archive"]["name"]),"evaluator archive")
    require(report["code"]=={n:digest(p) for n,p in sources().items()} and report["public"]==stats(5)
            and report["scoring"]==C13_SCORING,"release code and public workspace")
    for path,checksum in report["evidence"].items():
        require(digest(path)==checksum,"sealed calibration evidence")
    for tier,(low,high) in BANDS.items():
        require(low<=report["levels"][tier]["total"]<=high,tier)
    for names,key,fn in ((roles,"images",rootfs_digest),(tools,"tools",digest)):
        for name,value in (names or {}).items():
            match=report[key][name]
            require(Path(value).resolve()==Path(match["path"]).resolve() and fn(value)==match["sha256"],name)
    return report["archive"]["sha256"]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path)
    parser.add_argument("destination",type=Path)
    a=parser.parse_args()
    print(json.dumps(freeze(a.config,a.destination)))
