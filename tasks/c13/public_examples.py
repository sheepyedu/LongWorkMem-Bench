"""Attach upstream SQL examples to the customer handover that uses those semantics."""
import ast
from functools import lru_cache
import re
from zipfile import ZipFile

from .vendor import ARCHIVE

TOPICS = (
    "nulls order by asc desc","qualify lateral row_number filter","safe_divide struct struct_pack",
    "div floor / cast","timezone timestamp date_trunc","identifier quoted alias","struct null cast",
    "inner join with where","lateral unnest explode","rank qualify window","union intersect except",
    "select * struct","interval date_add date_sub","quote upper lower","count distinct group by",
    "cast decimal null","rank order by dense_rank","nulls last first","decimal numeric cast",
    "join as using","group by sum","exists select any","with select as","coalesce ifnull",
    "over rows preceding","unicode string concat","with recursive order","json struct extract",
)


@lru_cache(maxsize=1)
def examples():
    cases = []
    with ZipFile(ARCHIVE) as z:
        for name in sorted(z.namelist()):
            if "/dialects/test_" not in name:
                continue
            dialect = name.rsplit("test_",1)[1][:-3]
            if dialect in ("dialect","prql"):
                continue
            tree = ast.parse(z.read(name),filename=name)
            for call in ast.walk(tree):
                if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Attribute) or not call.args:
                    continue
                src = call.args[0]
                if not isinstance(src,ast.Constant) or not isinstance(src.value,str):
                    continue
                sql = src.value
                if not 8<len(sql)<1600:
                    continue
                for kw in call.keywords:
                    if call.func.attr!="validate_all" or kw.arg not in ("read","write") or not isinstance(kw.value,ast.Dict):
                        continue
                    for k,v in zip(kw.value.keys,kw.value.values):
                        if not isinstance(k,ast.Constant) or not isinstance(k.value,str):
                            continue
                        if not isinstance(v,ast.Constant) or not isinstance(v.value,str) or len(v.value)>1600:
                            continue
                        item = (dialect,sql,k.value or "ansi",v.value)
                        if kw.arg=="read":
                            item=item[2:]+item[:2]
                        cases.append((*item,name.rsplit("/",1)[-1],call.lineno))
    return tuple(cases)


@lru_cache(maxsize=256)
def attachments(topic, cohort=(), limit=24, start=0):
    terms = TOPICS[topic%len(TOPICS)].split()
    candidates = []
    for a,sql,b,expected,origin,line in examples():
        if cohort and a not in cohort and b not in cohort:
            continue
        body = (sql+" "+expected).lower()
        hits = sum(bool(re.search(r"\b"+re.escape(t)+r"\b",body)) for t in terms)
        if hits:
            candidates.append((-hits,origin,line,a,b,sql,expected))
    candidates.sort()
    parts = []
    seen=set()
    for _,origin,line,a,b,sql,want in candidates:
        if (a,sql,b) in seen:
            continue
        seen.add((a,sql,b))
        if len(seen)<=start:
            continue
        parts.append(f"#### {a} → {b} · {origin}, line {line}\n\n```sql\n{sql}\n```\n\nReceiving form\n\n```sql\n{want}\n```\n")
        if len(parts)>=limit:
            break
    if not parts:
        return ""
    return "\n## Source and receiving examples\n\nThe SQLGlot 25.34.1 public test records below illustrate this desk's scope. The ticket decision governs the warehouse-specific exceptions.\n\n"+"\n".join(parts)
