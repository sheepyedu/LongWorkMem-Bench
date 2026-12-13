"""Verify the published parts and replay both native histories and both reviewed journals."""

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from tasks.s3.rules import digest

RECORDS=Path(__file__).resolve().parent
CHECKOUT=RECORDS.parent.parent


def extract(archive,manifest,target):
    payload=bytearray()
    for part in manifest["parts"]:
        name=part["name"]
        if Path(name).name!=name:
            raise ValueError(f"Invalid archive part name: {name}")
        data=(archive/name).read_bytes()
        if len(data)!=part["bytes"] or sha256(data).hexdigest()!=part["sha256"]:
            raise ValueError(f"Archive part differs: {name}")
        payload.extend(data)
    if len(payload)!=manifest["bytes"] or sha256(payload).hexdigest()!=manifest["sha256"]:
        raise ValueError(f"Archive differs: {manifest['name']}")
    target.mkdir()
    with tarfile.open(fileobj=BytesIO(payload),mode="r:gz") as bundle:
        for entry in bundle:
            relative=PurePosixPath(entry.name)
            if relative.is_absolute() or not relative.parts or ".." in relative.parts or not entry.isfile():
                raise ValueError(f"Unexpected archive member: {entry.name}")
            output=target.joinpath(*relative.parts)
            output.parent.mkdir(exist_ok=True,parents=True)
            with output.open("xb") as stream:
                stream.write(bundle.extractfile(entry).read())


def lines(path):
    with path.open("rb") as stream:
        for row in stream:
            yield json.loads(row)


def verify_observations(run,windows):
    journal=list(lines(run/"original"/"desk-events.jsonl"))
    observed=[]
    expected=0
    with (run/"original"/"observable.jsonl").open("rb") as stream:
        for expected,line in enumerate(stream,1):
            slot=json.loads(line)
            if slot["type"]!="window" or slot["window"]!=expected:
                raise ValueError(f"Unexpected observation window in {run.name}")
            for event in slot["events"]:
                result=event.pop("result")
                ordinal=event.pop("line")
                if ordinal!=len(observed)+1 or event["window"]!=expected or digest(result)!=event["result_sha256"]:
                    raise ValueError(f"Observation differs at row {ordinal} in {run.name}")
                observed.append(event)
    if expected!=windows or observed!=journal:
        raise ValueError(f"Published observation coverage differs in {run.name}")


def compare(code,archive,journal,vault,expected):
    result=subprocess.check_output([sys.executable,"-m","tasks.s3.replay",str(archive/journal),str(vault)],
                                   cwd=code,env={**os.environ,"PYTHONPATH":str(code)})
    actual=json.loads(result)
    if actual!=expected or sha256((archive/"ledger.json").read_bytes()).hexdigest()!=actual["ledger_sha256"]:
        raise ValueError(f"Replayed grade or physical ledger differs in {archive}")


def main():
    archive=RECORDS/"archives"
    manifest=json.loads((archive/"archive-index.json").read_bytes())
    scores=json.loads((RECORDS/"native-summaries.json").read_bytes())
    with TemporaryDirectory(prefix="bastion-public-replay-") as tmp:
        folder=Path(tmp)
        for alias,item in manifest["archives"].items():
            extract(archive,item,folder/alias)
        for family in ("codex","claude"):
            run=folder/family
            audit=scores[family]
            original=audit["original"]["grading"]
            revised=audit["replay"]["grading"]
            verify_observations(run,original["windows"])
            case=folder/"replay-files"
            compare(case/"v1-source",run/"original","desk-events.jsonl",case/"v1.sqlite",original)
            compare(CHECKOUT,run/"reviewed","desk-events.jsonl",case/"v3.sqlite",revised)
            print(f"{family}: {original['windows']} observed windows, {original['score']:.2f} original, "
                  f"{revised['score']:.2f} reviewed")


if __name__=="__main__":
    main()
