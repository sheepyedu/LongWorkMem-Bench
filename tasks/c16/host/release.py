"""Package the public desk and restore one continuous native transcript."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory, TemporaryFile

import zstandard

from .native import prompt
from .plant import PUBLISHED
from .publication import MATERIAL, PUBLIC, verify_material
from .review import SECRET, redact, safe_json_lines, transcript_paths
from .runtime import PRIVATE_MARKERS, write_json
from .sources import hash_file
from .starter import populate

PART_BYTES = 1024 * 1024
NATIVE_TEXT = {"text","tool_result","tool_use"}
OPERATOR_PREFIX = re.compile(r"/root/orca/workspaces/LongWorkMem-Bench/[^/\s\"']+")


def read(path):
    return json.loads(path.read_bytes())


def scrub(event):
    if isinstance(event,str):
        return OPERATOR_PREFIX.sub("<operator>",redact(event))
    if isinstance(event,dict):
        return {key:scrub(value) for key,value in event.items()}
    if isinstance(event,list):
        return [scrub(value) for value in event]
    return event


def validate_visible(path):
    with path.open("rb") as reader:
        for raw in reader:
            if any(marker.encode() in raw for marker in PRIVATE_MARKERS):
                raise ValueError(f"private marker in a publication member: {path.name}")
            if b"/truth-grids/" in raw or b"/submission-private/" in raw:
                raise ValueError(f"private storage path in a publication member: {path.name}")
            if SECRET.search(raw.decode(errors="replace")):
                raise ValueError(f"credential-shaped text in a publication member: {path.name}")


def _archive(root,out,name):
    parts=[]
    total=0
    digest=sha256()
    with TemporaryFile(dir=out) as archive:
        settings=zstandard.ZstdCompressionParameters.from_level(12,window_log=26,threads=2)
        with zstandard.ZstdCompressor(compression_params=settings).stream_writer(archive,closefd=False) as compressed:
            with tarfile.open(fileobj=compressed,mode="w|") as tar:
                for path in sorted(root.rglob("*")):
                    if path.is_dir():
                        continue
                    if not path.is_file() or path.is_symlink():
                        raise ValueError(f"non-regular member {path.name}")
                    info=tar.gettarinfo(str(path),path.relative_to(root).as_posix())
                    info.uid=info.gid=info.mtime=0
                    info.uname=info.gname=""
                    with path.open("rb") as source:
                        tar.addfile(info,source)
        archive.seek(0)
        while block:=archive.read(PART_BYTES):
            filename=f"{name}.tar.zst.part-{len(parts):03d}"
            (out/filename).write_bytes(block)
            parts.append({"file":filename,"bytes":len(block),"sha256":sha256(block).hexdigest()})
            digest.update(block)
            total+=len(block)
    return {"parts":parts,"bytes":total,"sha256":digest.hexdigest()}


def export_public_bank(bank, out, keys):
    source_index=read(bank/"operator-index.json")
    rows={row["key"]:row for row in source_index["scenes"] if row["private"] is False}
    if rows.keys()!=keys:
        raise ValueError("unexpected set of public scenes")
    for key,row in rows.items():
        target=out/"scenes"/key
        target.mkdir(parents=True)
        for filename,digest in (("grid.aero","mesh_sha256"),("physics.json","config_sha256")):
            source=bank/"scenes"/key/filename
            if hash_file(source)!=row[digest]:
                raise ValueError(f"public input digest mismatch: {key}")
            shutil.copy2(source,target/filename)
        validate_visible(target/"physics.json")
    write_json(out/"public-index.json",{"schema":1,"scenes":list(rows.values())})


def export_case(bank, material, package):
    verify_material(material)
    shutil.copytree(material,package/"materials")
    populate(package/"starter")
    shutil.copy2(PUBLIC/"aero-cli",package/"aero-cli")
    export_public_bank(bank,package/"public-bank",{scene.key for scene in PUBLISHED})
    for path in (package/"materials").rglob("*"):
        if path.is_file():
            validate_visible(path)


def recorded_overlay(recorded, current, changed):
    changed.mkdir()
    rows=[]
    for source in sorted(recorded.rglob("*")):
        if not source.is_file():
            continue
        name=source.relative_to(recorded)
        checksum=hash_file(source)
        rows.append({"file":name.as_posix(),"sha256":checksum})
        latest=current/name
        if not latest.is_file() or hash_file(latest)!=checksum:
            target=changed/"overlay"/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,target)
            if target.suffix!=".aero":
                validate_visible(target)
    write_json(changed/"inventory.json",{"material":"aerocore-en/1.0","files":rows})


@contextmanager
def restore_directory(out):
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    with TemporaryDirectory(prefix=".aerocore-restore-",dir=out.parent) as temp:
        staged=Path(temp)/"contents"
        staged.mkdir()
        yield staged
        staged.rename(out)


def restore_recorded(current, changed, out):
    with restore_directory(out) as staged:
        for row in read(changed/"inventory.json")["files"]:
            name=Path(row["file"])
            if name.is_absolute() or not name.parts or ".." in name.parts:
                raise ValueError("invalid overlay member path")
            source=changed/"overlay"/name
            if not source.is_file():
                source=current/name
            if not source.is_file() or hash_file(source)!=row["sha256"]:
                raise ValueError(f"recorded member differs: {name}")
            target=staged/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,target)
        verify_material(staged/"materials")


def _prompt_witnesses(run):
    prefix="Complete AeroCore-3D release R"
    visible=set()
    for path in transcript_paths(run):
        for _,_,row in safe_json_lines(path):
            if not isinstance(row,dict):
                continue
            message=row.get("payload") or row.get("message") or {}
            if message.get("role")!="user":
                continue
            items=message.get("content",[])
            if isinstance(items,str):
                items=[{"text":items}]
            for block in items:
                text=block.get("text","") if isinstance(block,dict) else ""
                if isinstance(text,str) and text.startswith(prefix):
                    visible.add(text.strip())
    return visible


def export_trace(run,package,family):
    env=read(run/"environment.json")
    rounds=read(run/"native-runs.json")
    chain=[row["session"] for row in rounds]
    if (env.get("fixture") or env["family"]!=family or env["mode"] not in {"A","continuous"} or
            len(set(chain))!=1 or not chain[0] or {row["round"] for row in rounds}!=set(range(1,7)) or
            not all(row.get("previous")==chain[0] for row in rounds[1:])):
        raise ValueError(f"{family} has no complete continuous native trajectory")
    visible_prompts=_prompt_witnesses(run)
    if any(prompt(row["round"],row["attempt"]) not in visible_prompts for row in rounds):
        raise ValueError(f"{family} is missing an original release prompt")

    visible=package/"participant-events"
    visible.mkdir(parents=True)
    indexed=[]
    for row in rounds:
        release,attempt=row["round"],row["attempt"]
        raw=run/f"R{release}-{attempt}.jsonl"
        count=0
        out=visible/raw.name
        with out.open("w") as transcript:
            print(json.dumps({"type":"prompt","release":release,"content":prompt(release,attempt)}),
                  file=transcript)
            for line,original,event in safe_json_lines(raw):
                if not isinstance(event,dict):
                    continue
                kind=event["type"]
                entry=None
                if family=="codex":
                    if kind in {"item.started","item.updated","item.completed"}:
                        item=event["item"]
                        if item.get("type") in {"agent_message","command_execution","file_change"}:
                            entry={"type":kind,"item":item}
                    elif kind in {"thread.started","turn.started","turn.completed","turn.failed"}:
                        entry={"type":kind}
                elif kind in {"assistant","user"}:
                    message=event["message"]
                    blocks=[block for block in message.get("content",[])
                            if isinstance(block,dict) and block.get("type") in NATIVE_TEXT]
                    if blocks:
                        entry={"type":kind,"content":blocks}
                elif kind in {"system","tool_progress","result"}:
                    entry={k:event[k] for k in ("type","subtype","tool_name","elapsed_time_seconds","is_error")
                           if k in event}
                if entry is not None:
                    entry.update(source_line=line,source_sha256=sha256(original).hexdigest())
                    print(json.dumps(scrub(entry),ensure_ascii=False),file=transcript)
                    count+=1
        validate_visible(out)
        indexed.append({"release":release,"attempt":attempt,"file":raw.name,"visible_records":count,
                        "original_stream_sha256":hash_file(raw),"sha256":hash_file(out),
                        "sealed":row["sealed"],"exit":row["exit"],"elapsed_seconds":row["end"]-row["start"]})

    ledger=run/"ledger"
    destination=package/"ledger"
    for release in range(1,7):
        seal=ledger/f"R{release}/seal"
        receipt=read(seal/"receipt.json")
        if hash_file(seal/"state.afld")!=receipt["state_sha256"]:
            raise ValueError(f"invalid checkpoint: {family} R{release}")
        shutil.copytree(seal,destination/f"R{release}/seal")
        name=Path(f"R{release}/attempts")/receipt["source_sha256"]/"public-receipts.json"
        target=destination/name
        target.parent.mkdir(parents=True)
        shutil.copy2(ledger/name,target)
    shutil.copytree(ledger/"final",destination/"final")
    for path in destination.rglob("*"):
        if path.is_file() and path.suffix!=".afld":
            validate_visible(path)
    with (destination/"tool-events.jsonl").open("w") as output:
        for _,_,event in safe_json_lines(ledger/"tool-events.jsonl"):
            if isinstance(event,dict):
                print(json.dumps(scrub(event),ensure_ascii=False),file=output)
    validate_visible(destination/"tool-events.jsonl")
    audit=read(run/"audit/rollout-audit.json")
    if audit["private_marker_observed"]:
        raise ValueError(f"private score material in archived {family} interaction")
    write_json(package/"trajectory.json",{
        "client":family,"model":env["model"],"material":env["edition"],"session_count":1,
        "context_window":env["context_window"],"reasoning_effort":env["reasoning_effort"],
        "rounds":indexed,"provider_input_tokens":audit["total_events"]["input_tokens"],
        "provider_output_tokens":audit["total_events"]["output_tokens"],
        "provider_cached_input_tokens":audit["total_events"]["cached_tokens"],
        "raw_event_index_sha256":audit["event_review_sha256"],
    })


def export(bank,material,recorded,recorded_bank,codex,claude,out):
    out.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(dir=out) as temp:
        root=Path(temp)
        export_case(bank,material,root/"case")
        verify_material(recorded)
        old=root/"recorded"
        shutil.copytree(recorded,old/"materials")
        for name in ("starter","aero-cli"):
            src=root/"case"/name
            if src.is_dir():
                shutil.copytree(src,old/name)
            else:
                shutil.copy2(src,old/name)
        keys={scene.key for scene in PUBLISHED}-{"step_397"}|{"step_389"}
        export_public_bank(recorded_bank,old/"public-bank",keys)
        recorded_overlay(old,root/"case",root/"recorded-materials")
        export_trace(codex,root/"codex","codex")
        export_trace(claude,root/"claude","claude")
        archives={name:_archive(root/folder,out,name) for name,folder in
                  (("case-1.2","case"),("recorded-materials","recorded-materials"),
                   ("codex-continuous","codex"),("claude-continuous","claude"))}
    write_json(out/"archive-index.json",{"schema":1,"material":MATERIAL,"archives":archives})
    sums=[f'{part["sha256"]}  {part["file"]}' for archive in archives.values() for part in archive["parts"]]
    sums.append(f'{hash_file(out/"archive-index.json")}  archive-index.json')
    (out/"SHA256SUMS").write_text("\n".join(sums)+"\n")


def restore(index,name,out):
    index=Path(index)
    document=read(index)
    if document["schema"]!=1 or document["material"]!=MATERIAL:
        raise ValueError("unexpected AeroCore archive edition")
    entry=document["archives"][name]
    with restore_directory(out) as staged, TemporaryFile(dir=staged.parent) as joined:
        digest=sha256()
        length=0
        for i,part in enumerate(entry["parts"]):
            file=f"{name}.tar.zst.part-{i:03d}"
            if part["file"]!=file:
                raise ValueError(f"unexpected archive filename: {part['file']}")
            data=(index.parent/file).read_bytes()
            if len(data)!=part["bytes"] or sha256(data).hexdigest()!=part["sha256"]:
                raise ValueError(f"archive part differs: {file}")
            digest.update(data)
            length+=len(data)
            joined.write(data)
        if length!=entry["bytes"] or digest.hexdigest()!=entry["sha256"]:
            raise ValueError(f"joined archive differs: {name}")
        joined.seek(0)
        with zstandard.ZstdDecompressor(max_window_size=2**27).stream_reader(joined,closefd=False) as decoded:
            with tarfile.open(fileobj=decoded,mode="r|") as archive:
                for member in archive:
                    if not member.isfile():
                        raise ValueError(f"unexpected archive member: {member.name}")
                    archive.extract(member,staged,filter="data")
        if name=="case-1.2":
            verify_material(staged/"materials")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    pack=sub.add_parser("export")
    for name in ("bank","material","recorded","recorded-bank","codex","claude","out"):
        pack.add_argument("--"+name,type=Path,required=True)
    unpack=sub.add_parser("restore")
    unpack.add_argument("--index",type=Path,required=True)
    unpack.add_argument("--name",required=True)
    unpack.add_argument("--out",type=Path,required=True)
    recorded=sub.add_parser("restore-recorded")
    for name in ("current","overlay","out"):
        recorded.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    if args.action=="export":
        export(args.bank,args.material,args.recorded,args.recorded_bank,args.codex,args.claude,args.out)
    elif args.action=="restore":
        restore(args.index,args.name,args.out)
    else:
        restore_recorded(args.current,args.overlay,args.out)


if __name__=="__main__":
    main()
