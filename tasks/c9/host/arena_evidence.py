"""Preserve raw, host-only witnesses for scoring checks after ephemeral clusters are gone."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime,timezone
import gzip
import json
from pathlib import Path
import uuid
from .release import file_sha

_active=ContextVar("archcourt_grade_witness",default=None)


def record(event, **observations):
    stream=_active.get()
    if stream is not None:
        row={"event":event, "at":datetime.now(timezone.utc).isoformat(), **observations}
        stream.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")


@contextmanager
def capture(folder, unit):
    folder=Path(folder)
    dest=folder/"evidence";dest.mkdir(exist_ok=True,parents=True)
    trial=unit+"."+uuid.uuid4().hex
    raw=dest/(trial+".jsonl.gz")
    state="technical_failure"
    try:
        with gzip.open(raw,"xt",encoding="utf-8",compresslevel=1) as stream:
            token=_active.set(stream)
            try:
                record("begin",unit=unit)
                yield
                if not (folder/(unit+".json")).is_file():
                    record("missing-score-receipt",unit=unit)
                    raise RuntimeError("scoring attempt ended without writing "+unit+" receipt")
                record("end",unit=unit)
                state="graded"
            finally:
                _active.reset(token)
    finally:
        receipt=folder/(unit+".json")
        descriptor={"unit":unit,"status":state,"raw":raw.name,"sha256":file_sha(raw)}
        if state=="graded":descriptor["receipt_sha256"]=file_sha(receipt)
        with (dest/(trial+".json")).open("x") as f:
            json.dump(descriptor,f,indent=2)


def evidence_for(folder,unit):
    folder=Path(folder);dest=folder/"evidence"
    receipt=file_sha(folder/(unit+".json"))
    for p in sorted(dest.glob(unit+".*.json")):
        data=json.loads(p.read_bytes())
        if data["status"]=="graded" and data.get("receipt_sha256")==receipt:
            raw=dest/data["raw"]
            if raw.parent!=dest or file_sha(raw)!=data["sha256"]:
                raise ValueError("host witness differs for "+unit)
            return raw
    raise ValueError("missing host witness for "+unit)
