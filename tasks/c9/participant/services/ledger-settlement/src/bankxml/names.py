NAMESPACES = {
    "urn:iso:std:iso:20022:tech:xsd:camt.053.001.02":"02",
    "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08":"08",
}


class Nodes:
    def __init__(self, namespace, versions=NAMESPACES):
        if namespace not in versions:
            raise ValueError("unsupported cash-statement namespace")
        self.namespace=namespace
        self.version=versions[namespace]

    def named(self, name):
        return "{"+self.namespace+"}"+name

    def all(self, node, path):
        query="/".join(self.named(key) for key in path.split("/"))
        return node.findall(query)

    def one(self, node, path, optional=False):
        hits=self.all(node,path)
        if optional and not hits:
            return None
        if len(hits)!=1:
            raise ValueError(f"expected one {path} element, found {len(hits)}")
        return hits[0]

    def text(self, node, path, optional=False):
        item=self.one(node,path,optional)
        if item is None:
            return None
        if len(item) or item.text is None or not item.text.strip():
            raise ValueError("expected text in "+path)
        return item.text.strip()

    def choice(self, node, paths):
        values=[self.text(node,p,True) for p in paths]
        defined=[v for v in values if v is not None]
        if len(defined)!=1:
            raise ValueError("expected exactly one of "+", ".join(paths))
        return defined[0]
