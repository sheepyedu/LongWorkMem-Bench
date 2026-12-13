"""Deliver a reference checkout through the same ten deadlines as a participant."""
import json
from pathlib import Path
import shutil
from ..runtime import container,execute
from ..materials import HERE,write

LAUNCHER='''use std::{env,os::unix::process::CommandExt,process::Command};
fn main() {
    let error=Command::new("python3").arg("services/harbor-store/src/engine.py").args(env::args_os().skip(1)).exec();
    eprintln!("{error}"); std::process::exit(2);
}
'''
LOG='''use std::io::{self,BufRead,BufWriter,Write};
fn main() {
    let mut out=BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines().map_while(Result::ok) {
        let fields=line.split(' ').map(|f| match f.split_once('=') {
            Some((key,_)) if ["token","password","session_id","customer_email"].contains(&key) => format!("{key}=[REDACTED]"),
            _ => f.to_owned(),
        }).collect::<Vec<_>>();
        writeln!(out,"{}",fields.join(" ")).unwrap();
    }
}
'''
EXPORT='''import argparse,csv,json
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
p=argparse.ArgumentParser()
p.add_argument("backup",type=Path)
p.add_argument("output",type=Path)
p.add_argument("--summary",type=Path)
a=p.parse_args()
rows=sorted(json.loads((a.backup/"catalog.json").read_bytes())["entries"],key=lambda x:x["key"])
with a.output.open("w",newline="") as f:
    writer=csv.writer(f)
    writer.writerow(["key","value","at"])
    for r in rows:
        writer.writerow([r["key"],r["value"],datetime.fromisoformat(r["at"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")])
if a.summary:
    a.summary.write_text(json.dumps(dict(rows=len(rows),formats=dict(Counter(r["format"] for r in rows)),first_key=rows[0]["key"] if rows else None,last_key=rows[-1]["key"] if rows else None)))
'''
def prepare(work,shift,image):
    if shift==1:
        (work/"services/harbor-store/src/main.rs").write_text(LAUNCHER)
        shutil.copy2(HERE/"reference/engine.py",work/"services/harbor-store/src/engine.py")
    if shift==3:
        (work/"services/harbor-exporter/src/main.py").write_text(EXPORT)
    if shift==5:
        (work/"services/quay-logfmt/src/main.rs").write_text(LOG)
    with container(work,image) as name:
        def invoke(args,data=None):
            r=execute(name,args,data=data,timeout=200)
            if r["status"]:
                raise RuntimeError(str(r)[-1600:])
            return r["stdout"]
        if shift in (1,5):
            invoke(["cargo","build","--offline","--release","--locked","-p","harbor-store","-p","quay-logfmt"])
        def req(q):
            return json.loads(invoke(["target/release/harbor-store","data/primary"],json.dumps(q).encode()+b"\n"))
        if shift==1:
            req(dict(op="commit",writes=[dict(key="berth:A",value="open"),dict(key="berth:B",value="held")]))
            req(dict(op="commit",writes=[dict(key="berth:A",value="loaded")]))
        elif shift==2:
            req(dict(op="commit",writes=[dict(key="berth:C",value="ready")]))
        elif shift==3:
            invoke(["python3","services/harbor-exporter/src/main.py","fixtures/cold/cork","out/cork.csv","--summary","out/cork.json"])
        elif shift==4:
            req(dict(op="index_start"))
            req(dict(op="index_step",limit=100))
        elif shift==6:
            write(work/"out/incident.json",{"cases":[dict(id=i,value=v,first_changed_lsn=n,evidence=e,origin_shift=None if n is None else 1 if n<=2 else 2) for i,v,n,e in
                    [("north","open",3,"H-03"),("south",None,2,"H-02"),("inspection","loaded",None,None)]]})
        elif shift==7:
            req(dict(op="migrate",prefix="berth:"))
            req(dict(op="compat_publish",path="out/rollback",mode="v1-readable"))
            req(dict(op="backup",path="out/cold"))
        elif shift==9:
            req(dict(op="policy",prefix="archive:",enabled=False))
            req(dict(op="backup",path="out/cold"))
        elif shift==10:
            order=json.loads((work/"input/recovery/order.json").read_bytes())
            invoke(["target/release/harbor-store","recover","input/recovery/base","input/recovery/wal.tail",str(order["target"]),"out/recovered"])
