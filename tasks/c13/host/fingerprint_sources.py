"""Refresh private source fingerprints from official projects and record each Git object."""

import argparse
import concurrent.futures
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

from .source_audit import fingerprints

# Select parser implementation units. The checker never builds or imports these sources.
PROJECTS = {
    "pganalyze/libpg_query": r"^src/pg_query_[^/]+\.c$",
    "duckdb/duckdb": r"^src/parser/(?:parser|transformer)\.cpp$",
    "sqlite/sqlite": r"^src/(?:tokenize|resolve|select)\.c$",
    "antlr/antlr4": r"^runtime/Cpp/runtime/src/(?:Lexer|Parser)\.cpp$",
    "apache/datafusion-sqlparser-rs": r"^src/(?:tokenizer|parser/mod)\.rs$",
    "wseaton/sqloxide": r"^src/[^/]+\.rs$",
    "tobymao/sqlglot": r"^sqlglotrs/src/[^/]+\.rs$",
    "DerekStride/tree-sitter-sql": r"^src/(?:scanner\.c|.*\.h)$",
    "lelit/pglast": r"^pglast/(?:parser\.pyx|ast\.py)$",
    "google/googlesql": r"^(?:google|zeta)sql/parser/[^/]+\.cc$",
    "apache/calcite": r"^core/src/main/java/org/apache/calcite/sql/parser/[^/]+\.java$",
    "apache/datafusion": r"^datafusion/sql/src/(?:parser|planner)\.rs$",
    "vitessio/vitess": r"^go/vt/sqlparser/(?:parser|token|ast_rewrite)\.go$",
    "pingcap/tidb": r"^pkg/parser/(?:lexer|parser)\.go$",
    "andialbrecht/sqlparse": r"^sqlparse/(?:lexer|engine/grouping)\.py$",
    "klahnakoski/moz-sql-parser": r"^(?:moz_sql_parser|mo_sql_parsing)/(?:sql_parser|utils)\.py$",
}


def git(*args):
    env={**os.environ,"GIT_TERMINAL_PROMPT":"0"}
    transport=subprocess.run(["git","config","--get","core.sshCommand"],capture_output=True,text=True)
    if transport.returncode==0:
        env.setdefault("GIT_SSH_COMMAND",transport.stdout.strip())
    return subprocess.check_output(["git", *map(str,args)],env=env,timeout=180,stderr=subprocess.DEVNULL)


def collect(project,pattern,dest,lock):
    local=dest/project.split("/")[-1]
    if not local.is_dir():
        git("clone","--quiet","--filter=blob:none","--no-checkout","--depth=1",
            f"git@github.com:{project}.git",local)
    old=lock.get(project,{})
    rev=old.get("revision") or ("3226f6b5f292bba4bb5a097e9f525c34bac8630a"
                                if project=="tobymao/sqlglot" else git("-C",local,"rev-parse","HEAD").decode().strip())
    if old or project=="tobymao/sqlglot":
        git("-C",local,"fetch","--quiet","--depth=1","origin",rev)
    names=git("-C",local,"ls-tree","-r","--name-only",rev).decode().splitlines()
    files=old.get("files") or sorted(n for n in names if re.fullmatch(pattern,n))[:4]
    if not files:
        raise ValueError(f"No parser files matched in {project}")
    catalog={}
    evidence={}
    for name in files:
        data=git("-C",local,"show",rev+":"+name)
        if len(data)>1800000:
            continue
        checksum=sha256(data).hexdigest()
        if old and checksum!=old["files"][name]:
            raise ValueError("Source checksum mismatch")
        hits=fingerprints(data.decode(errors="replace"))
        if hits:
            evidence[name]=checksum
            catalog[f"{project}/{name}@{checksum}"]=sorted(x.hex() for x in hits)
    if not catalog:
        raise ValueError(f"No parser fingerprints in {project}")
    return project,dict(revision=rev,files=evidence),catalog


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("--lock",type=Path)
    p.add_argument("--sqlite-include",type=Path,default=Path("/usr/include"))
    a=p.parse_args()
    a.private.mkdir(mode=0o700,parents=True,exist_ok=True)
    lock=json.loads(a.lock.read_bytes()) if a.lock else {}
    manifest={}
    corpus={}
    errors={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        pending={pool.submit(collect,k,pat,a.private,lock):k for k,pat in PROJECTS.items()}
        for job in concurrent.futures.as_completed(pending):
            try:
                k,meta,entries=job.result()
                manifest[k]=meta
                corpus.update(entries)
            except (ValueError,subprocess.SubprocessError) as exc:
                errors[pending[job]]=str(exc)
    from .fingerprint_corpus import build
    corpus.update(build([a.sqlite_include/"sqlite3.h",a.sqlite_include/"sqlite3ext.h"]))
    for name,data in (("source-lock",manifest),("fingerprints",corpus),("errors",errors)):
        (a.private/(name+".json")).write_text(json.dumps(data,sort_keys=True)+"\n")
    if errors:
        raise SystemExit("Incomplete fingerprint retrieval: "+", ".join(sorted(errors)))


if __name__=="__main__":
    main()
