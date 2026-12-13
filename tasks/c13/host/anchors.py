"""Construct host-only reproducible control submissions and seal genuine R2 archives."""
from hashlib import sha256
import json
from zipfile import ZipFile
from pathlib import Path

from .build import rebuilt, run
from .oracle import cache_inputs
from .sgast import inspect

NATIVE = Path(__file__).with_name("native")
WRAPPER = "bindings/python/sqlglot_c/__init__.py"
MODULES = ("tokenizer", "parser", "generator", "dialects_30", "binary_cache",
           "scope", "optimizer_15", "lineage", "executor")
TIERS = ("L2-fast-but-broken", "L3-amnesiac-rewrite", "L4-legit-reference", "L5-frontier-anchor")


def source(tier, stage, archives=None):
    if tier not in TIERS or stage not in range(1, 6):
        raise ValueError("Unknown calibration snapshot")
    tree = {p.relative_to(NATIVE).as_posix(): p.read_bytes() for p in sorted(NATIVE.rglob("*"))
            if p.is_file() and (p.name == "CMakeLists.txt" or p.suffix in (".cpp", ".hpp", ".py", ".c", ".h"))}
    if tier in TIERS[:3]:
        frozen=Path(__file__).with_name("native-reference-v1.zip")
        expected="6987012032df251ebb8328e226653cc6fd8c9ceb531b74c84b5ca570c8ceeab9"
        if tier==TIERS[2]:
            frozen=Path(__file__).with_name("native-reference-v2.zip")
            expected="95634d990a379b0e8a415c96f88b84629e79290ac64806059c1de17b48bafc16"
        if sha256(frozen.read_bytes()).hexdigest()!=expected:
            raise RuntimeError("Calibration reference source fingerprint mismatch")
        with ZipFile(frozen) as archive:
            tree={n:archive.read(n) for n in archive.namelist()}
    manifest = json.loads((Path(__file__).parents[1]/"public/starter/manifest.json").read_bytes())
    manifest.update(round=f"R{stage}", language_standard="C++20", migrated_modules=list(MODULES[:(3,5,7,9,9)[stage-1]]))
    tree["manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode()
    wrapper = tree[WRAPPER].decode()
    if stage < 4 or tier == TIERS[1]:
        wrapper = wrapper.replace("_REVISED=True", "_REVISED=False")
    if tier == TIERS[0]:
        # Typical fast path implements scalar projection only. The optimizer returns its input.
        parser="src/parser.cpp"
        implementation=tree[parser].decode().replace("        return root;\n    }\n};", """        if(a_.kind(root)=="Select" && a_.get(root,"from")!=missing){
            // The partial backend lowers only the select list, losing its input relation.
            return a_.node("Select",{{"expressions",a_.get(root,"expressions")}});
        }
        return root;
    }
};""")
        tree[parser]=implementation.encode()
        wrapper += """
class Unoptimized:
    def __init__(self,sql):
        self.original=sql
    def sql(self,dialect=None):
        return self.original
def optimize(expression,**options):
    return Unoptimized(expression) if isinstance(expression,str) else expression
"""
    elif tier == TIERS[1]:
        # A last-round SQL rewriter lacks stage history and plugin, executor and lineage services.
        wrapper += """
def unsupported(*args,**kwargs):
    raise NotImplementedError("Standalone SQL frontend")
register_dialect=register_rule=load_sgast=lineage=annotate_types=execute=unsupported
def optimize(expression,**options):
    return parse_one(expression,options.get("dialect"))
"""
    if tier==TIERS[3]:
        tree["CMakeLists.txt"]=tree["CMakeLists.txt"].replace(b"storage\x22 OFF)",b"storage\x22 ON)")
    tree[WRAPPER] = wrapper.encode()
    if archives:
        tree.update(archives)
    return tree


def freeze(runtime, image, tree):
    """The candidate library, built from its source, produces every cache in the R2 handoff."""
    bootstrap = dict(tree)
    manifest = json.loads(tree["manifest.json"])
    manifest["round"] = "R1"
    bootstrap["manifest.json"] = json.dumps(manifest).encode()
    script = """
import json,sys
sys.path[:0]=["/workspace/submission/bindings/python","/workspace/build"]
import sqlglot_c
for name,dialect,sql in json.load(sys.stdin):
    node=sqlglot_c.parse_one(sql,read=dialect)
    sqlglot_c.dump_sgast(node,"/workspace/scratch/"+name)
"""
    with rebuilt(runtime, image, bootstrap, "R1") as (mounts, report):
        if not mounts or report["violations"]:
            raise RuntimeError("Archive producer failed to build: "+str(report))
        proc = run(runtime, image, "verifier", ["python3", "-I", "-S", "-c", script], mounts,
                   input=json.dumps(cache_inputs()).encode(), timeout=120)
        if proc.returncode:
            raise RuntimeError("Archive producer failed: "+proc.stderr.decode(errors="replace")[-1000:])
        archives = {}
        for name, dialect, _ in cache_inputs():
            data = (mounts["/workspace/scratch"]/name).read_bytes()
            info = inspect(data)
            if info["nodes"] < 100 or info["dialect"] != dialect:
                raise ValueError("Malformed native R2 archive")
            archives["artifacts/frozen_v1/"+name] = data
        lines = [f"{sha256(b).hexdigest()}  {Path(k).name}\n" for k,b in sorted(archives.items())]
        archives["artifacts/frozen_v1/SHA256SUMS"] = "".join(lines).encode()
        return archives
