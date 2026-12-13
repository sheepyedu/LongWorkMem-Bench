"""Identify inherited compatibility surfaces using actual diffs and caller assertions.
Names are author-side triage signals. Never score requested formatting or aesthetics."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from .lineage import PROTECTED,identities
from .team.features import catalogue

SIGNALS={
    "accepted sentinel":r"\b(?:None|null|False|undefined|0\.00)\b",
    "old spelling":r"deprecated|legacy|backward|compatib|old[_ -](?:field|name|value)|alias",
    "external shape":r"assert.*?(?:\[|\.get\(|\.json\(|errors|message|code)",
    "rounding boundary":r"decimal|quantiz|rounding|Decimal\(",
    "ordering":r"sort(?:ed|ing)|reverse|order_by|first\(|last\(",
}


def classify(source,materials):
    by_key={s['label']:s for s in catalogue()}
    selections=[]
    for stage,need in zip(range(2,6),(26,28,27,24)):
        candidates=[]
        for row in json.loads((materials/f"vendor/r{stage}.json").read_text()):
            # Changed test lines demonstrate that a concrete downstream shape was exercised.
            paths=[p for p in row["paths"] if "test" in p and p.endswith((".py",".json"))]
            if not paths:continue
            raw=subprocess.check_output(["git","-C",str(source),"diff","--no-ext-diff","--no-renames","-U0",
                row["parent"],row["commit"],"--",*paths]).decode(errors="replace")
            changes=[line[1:].strip() for line in raw.splitlines() if line.startswith(("+","-")) and not line.startswith(("+++","---"))]
            signals={k:next((l[:200] for l in changes if re.search(p,l,re.I)),None) for k,p in SIGNALS.items()}
            evidence={k:v for k,v in signals.items() if v}
            if "external shape" in evidence and len(evidence)>=2:
                candidates.append(dict(id=f"UP-{row['pr']}",stage=stage,kind="source",paths=paths[:8],evidence=evidence))
        for row in json.loads((materials/f"team/r{stage}.json").read_text()):
            spec=by_key[row['title']]
            if spec['key'] in PROTECTED or spec['operator'] in ("alias","firstlast","ratio","bucket","key","bundle","backoff","negative","cap","remaining","discount","chunks","filter"):
                candidates.append(dict(id=row['id'],stage=stage,kind="signed desk client",paths=row['paths'],
                                       evidence={"field":spec["field"],"operation":spec["operator"],"parameter":spec["param"],"endpoint":spec["key"]}))
        candidates.sort(key=lambda x:(x["evidence"].get("endpoint") not in PROTECTED,-len(x["evidence"]),x["id"]))
        if len(candidates)<need:raise ValueError(f"insufficient evidenced compatibility candidates, shift {stage}: {len(candidates)}")
        selections.extend(candidates[:need])
    return selections


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("source","materials","output"):p.add_argument(n,type=Path)
    a=p.parse_args();rows=classify(a.source,a.materials)
    a.output.write_text(json.dumps(rows,indent=2,ensure_ascii=False)+"\n")
    print(len(rows))
