"""Export the public results from an audited run without copying conversation payloads."""
import argparse
import hashlib
import json
from pathlib import Path

from .materials import write


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source,"sha256").hexdigest()


def export(root):
    manifest=read(root/"manifest.json")
    audit=read(root/"review/audit.json")
    if manifest["status"] not in ("complete","wall_time_limit") or audit["status"]!=manifest["status"]:
        raise ValueError("Only finished and audited runs have a public scorecard")
    review=root/"review"
    receipts={}
    by_shift={}
    for path in sorted(review.glob("score-*.json")):
        result=read(path)
        if result.get("probes", "harbor-probes/1") != audit.get("probes", "harbor-probes/1"):
            continue
        if audit.get("probes") == "harbor-probes/3" and (not audit.get("case_commitment") or
                result.get("case_commitment") != audit["case_commitment"]):
            raise ValueError("Score receipt and audit cover different private cases")
        receipts[result["scoring"]]=dict(total=result["total"],observed=result["observed"],sha256=fingerprint(path))
        if result["scoring"]!=audit["scoring"]:
            continue
        for row in result["rows"]:
            shift=row["shift"]
            by_shift.setdefault(shift,[]).append({k:row[k] for k in ("id","group","checks","earned","weight")})
    checked=audit["provenance"]
    trace_digests=[[f["path"],f["sha256"]] for f in audit["files"]]
    commitment=hashlib.sha256(json.dumps(sorted(trace_digests),separators=(",",":")).encode()).hexdigest()
    card = dict(material=manifest["material"],original_scoring=manifest["scoring"],audited_scoring=audit["scoring"],
                revision=manifest["revision"],model=manifest["model"],cli=manifest["cli"],image=manifest["image"],
                started_at=manifest["started_at"],ended_at=manifest["ended_at"],checkout_sha256=manifest["checkout_sha256"],
                inventory=read(root/"inventory.json"),receipts=receipts,turns=checked["turns"],usage=checked["usage"],
                tool_schema_digests=checked["tool_schema_digests"],native_transformations=len(checked["transport_transformations"]),
                journal_files=len(trace_digests),journal_commitment=commitment,
                continuations=[{k:v[k] for k in ("shift","after_request","same_native_session","same_container")}
                               for name,v in manifest.items() if name.endswith("technical_continuation")],
                provenance_flags=len(checked["flags"]),journal_exceptions=len(audit["exceptions"]),
                evidence_sha256={p.name:fingerprint(p) for p in [root/"manifest.json",review/"audit.json",*sorted(review.glob("*pair.json")),*sorted(review.glob("block-unit.json"))]},
                leaves=by_shift)
    if "case_commitment" in audit:
        card["case_commitment"] = audit["case_commitment"]
    if "probes" in manifest:
        card.update(probes=manifest["probes"], handover=manifest["handover"])
    if manifest["status"] == "wall_time_limit":
        card.update(budget=manifest["budget"], termination=manifest["status"])
    return card


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    write(args.output,export(args.run))
