from functools import lru_cache
class Graph:
    def __init__(self,store):self.store=store
    @lru_cache(None)
    def node(self,k):
        node=self.store.get("node",k)
        if node is None:raise ValueError("unavailable predecessor "+k)
        return node
    @lru_cache(None)
    def ancestors(self,k):
        result=set()
        for p in self.node(k)["parents"]:
            result.add(p);result.update(self.ancestors(p))
        return result
    def precedes(self,earlier,later):
        return not later.startswith("@") and earlier in self.node(later)["parents"]
