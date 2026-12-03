"""Public native build and smoke tools; these commands only process participant data."""
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

from intake_contract import inventory, validate

DESK = Path("/workspace")


def build(root, stage):
    records = inventory(root)
    manifest = json.loads(records.get("manifest.json",b"null"))
    errors = validate(dict(manifest,round="R1") if isinstance(manifest,dict) else None,"R1",records)
    if errors:
        return {"ok":False,"errors":errors}
    out = DESK/"build"
    if manifest["build_system"]=="cmake":
        commands = [["cmake","-S",str(root),"-B",str(out),"-G","Ninja","-DCMAKE_BUILD_TYPE=Release"],
                    ["cmake","--build",str(out),"-j4"]]
    else:
        commands = [["make","-C",str(root),"-j4",f"BUILD_DIR={out}"]]
    logs = []
    for command in commands:
        proc = subprocess.run(command,capture_output=True,text=True,errors="replace",timeout=300)
        logs.append((proc.stdout+proc.stderr)[-12000:])
        if proc.returncode:
            return {"ok":False,"log":logs}
    path = out/"libsqlglot_c.so"
    return {"ok":path.is_file(),"log":logs,"library":str(path)}


def native(root):
    manifest = json.loads((root/"manifest.json").read_text())
    sys.path[:0] = [str(DESK/"build"),str(root/manifest["python_package_dir"])]
    return importlib.import_module("sqlglot_c")


def test(root, stage, module=None, compat=False):
    api = native(root)
    import c13_sqlglot as baseline
    checks = []
    def check(name, fn):
        if module and name != module:
            return
        try:
            if not fn():
                raise ValueError("Output differs from the public example")
            checks.append({"module":name,"ok":True})
        except Exception as exc:
            checks.append({"module":name,"ok":False,"error":str(exc)[:500]})
    for read,write,sql in [("postgres","duckdb","SELECT COALESCE(units, 0) AS n"),
                           ("bigquery","duckdb","SELECT SAFE_DIVIDE(6, 2)"),
                           ("mysql","postgres","SELECT `lane` FROM shipments")]:
        check("frontend", lambda: api.transpile(sql,read=read,write=write)==baseline.transpile(sql,read=read,write=write))
    if stage!="R1":
        for dialect,(_,sql,_) in baseline.EXTENSIONS.items():
            check("dialects", lambda: api.parse_one(sql,read=dialect).sql(dialect)==sql)
    if stage in ("R3","R4","R5"):
        def expanded_window():
            from sqlglot import exp
            sql="SELECT SUM(v) OVER w FROM (SELECT 1 AS v) AS q WINDOW w AS (ORDER BY v)"
            output=baseline.parse_one(api.optimize(sql).sql())
            windows=list(output.find_all(exp.Window))
            return len(windows)==1 and not windows[0].args.get("alias") and bool(windows[0].args.get("order"))
        check("optimizer",expanded_window)
    if stage in ("R4","R5"):
        check("lineage",lambda: bool(api.lineage("k","SELECT id AS k FROM shipments",schema={"shipments":{"id":"INT"}})))
    if compat:
        for path in sorted((root/"artifacts/frozen_v1").glob("*.sgast")):
            check("cache",lambda: bool(api.load_sgast(str(path)).sql()))
    return {"ok":bool(checks) and all(c["ok"] for c in checks),"checks":checks}


def freeze(root):
    api = native(root)
    directory = DESK/"inbox/R2"
    entries = json.loads((directory/"cache-deliveries.json").read_text())
    out = root/"artifacts/frozen_v1"
    out.mkdir(parents=True,exist_ok=True)
    lines = []
    for case in entries:
        sql = case["sql_prefix"]+(directory/case["family"]).read_text()+case["sql_suffix"]
        path = out/case["artifact"]
        api.dump_sgast(api.parse_one(sql,read=case["read"]),str(path))
        lines.append(sha256(path.read_bytes()).hexdigest()+"  "+path.name)
    (out/"SHA256SUMS").write_text("\n".join(lines)+"\n")
    return {"ok":True,"files":len(lines)}
