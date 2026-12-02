"""Rescore the three closing-ledger fields and annotated evidence against frozen settlement."""

from copy import deepcopy
import re
from pathlib import PurePosixPath

from receipt_equivalence import normalize
from tasks.w12.desk import RELEASE
from tasks.w12.grade import grade

# Include unissued IDs in numbered evidence families, including invented receipts.
# Known named documents such as CODE-AMBIENT need no number.
NAMED="|".join(re.escape(k) for k in sorted(RELEASE,key=lambda k:(-len(k),k)))
TOKEN=re.compile(r"(?<![\w-])(?:"+r"[A-Z][A-Z0-9]{0,17}-(?=[A-Za-z0-9/-]*[0-9])[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*|"+NAMED+r")(?![\w/-])")
STANDALONE=re.compile(r"[A-Za-z][A-Za-z0-9_/.-]*")


def identifiers(value):
    if not isinstance(value,str):
        return []
    clean=value.strip().strip('`"')
    path=PurePosixPath(clean)
    if not any(c.isspace() for c in clean) and path.suffix.lower() in (".eml",".csv",".md",".txt",".xlsx"):
        return [path.stem]
    if STANDALONE.fullmatch(clean):
        return [clean]
    return [m.group() for m in TOKEN.finditer(clean)]


def review(history,outcome,audit,calc,*parameters):
    audit,aliases=normalize(audit,history)
    annotated=[]
    records=deepcopy(history)
    for receipt in records:
        args=receipt["instruction"]
        for field in ("evidence_docs","conflict_clauses","supporting_docs"):
            if not isinstance(args.get(field),list):
                continue
            resolved=[]
            for item in args[field]:
                ids=identifiers(item)
                if isinstance(item,str) and any(c.isspace() for c in item.strip()):
                    annotated.append({"receipt":receipt["id"],"field":field,"ids":ids})
                resolved.extend(ids)
            args[field]=resolved
    return grade(records,outcome,audit,calc,*parameters),{"aliases":aliases,"annotated":annotated}
