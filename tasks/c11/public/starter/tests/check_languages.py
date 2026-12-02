"""Both language entries must preserve commitments and read identical opportunity IDs."""
import csv
import io
import json
import tempfile
from pathlib import Path
import subprocess
import sys
cpp,rust,inspect=map(Path,sys.argv[1:])
files=sorted(Path("instances/dev").glob("*.mission"))+sorted(Path("tests/contracts").glob("*.mission"))
for case in files:
    data=case.read_bytes()
    a,b=(subprocess.check_output([p.resolve()],input=data).split() for p in (cpp,rust))
    fields=data.split()
    ns,nj,nw=map(int,fields[3:6])
    start=8+11*ns+4*nj
    for language,plan in (("C++",a),("Rust",b)):
        if len(plan)<2 or plan[0]!=b"PLAN1" or int(plan[1])!=len(plan)-2:
            raise ValueError(f"{language}: malformed plan on {case}")
        ids=list(map(int,plan[2:]));nl=int(fields[6])
        locked=set(map(int,fields[start+nw*9:start+nw*9+nl]))
        forbidden=set(map(int,fields[start+nw*9+nl:]))
        if len(ids)!=len(set(ids)) or any(i<0 or i>=nw for i in ids) or not locked.issubset(ids) or forbidden.intersection(ids):
            raise ValueError(f"{language}: invalid opportunity or missing commitment on {case}")
        if case.parent.name=="dev":
            with tempfile.NamedTemporaryFile() as result:
                result.write(b" ".join(plan));result.flush()
                verdict=json.loads(subprocess.check_output(["orbit-verify",case,result.name]))
            if not verdict["valid"]:raise ValueError(f"{language}: {case}: {verdict['reason']}")
    contacts=fields[start:start+nw*9]
    cancelled=set(map(int,fields[start+nw*9+int(fields[6]):]))
    expected=[dict(images=0,relay_contacts=0,ground_contacts=0,offered_units=0) for _ in range(ns)]
    for idx in range(nw):
        if idx in cancelled:continue
        kind,bus,target,*rest=contacts[9*idx:9*idx+9]
        for endpoint in ([bus,target] if kind==b"X" else [bus]):
            row=expected[int(endpoint)];row[{b"I":"images",b"X":"relay_contacts",b"G":"ground_contacts"}[kind]]+=1
            row["offered_units"]+=int(rest[-1])
    out=subprocess.check_output([inspect.resolve()],input=data).decode()
    observed=[]
    for idx,row in enumerate(csv.DictReader(io.StringIO(out))):
        if int(row.pop("bus"))!=idx:raise ValueError("incorrect contact owner")
        observed.append({k:int(v) for k,v in row.items()})
    if observed!=expected:raise ValueError("contact incidence mismatch on "+str(case))
print(f"Both native entry protocols and the contact index passed on {len(files)} public missions.")
