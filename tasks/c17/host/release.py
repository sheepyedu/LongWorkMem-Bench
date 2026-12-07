"""Publish and verify the public C17 desk and the original continuous trajectories."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory, TemporaryFile

import zstandard

from tasks.c16.host.release import _archive, restore_directory
from tasks.c16.host.review import safe_json_lines, transcript_paths

from .grade import checked_seals
from .materials import MATERIAL, PUBLIC
from .native import prompt
from .review import SECRETS
from .runtime import PRIVATE_MARKERS, hash_file, populate, read, tree_digest, write_json

WORK_ORDERS = tuple(range(1,7))
CLAUDE_VISIBLE = {"text","tool_use","tool_result"}
ROOT_PATH = re.compile(r"/root/orca/workspaces/LongWorkMem-Bench/[^/\s\"']+")
BEARER = re.compile(r"(?i)(authorization[\s\"']*[:=][\s\"']*bearer\s+)[a-z0-9_./+-]{24,}")


def scrub(value):
    if isinstance(value,str):
        value=ROOT_PATH.sub("<operator>",value)
        value=BEARER.sub(r"\1[credential]",value)
        return SECRETS.sub("[credential]",value)
    if isinstance(value,dict):
        return {scrub(key):scrub(item) for key,item in value.items()}
    if isinstance(value,list):
        return [scrub(item) for item in value]
    return value


def validate_visible(root):
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"symbolic link in publication: {path.relative_to(root)}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"non-regular publication member: {path.relative_to(root)}")
        # The only executable bytes are sealed node binaries. Profiles and WAL
        # files are separately pinned by the published material inventories.
        with path.open("rb") as stream:
            for line in stream:
                if any(marker.encode() in line for marker in PRIVATE_MARKERS):
                    raise ValueError(f"private marker in {path.relative_to(root)}")
                binary=path.name in {"forge-node","forge-v1"} or path.suffix in {".gz",".walimg",".binpb"}
                body=line.decode("utf-8",errors="replace" if binary else "strict")
                if SECRETS.search(body) or BEARER.search(body) or ROOT_PATH.search(body):
                    raise ValueError(f"sensitive text in {path.relative_to(root)}")


def member_path(value):
    name=Path(value)
    if name.is_absolute() or not name.parts or ".." in name.parts:
        raise ValueError("invalid publication member path")
    return name


def verify_work_order(folder, *, attachments=()):
    listed=set()
    for line in (folder/"SHA256SUMS").read_text().splitlines():
        digest,name=line.split("  ",1)
        member=member_path(name)
        if member in listed or hash_file(folder/member)!=digest:
            raise ValueError(f"work-order inventory differs: {folder.name}/{member}")
        listed.add(member)
    actual={path.relative_to(folder) for path in folder.rglob("*") if path.is_file()}
    if actual-set(attachments)!=(listed|{Path("SHA256SUMS")}):
        raise ValueError(f"unlisted work-order files: {folder.name}")
    return listed


def verify_case(root):
    public=read(root/"public-cases.json")
    cases={}
    for round_id in WORK_ORDERS:
        folder=root/"materials"/f"R{round_id}"
        verify_work_order(folder)
        for entry in read(folder/"public-replay-index.json"):
            key=entry["name"]
            if key in cases:
                raise ValueError(f"duplicate public example: {key}")
            cases[key]={"id":key,"family":entry["suite"],"seed":entry["seed"],"mixed":entry["mixed"]}
    if cases!=public:
        raise ValueError("public case index differs from the released work orders")
    for release,count in (("R1",12),("R5",4)):
        folder=root/"images"/release
        images=read(folder/"inventory.json")
        allowed={"inventory.json"}
        for image in images:
            file=member_path(image["file"])
            if len(file.parts)!=1 or hash_file(folder/file)!=image["sha256"] or "state_sha256" in image:
                raise ValueError("public WAL exhibit differs from its inventory")
            allowed.add(file.name)
        if len(images)!=count or {path.name for path in folder.iterdir()}!=allowed:
            raise ValueError(f"unexpected set of {release} WAL exhibits")


def export_case(bank,root):
    root.mkdir()
    for name in ("materials","images"):
        shutil.copytree(bank/name,root/name)
    shutil.copy2(bank/"public-cases.json",root)
    shutil.copy2(PUBLIC/"forge-cli",root)
    populate(root/"starter",starter=True)
    verify_case(root)
    validate_visible(root)


def witnessed_prompts(run):
    seen=set()
    for file in transcript_paths(run.resolve()):
        for _,_,row in safe_json_lines(file):
            if not isinstance(row,dict):
                continue
            message=row.get("payload") or row.get("message") or {}
            if message.get("role")!="user":
                continue
            blocks=message.get("content") or []
            if isinstance(blocks,str):
                seen.add(blocks.strip())
                continue
            for block in blocks:
                if isinstance(block,dict) and isinstance(block.get("text"),str):
                    seen.add(block["text"].strip())
    return seen


def visible_event(client,event):
    kind=event["type"]
    if client=="codex":
        if kind in {"item.started","item.updated","item.completed"}:
            item=event["item"]
            if item.get("type") in {"agent_message","command_execution","file_change"}:
                return {"type":kind,"item":item}
        if kind in {"thread.started","turn.started","turn.completed","turn.failed","error"}:
            return {key:event[key] for key in ("type","message","usage") if key in event}
    elif kind in {"assistant","user"}:
        message=event["message"]
        blocks=[block for block in message.get("content",[])
                if isinstance(block,dict) and block.get("type") in CLAUDE_VISIBLE]
        if blocks:
            return {"type":kind,"content":blocks}
    elif kind in {"system","tool_progress","result"}:
        keys=("type","subtype","tool_name","elapsed_time_seconds","is_error","usage")
        return {key:event[key] for key in keys if key in event}
    return None


def publish_events(source,target,extract,*,intro=None):
    count=0
    with target.open("x") as stream:
        if intro is not None:
            print(json.dumps(intro),file=stream)
        for number,raw,event in safe_json_lines(source):
            if not isinstance(event,dict):
                continue
            row=extract(event)
            if row is not None:
                row={**scrub(row),"source_line":number,"source_sha256":sha256(raw).hexdigest()}
                print(json.dumps(row,ensure_ascii=False,allow_nan=False),file=stream)
                count+=1
    return {"file":target.name,"visible_records":count,"sha256":hash_file(target),
            "original_stream_sha256":hash_file(source)}


def copy_ledger(run,root,attempts):
    original=run/"ledger"
    root.mkdir()
    seals=checked_seals(original)
    observed={row["round"] for row in attempts if row["sealed"]}
    if set(seals)!=observed or 6 not in seals:
        raise ValueError("native events and sealed releases disagree")
    for stage,(folder,_) in seals.items():
        target=root/f"R{stage}"/"seal"
        target.mkdir(parents=True)
        for name in ("receipt.json","forge-node",*(("forge-v1",) if stage==3 else ())):
            shutil.copy2(folder/name,target/name)
        shutil.copytree(folder/"source",target/"source")
    for stage in set(WORK_ORDERS)-observed:
        path=original/f"deadline-R{stage}.json"
        if read(path)!={"round":stage,"status":"unsealed"}:
            raise ValueError("unsealed round has no original deadline receipt")
        shutil.copy2(path,root)
    (root/"final").mkdir()
    shutil.copy2(original/"final/intake.json",root/"final")
    shutil.copytree(original/"final/source",root/"final/source")
    intake=read(root/"final/intake.json")
    if (intake.get("status")!="received" or intake.get("source_sha256")!=seals[6][1]["source_sha256"]
            or intake["source_sha256"]!=tree_digest(root/"final/source")):
        raise ValueError("terminal intake differs from the sealed source")
    return publish_events(original/"tool-events.jsonl",root/"tool-events.jsonl",
                          lambda row:{key:row[key] for key in ("round","start","end","request","response")})


def copy_as_run_releases(run,root,initial):
    originals=run/"archive"
    root.mkdir()
    shutil.copy2(originals/"VERIFIER_NOTICE.md",root)
    for stage in WORK_ORDERS:
        name=f"R{stage}"
        source=originals/name
        attachments=tuple(Path(file) for file in ("previous-receipt.json","legacy-peer.json")
                          if (source/file).is_file())
        verify_work_order(source,attachments=attachments)
        if hash_file(source/"SHA256SUMS")!=hash_file(initial/"materials"/name/"SHA256SUMS"):
            raise ValueError(f"recorded release {name} differs from its original material edition")
        shutil.copytree(source,root/name)
    shutil.copytree(run/"frozen-images",root/"frozen-images")
    for name in ("TASK_CONTRACT.md","WAL_V1.md"):
        shutil.copy2(initial/"materials"/name,root)


def export_trace(run,root,client,initial,audit_path):
    env=read(run/"environment.json")
    attempts=read(run/"native-runs.json")
    chain=[row["session"] for row in attempts]
    releases=[(row["round"],row["attempt"]) for row in attempts]
    if (env.get("fixture") is not False or env["family"]!=client or env["mode"]!="continuous"
            or not chain or len(set(chain))!=1 or not chain[0] or attempts[0]["previous"] is not None
            or not all(row["previous"]==chain[0] for row in attempts[1:])
            or releases!=sorted(set(releases)) or {stage for stage,_ in releases}!=set(WORK_ORDERS)
            or not attempts[-1]["final"]):
        raise ValueError(f"{client} lacks a complete official continuous run")
    prompts=witnessed_prompts(run)
    visible=root/"participant-events"
    visible.mkdir(parents=True)
    rows=[]
    for attempt in attempts:
        release,number=attempt["round"],attempt["attempt"]
        text=prompt(release,number)
        if text not in prompts:
            raise ValueError(f"missing native prompt for {client} R{release} attempt {number}")
        file=f"R{release}-{number}.jsonl"
        index=publish_events(run/file,visible/file,lambda event:visible_event(client,event),
                             intro={"type":"prompt","release":release,"content":text})
        rows.append({**index,"release":release,"attempt":number,"sealed":attempt["sealed"],
                     "exit":attempt["exit"],"elapsed_seconds":attempt["end"]-attempt["start"]})
    tools=copy_ledger(run,root/"ledger",attempts)
    copy_as_run_releases(run,root/"recorded-workstation",initial)
    audit=read(audit_path)
    if audit["private_markers"] or audit["provider_digest_mismatches"] or audit["secret_pattern_alerts"]:
        raise ValueError(f"unresolved audit finding in {client}")
    write_json(root/"trajectory.json",{"client":client,"model":env["model"],"session_count":1,
               "material_seen":env["edition"],"mode":env["mode"],"reasoning_effort":env["reasoning_effort"],
               "usage":audit["usage"],"peak_input_tokens":audit["observed_usage_peak"],
               "operator_records_verified":audit["indexed"],"operator_index_sha256":audit["event_index_sha256"],
               "rounds":rows,"workstation_events":tools})
    validate_visible(root)


def export(bank,initial,codex,claude,audit,out):
    with restore_directory(out) as staged:
        with TemporaryDirectory(dir=staged.parent) as temp:
            root=Path(temp)
            export_case(bank,root/"case")
            for name,run in (("codex",codex),("claude",claude)):
                export_trace(run,root/name,name,initial,audit/f"audit-{name}"/"audit.json")
            archives={name:_archive(root/src,staged,name) for name,src in
                      (("case-1.4","case"),("codex-continuous","codex"),("claude-continuous","claude"))}
        write_json(staged/"archive-index.json",{"schema":1,"material":MATERIAL,"archives":archives})
        sums=[f'{part["sha256"]}  {part["file"]}' for archive in archives.values() for part in archive["parts"]]
        sums.append(f'{hash_file(staged/"archive-index.json")}  archive-index.json')
        (staged/"SHA256SUMS").write_text("\n".join(sums)+"\n")


def restore(index,name,out):
    data=read(index)
    if data["schema"]!=1 or data["material"]!=MATERIAL:
        raise ValueError("unexpected FaultForge archive edition")
    entry=data["archives"][name]
    with restore_directory(out) as staged, TemporaryFile(dir=out.parent) as joined:
        digest=sha256()
        for i,part in enumerate(entry["parts"]):
            filename=f"{name}.tar.zst.part-{i:03d}"
            if part["file"]!=filename:
                raise ValueError(f"unexpected archive part {part['file']}")
            content=(index.parent/filename).read_bytes()
            if len(content)!=part["bytes"] or sha256(content).hexdigest()!=part["sha256"]:
                raise ValueError(f"part differs: {filename}")
            joined.write(content)
            digest.update(content)
        if joined.tell()!=entry["bytes"] or digest.hexdigest()!=entry["sha256"]:
            raise ValueError(f"joined archive differs: {name}")
        joined.seek(0)
        with zstandard.ZstdDecompressor(max_window_size=2**27).stream_reader(joined,closefd=False) as decoded:
            with tarfile.open(fileobj=decoded,mode="r|") as archive:
                seen=set()
                for member in archive:
                    path=member_path(member.name)
                    if not member.isfile() or path in seen:
                        raise ValueError(f"invalid archive member: {member.name}")
                    archive.extract(member,staged,filter="data")
                    seen.add(path)
        validate_visible(staged)
        if name=="case-1.4":
            verify_case(staged)
        else:
            checked_seals(staged/"ledger")
            trace=read(staged/"trajectory.json")
            for event in trace["rounds"]:
                if hash_file(staged/"participant-events"/member_path(event["file"]))!=event["sha256"]:
                    raise ValueError("restored native transcript differs")
            if hash_file(staged/"ledger/tool-events.jsonl")!=trace["workstation_events"]["sha256"]:
                raise ValueError("restored workstation transcript differs")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cmds=cli.add_subparsers(dest="action",required=True)
    author=cmds.add_parser("export")
    for field in ("bank","initial","codex","claude","audit","out"):
        author.add_argument("--"+field,type=Path,required=True)
    unpack=cmds.add_parser("restore")
    unpack.add_argument("--index",type=Path,required=True)
    unpack.add_argument("--name",required=True)
    unpack.add_argument("--out",type=Path,required=True)
    args=vars(cli.parse_args())
    action=args.pop("action")
    (export if action=="export" else restore)(**args)


if __name__=="__main__":
    main()
