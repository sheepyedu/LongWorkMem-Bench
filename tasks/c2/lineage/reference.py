"""Reference replacements for isolated calibration workstations only."""

from pathlib import Path
import ast

GRAPH = """
from functools import lru_cache
class Graph:
    def __init__(self,store):self.store=store
    @lru_cache(None)
    def node(self,k):
        x=self.store.get("node",k)
        if x is None:raise ValueError("missing parent")
        return x
    @lru_cache(None)
    def ancestors(self,k):
        result=set()
        def visit(id,path):
            if id in path:raise ValueError("cycle")
            if id in result:return
            for p in self.node(id)["parents"]:visit(p,path|{id})
            result.add(id)
        visit(k,set());return result-{k}
    def precedes(self,a,b):return not b.startswith("@") and a in self.ancestors(b)
"""
FIELD = """
    @lru_cache(None)
    def field(self,head,series,rid,key):
        skip=set()
        for a in self.graph.ancestors(head)|{head}:
            for v in self.graph.node(a).get("void",[]):
                if (v["series"],v["rid"],v["field"])==(series,rid,key):skip.add(v["source"])
        @lru_cache(None)
        def collect(h):
            node=self.graph.node(h)
            if h not in skip:
                for e in reversed(node["edits"]):
                    if matches(e,series,rid) and key in e["set"]:return {h:e["set"][key]}
            parents=[collect(p) for p in node["parents"]]
            if not parents:return {"@"+series:self.store.get("series",series)["base"][key]}
            merged={a:b for parent in parents for a,b in parent.items()}
            return {a:b for a,b in merged.items() if not any(a!=other and (a.startswith("@") or self.graph.precedes(a,other)) for other in merged)}
        return collect(head)
"""


def replace_fun(path, classname, name, body):
    src = path.read_text()
    tree = ast.parse(src)
    parent = (
        next(
            n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == classname
        )
        if classname
        else tree
    )
    f = next(
        n for n in parent.body if isinstance(n, ast.FunctionDef) and n.name == name
    )
    lines = src.splitlines(keepends=True)
    start = min([f.lineno] + [d.lineno for d in f.decorator_list]) - 1
    path.write_text(
        "".join(lines[:start])
        + body.strip("\n")
        + "\n"
        + "".join(lines[f.end_lineno :])
    )


VERDICT = """
def decide(store,req):
    ident=req["ticket"]+"/"+str(req["rev"]);old=store.get("decision",ident)
    if old:
        if old["request"]!=req:raise ValueError("conflict")
        return old["receipt"]
    def chain(key):
        result={}
        while key:
            grant=store.get("grant",key)
            if key in result or not grant:return {}
            result[key]=grant;key=grant.get("parent")
        return result
    levels=chain(req["grant"]);p=Project(store);bad=[];edits=[]
    keys=[(x["series"],x["rid"],x["field"]) for x in req["lines"]]
    for idx,x in enumerate(req["lines"]):
        front=p.field(req["parent"],*keys[idx])
        if not levels or req["delegate"]!=levels[req["grant"]]["delegate"] or not all(permits(g,dict(req,delegate=g["delegate"]),x) for g in levels.values()) or keys.count(keys[idx])!=1 or set(front)!=set(x["witness"]) or len(set(front.values()))<2 or x["take"] not in front:bad.append(idx)
        else:edits.append(dict(series=x["series"],lo=x["rid"],hi=x["rid"],set={x["field"]:front[x["take"]]}))
    for id,g in levels.items():
        spent=sum(len(e["request"]["lines"]) for e in store.scan("decision") if e["receipt"]["decision"]=="accepted" and id in chain(e["request"]["grant"]))
        if not bad and spent+len(req["lines"])>g["quota"]:bad=list(range(len(req["lines"])))
    ok=not bad
    if ok:store.put("node",req["head"],dict(id=req["head"],parents=[req["parent"]],edits=edits))
    v=dict(ticket=req["ticket"],rev=req["rev"],decision="accepted" if ok else "rejected",invalid=bad,head=req["head"] if ok else None)
    store.put("decision",ident,dict(receipt=v,request=req));return v
"""


def repair(work):
    p = work / "project/branchlib"
    (p / "graph.py").write_text(GRAPH)
    replace_fun(p / "project.py", "Project", "field", FIELD)
    replace_fun(p / "verdict.py", None, "decide", VERDICT)
    n = p / "notices.py"
    s = n.read_text().replace(
        'status="CANCELLED", utc=row["due"]', 'status="CANCELLED", utc=prior["utc"]'
    )
    assert 'utc=prior["utc"]' in s
    n.write_text(s)
    n = p / "outbox.py"
    s = n.read_text().replace('e["uid"] + ".ics"', 'key + ".ics"')
    assert 'key + ".ics"' in s
    n.write_text(s)
    n = p / "storage.py"
    s = n.read_text()
    s += """
def check_cycles(store):
    seen=set()
    def visit(k,active):
        if k in active:raise ValueError("cycle")
        if k in seen:return
        n=store.get("node",k)
        if n:
            for parent in n["parents"]:visit(parent,active|{k})
        seen.add(k)
    for n in store.scan("node"):visit(n["id"],set())
"""
    s = s.replace(
        "yield Store(db)",
        "\n            store=Store(db)\n            yield store\n            check_cycles(store)",
    )
    n.write_text(s)
