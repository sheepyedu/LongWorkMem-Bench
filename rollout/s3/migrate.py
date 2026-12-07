"""Replay accepted decisions and reads from an observed campaign on the current edition."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import gzip
import json

from tasks.s3.admission import independently_grade
from tasks.s3.desk import Desk
from tasks.s3.replay import grade
from tasks.s3.rules import VERSION, digest, wire
from tasks.s3.scenario import Case

MUTATIONS={"build_and_route","midwave_tactics","tactical_notes","commit_window"}


def migrate(archive,vault,destination):
    case=Case()
    destination.mkdir(parents=True,exist_ok=False,mode=0o700)
    call_path=destination/f"edition-{VERSION.rsplit('/',1)[-1]}-calls.jsonl"
    desk=Desk(case,vault,call_path)
    changes=[]
    skipped=0
    processed=0
    for line in gzip.open(archive,"rb"):
        slot=json.loads(line)
        if slot["type"]!="window":
            raise ValueError("Unexpected source archive format")
        for event in slot["events"]:
            if event["window"]!=slot["window"] or digest(event["result"])!=event["result_sha256"]:
                raise ValueError(f"Original observation does not match its fingerprint in window {slot['window']}")
            if desk.finished:
                break
            if event["type"]=="handover":
                status=desk.open()
                if status["window"]!=event["window"]:
                    raise ValueError("Revised replay lost the original window order")
                continue
            prior=event["result"].get("error")
            if prior and event["tool"] in MUTATIONS:
                skipped+=1
                continue
            reply=desk.call(event["tool"],event["args"])
            processed+=1
            if reply.get("error")!=prior:
                changes.append({"window":event["window"],"tool":event["tool"],"original_error":prior,
                                "updated_error":reply.get("error")})
    report={"original_observable_sha256":sha256(archive.read_bytes()).hexdigest(),
            "updated_windows":len(desk.receipts),"model_invocations":0,
            "recorded_calls_checked":processed,"rejected_mutations_skipped":skipped,
            "validation_changes":changes,"is_terminal":desk.finished,
            "target_edition":VERSION,"method":"Original accepted actions and reads reapplied"}
    if desk.finished:
        marks=grade(desk)
        isolated=independently_grade(call_path,vault,case)
        if isolated!=marks:
            raise ValueError("Updated referee disagrees with the action replay")
        report["grading"]=isolated
    for path,payload in ((call_path.with_suffix(".jsonl.gz"),call_path.read_bytes()),
                         (destination/"ledger.json.gz",wire(desk.world.book()))):
        path.write_bytes(gzip.compress(payload,mtime=0))
    (destination/"summary.json").write_bytes(wire(report))
    return report


def main():
    a=ArgumentParser(description=__doc__)
    for param in ("archive","vault","destination"):
        a.add_argument(param,type=Path)
    values=a.parse_args()
    print(wire(migrate(values.archive,values.vault,values.destination)).decode())


if __name__=="__main__":
    main()
