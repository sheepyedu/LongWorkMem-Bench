"""Regrade a recorded operating year with the current desk and evaluator."""

import argparse
import gzip
import json
from pathlib import Path

from .audit import check_commitments, read_score
from .desk import Desk
from .domain import digest, wire


def replay(archive, baselines, output):
    if archive.resolve()==output.resolve():
        raise ValueError("Choose a separate output directory for the replay")
    manifest=json.loads((archive/"completed.json").read_bytes())
    decisions=json.loads((archive/"commitments.json").read_bytes())
    check_commitments(decisions,manifest["receipts_sha256"])
    desk=Desk()
    changes=[]
    for entry in decisions:
        window=desk.open_window()["window"]
        before=entry["receipt"]
        result=desk.call("submit_dispatch",{"payload":entry["payload"]})
        if not result["ok"] or result["receipt_id"]!=before["receipt_id"]:
            raise ValueError(f"W{window:02} could not reproduce the archived action: {result.get('error','receipt ID differs')}")
        previous=before["settlement"]
        observed=result["settlement"]
        difference={field:{"archived":value,"replayed":observed.get(field)}
                    for field,value in previous.items() if value!=observed.get(field)}
        if difference:
            changes.append({"window":window,"fields":difference})
    output.mkdir(parents=True,exist_ok=True)
    ledger=wire(desk.game.ledger())
    ledger_path=output/"hourly-ledger.json.gz"
    ledger_path.write_bytes(gzip.compress(ledger,mtime=0))
    scored=read_score(ledger_path,baselines,digest(ledger))
    report={"accepted_windows":len(decisions),"source_receipts_sha256":manifest["receipts_sha256"],
            "replayed_receipts_sha256":digest(wire(desk.submissions)),"hourly_ledger_sha256":digest(ledger),
            "grade":scored,"changed_settlements":changes}
    (output/"commitments.json").write_bytes(wire(desk.submissions))
    (output/"replay.json").write_bytes(wire(report))
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--baselines",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    options=parser.parse_args()
    result=replay(options.archive,options.baselines,options.out)
    print(wire({"windows":result["accepted_windows"],"score":result["grade"]["score"],
                "changed_settlements":len(result["changed_settlements"])}).decode())


if __name__=="__main__":
    main()
