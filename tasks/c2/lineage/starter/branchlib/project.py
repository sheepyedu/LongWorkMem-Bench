from functools import lru_cache
from .codec import FIELDS
from .slots import uid,due,occurrences
from .selectors import matches
from .frontier import merge,resolved
from .graph import Graph

class Project:
    def __init__(self,store):
        self.store=store;self.graph=Graph(store)
    @lru_cache(None)
    def field(self,head,series,rid,key):
        node=self.graph.node(head);base=self.store.get("series",series)
        parents=[self.field(p,series,rid,key) for p in node["parents"]]
        front=merge(self.graph,parents) if parents else {"@"+series:base["base"][key]}
        for edit in node["edits"]:
            if matches(edit,series,rid) and key in edit["set"]:
                front={head:edit["set"][key]}
        return front
    def row(self,head,series,rid):
        s=self.store.get("series",series)
        if rid not in occurrences(s):raise ValueError("not a service day")
        fronts={k:self.field(head,series,rid,k) for k in FIELDS}
        v={k:resolved(b) for k,b in fronts.items()}
        return dict(series=series,rid=rid,uid=uid(s,rid),values=v,writers={k:sorted(b) for k,b in fronts.items()},due=due(s,rid,v["clock"],v["shift"]))
