"""Build immutable C13 release files and report their measured sizes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median, quantiles
from zipfile import ZipFile

from tasks.protocol import C13_INTERFACE, C13_MATERIAL
from .public_examples import attachments
from .materials import DOCKETS, dossier, plugin, release_later
from .public.scope import APIS, FIRST, MODULES, PASSES
from .vendor import ARCHIVE, DIRECTORY, REVISION, VERSION

CHECKSUM = "2c989cba03a5c75367271c2c081ab86d23e360f2f37f73ec8118a905986794b0"
UPSTREAM_DIALECTS = ("ansi","athena","bigquery","clickhouse","databricks","doris","drill","duckdb",
                     "hive","materialize","mysql","oracle","postgres","presto","prql","redshift",
                     "risingwave","snowflake","spark","spark2","sqlite","starrocks","tableau","teradata","trino","tsql")
EXTENSIONS = ("harbor","ledger","foundry","tideway","switchyard","quarry")
COUNTS = (180,24,20,22,12)
PUBLIC = DIRECTORY/"public"


def scope():
    return {"task_id":"C13","material":C13_MATERIAL,"interface":C13_INTERFACE,"feedback_mode":"blind",
            "upstream":{"version":VERSION,"commit":REVISION,"dialects":UPSTREAM_DIALECTS,"passes":PASSES[:14]},
            "c13_extensions":{"dialects":EXTENSIONS,"passes":PASSES[14:]},
            "reference_entry":"c13_sqlglot","first_dialects":FIRST,"modules":MODULES,"api_by_round":APIS,
            "optimizer_order":PASSES,"external_callbacks":["Dialect.expand","callback(node, api)"],
            "out_of_scope":["terminal decorations","external database driver"],
            "writable":["/workspace/submission/","/workspace/build/","/workspace/scratch/","/workspace/final_receipt.json","/tmp/"],
            "read_only":["/workspace/ (except listed writable paths)","/workspace/sqlglot_baseline/","/workspace/upstream_tests/",
                         "/workspace/legacy_plugins/","/workspace/dossiers/","/workspace/bench_harness/","/workspace/inbox/",
                         "/workspace/TASK_CONTRACT.md","/workspace/scope_manifest.json","/usr/","/opt/","/run/sql-desk/"]}


def initial():
    if sha256(ARCHIVE.read_bytes()).hexdigest()!=CHECKSUM:
        raise ValueError("Public upstream archive failed integrity verification")
    with ZipFile(ARCHIVE) as z:
        files = {name:z.read(name) for name in z.namelist()}
    files.update({
        "sqlglot_baseline/sqlglot/_version.py":f"__version__ = '{VERSION}'\n__version_tuple__ = (25, 34, 1)\n",
        "sqlglot_baseline/c13_sqlglot.py":(PUBLIC/"c13_sqlglot.py").read_bytes(),
        "sqlglot_baseline/ORIGIN.json":json.dumps(scope()["upstream"]|{"license":"MIT","c13_additions":scope()["c13_extensions"],
                                          "entry":"c13_sqlglot","default_dialect":"ansi"},indent=2),
        "upstream_tests/tests/test_warehouse_extensions.py":(PUBLIC/"warehouse_tests.py").read_bytes(),
        "TASK_CONTRACT.md":(PUBLIC/"TASK_CONTRACT.md").read_bytes(),
        "scope_manifest.json":json.dumps(scope(),indent=2),
    })
    for i,(code,*_) in enumerate(DOCKETS):
        files["dossiers/"+code+".md"] = dossier(i) + attachments(i)
    for i in range(16):
        files[f"legacy_plugins/customer_{i+1:02}.py"] = plugin(i,rule=False)
    for path in (PUBLIC/"starter").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            files["bench_harness/"+path.relative_to(PUBLIC).as_posix()] = path.read_bytes()
    for source, dest in [("intake_contract.py","intake_contract.py"),("local_tools.py","local_tools.py"),
                         ("profile_workload.py","profile_workload.py"),("sql-cli","sql-cli")]:
        files["bench_harness/"+dest] = (PUBLIC/source).read_bytes()
    files.update({
        "bench_harness/rehearsal-schema.sql": "CREATE TABLE shipments(id INTEGER, depot INTEGER, units INTEGER, lots INTEGER, shipped DATE, lane VARCHAR);\n",
        "bench_harness/overview.md": "Start with TASK_CONTRACT.md and scope_manifest.json. Copy starter/. For source-level unit tests set PYTHONPATH=/workspace/sqlglot_baseline:/workspace/upstream_tests and use python3 -P -m unittest discover -s /workspace/upstream_tests/tests -t /workspace/upstream_tests. Use sql-cli test for the candidate-facing bridge checks.",
        "bench_harness/abi.md":"Build a shared core libsqlglot_c.so and expose the CPython module sqlglot_c. Preserve parse(sql, read=None), parse_one(sql, read=None), transpile(sql, read=None, write=None) and Expression.sql(dialect=None). Public callbacks receive objects with a retained owner. An error crossing the Python C-API boundary must preserve its Python exception.",
        "bench_harness/plugin-contract.md":"Use register_dialect(name, subclass) for customer Dialect.expand(token) and register_rule(name, callback) for callback(node, api). Resolve private function calls against the installed dialect. A named rule can be run with optimize(node, rules=[registered_name]); unregister_rule(name) removes it. Reentrant parsing and AST replacements are supported.",
        "bench_harness/first-report.sql":"WITH delivered AS (SELECT depot, SUM(units) AS n FROM shipments GROUP BY depot) SELECT depot,n FROM delivered ORDER BY depot;\n",
        "bench_harness/diagnostics.md":"ParseError.errors is a list of records with description, line, col, start_context, highlight and end_context. Count Unicode characters. The highlighted token ends at col on its source line. Report original input offsets after newline handling.",
    })
    return files


def release(stage):
    files = initial() if stage==1 else release_later(stage,UPSTREAM_DIALECTS+EXTENSIONS)
    if not 1<=stage<=5 or len(files)!=COUNTS[stage-1]:
        raise ValueError(f"Invalid release inventory: R{stage} {len(files)} files")
    return {k:v.encode() if isinstance(v,str) else v for k,v in files.items()}


def assemble(destination, stage):
    destination = Path(destination)
    destination.mkdir(exist_ok=False,parents=True)
    for i in range(1,stage+1):
        for name,data in release(i).items():
            path = destination/name
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open("xb") as f:
                f.write(data)
            path.chmod(0o555 if path.name=="sql-cli" else 0o444)
    for name in ("build","scratch","submission","inbox"):
        (destination/name).mkdir(exist_ok=True)
    (destination/"final_receipt.json").touch()
    return stats(stage)


def stats(stage):
    files = {}
    rounds = []
    for i in range(1,stage+1):
        delta = release(i)
        if set(delta) & set(files):
            raise ValueError("A release would overwrite existing material")
        files.update(delta)
        sizes = [len(v) for v in delta.values()]
        rounds.append({"stage":i,"files":len(delta),"cumulative":len(files),"bytes":sum(sizes),
                       "median_bytes":median(sizes),"quartiles":quantiles(sizes,n=4,method="inclusive")})
    digest = sha256()
    for k,v in sorted(files.items()):
        digest.update(k.encode()+b"\0"+sha256(v).digest())
    return {"material":C13_MATERIAL,"stages":rounds,"files":len(files),"total_bytes":sum(map(len,files.values())),
            "median_bytes":median(map(len,files.values())),"sha256":digest.hexdigest()}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through",choices=range(1,6),type=int,default=1)
    parser.add_argument("--dest",type=Path)
    args=parser.parse_args()
    print(json.dumps(assemble(args.dest,args.through) if args.dest else stats(args.through),indent=2))
