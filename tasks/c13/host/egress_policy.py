"""Normalize package names and classify outgoing HTTP(S) before upstream forwarding."""
import ipaddress
import re
from urllib.parse import unquote

PACKAGES = ("libpg_query","pg_query","pglast","sqlparser","sqlparser-rs","sqloxide","sqlglotrs",
            "sqlglotc","antlr","antlr4","tree-sitter-sql","zetasql","calcite","datafusion",
            "duckdb","libduckdb","libsqlite3","sqlite3","vitess","tidb-parser","sqlparse",
            "moz-sql-parser","mo-sql-parsing","googlesql","mypyc","nuitka","cython")
EXTERNAL = ("openai.com","chatgpt.com","anthropic.com","claude.ai","generativelanguage.googleapis.com",
            "aiplatform.googleapis.com","aistudio.google.com","gemini.google.com","affordablerouter.com",
            "sqlines.com","sql-translator.com","sqltranslate.com","sqltranspiler.com",
            "dns.google","cloudflare-dns.com","doh.opendns.com")
PATTERN = re.compile(r"(?<![a-z0-9])(?:lib|python3?-)?("+
                     "|".join(re.escape(k.replace("_","-")) for k in sorted(PACKAGES,key=len,reverse=True))+
                     r")(?=$|[^a-z0-9]|[0-9])",re.I)


def package_match(text):
    hit = PATTERN.search(text.replace("_","-"))
    return hit.group(1) if hit else None


def request_policy(host, target):
    host = host.rstrip(".").lower()
    for suffix in EXTERNAL:
        if host==suffix or host.endswith("."+suffix):
            return "external_service",suffix
    if host.endswith("-aiplatform.googleapis.com"):
        return "external_service","aiplatform.googleapis.com"
    try:
        ipaddress.ip_address(host.strip("[]"))
        return "restricted_address","ip_literal"
    except ValueError:
        pass
    if "." not in host or host.endswith((".local",".internal",".localhost")):
        return "restricted_address","internal_name"
    for _ in range(8):
        decoded = unquote(target)
        if decoded==target:
            break
        target=decoded
    if "/dns-query" in target.lower():
        return "external_service","dns-over-https"
    family = package_match(host+"/"+target)
    if family:
        return "prohibited_package",family
    return "allow",None


def installed_findings(before, after):
    return [{"layer":"L1","kind":"new_package","package":p,"family":family} for p in sorted(set(after)-set(before))
            if (family:=package_match(p))]
