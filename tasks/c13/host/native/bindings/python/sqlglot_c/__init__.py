"""Python ownership and callback adapters for the warehouse C++ engine."""
from collections import namedtuple
import os
from types import SimpleNamespace
import _warehouse_core as _c

_rules={}
_dialects={}
_types={}
_REVISED=True
Table=namedtuple("Table",["columns","rows"])


class ParseError(ValueError):
    def __init__(self,message,text,offset):
        before=text.encode()[:offset].decode(errors="ignore")
        tail=text[len(before):]
        token=tail[:1]
        if token and (token.isalnum() or token in "_$"):
            end=1
            while end<len(tail) and (tail[end].isalnum() or tail[end] in "_$"):
                end+=1
            token=tail[:end]
        self.errors=[{"description":message,"line":before.count("\n")+1,"col":len(before.rsplit("\n",1)[-1])+len(token),
                      "highlight":token,"start_context":before[-100:],"end_context":text[len(before)+len(token):][:100]}]
        super().__init__(message)


class Expression:
    __slots__=("_tree","_schema")
    def __init__(self,tree,schema=None):
        self._tree=tree
        self._schema=schema
    @property
    def name(self):
        return _c.name(self._tree)
    @property
    def parent(self):
        return _wrap(_c.parent(self._tree),self._schema)
    @property
    def type(self):
        label=_c.type_of(self._tree,self._schema)
        return SimpleNamespace(sql=lambda dialect=None:label)
    @property
    def selects(self):
        children=_c.get(self._tree,"expressions")
        return [_wrap(n,self._schema) for _,n in _c.children(children)] if children else []
    def sql(self,dialect=None,**options):
        return _c.emit(self._tree,dialect or "ansi",_REVISED)
    def copy(self):
        return _wrap(_c.clone(self._tree),self._schema)
    def as_(self,name,quoted=False):
        return _wrap(_c.alias(self._tree,name,quoted),self._schema)
    def transform(self,callback,*args,**kwargs):
        def visit(capsule):
            node=_wrap(capsule,self._schema)
            result=callback(node,*args,**kwargs)
            return None if result is node else result._tree
        return _wrap(_c.transform(self._tree,visit,None),self._schema)
    def walk(self):
        return self.find_all(Expression)
    def find_all(self,*kinds):
        names=[] if Expression in kinds else [kind.__name__ for kind in kinds]
        return (_wrap(node,self._schema) for node in _c.find(self._tree,names))


def _wrap(tree,schema=None):
    if tree is None:
        return None
    kind=_c.kind(tree)
    cls=_types.get(kind)
    if cls is None:
        cls=_types[kind]=type(kind,(Expression,),{"__slots__":()})
    return cls(tree,schema)


class Dialect:
    pass


class Tokenizer:
    def __init__(self,dialect="ansi"):
        self.dialect=dialect
    def tokenize(self,sql):
        return _c.scan(sql,self.dialect)


class Parser:
    def parse(self,sql,read=None):
        return parse(sql,read=read)


class Generator:
    def generate(self,expr,dialect=None):
        return expr.sql(dialect)


def _customize(root,client):
    if root is None or client is None:
        return root
    def replace(tree):
        value=_c.get(tree,"this")
        result=client.expand(_c.value(value).upper())
        return result._tree if result is not None else None
    return _wrap(_c.transform(root._tree,replace,"Anonymous"))


def parse_one(sql,read=None,**options):
    if isinstance(sql,Expression):
        return sql
    if isinstance(sql,bytes):
        sql=sql.decode("utf-8")
    if ";" in sql:
        expressions=parse(sql,read)
        if expressions[0] is None:
            raise ParseError("No expression",sql,0)
        return expressions[0]
    client=_dialects.get(read)
    try:
        root=_wrap(_c.parse(sql,"ansi" if client else read or "ansi"))
    except _c.SyntaxError as exc:
        raise ParseError(exc.args[0],sql,exc.args[1]) from None
    return _customize(root,client)


def parse(sql,read=None,**options):
    if isinstance(sql,bytes):
        sql=sql.decode("utf-8")
    client=_dialects.get(read)
    try:
        roots=_c.parse_many(sql,"ansi" if client else read or "ansi")
    except _c.SyntaxError as exc:
        raise ParseError(exc.args[0],sql,exc.args[1]) from None
    return [_customize(_wrap(root),client) for root in roots]


def transpile(sql,read=None,write=None,**options):
    return [tree.sql(write) if tree is not None else "" for tree in parse(sql,read)]


def register_dialect(name,cls):
    _dialects[name]=cls()


def register_rule(name,callback):
    _rules[name]=callback


def unregister_rule(name):
    _rules.pop(name,None)


def optimize(expression,schema=None,dialect=None,rules=None,**options):
    import sys
    node=parse_one(expression,dialect)
    if rules is None or not any(r in _rules for r in rules):
        return _wrap(_c.optimize(node._tree,schema,rules,_REVISED),schema)
    for rule in rules:
        if rule in _rules:
            node=_wrap(_c.callback(_rules[rule],node,sys.modules[__name__]),schema)
        else:
            node=_wrap(_c.optimize(node._tree,schema,[rule],_REVISED),schema)
    return node


class MappingSchema(dict):
    def add_table(self,table,column_mapping,**options):
        name=table.name if hasattr(table,"name") else str(table)
        self[name]=dict(column_mapping)

    def column_names(self,table,**options):
        name=table.name if hasattr(table,"name") else str(table)
        return list(self.get(name,{}))


def build_scope(expression):
    root=parse_one(expression)
    results=_c.scopes(root._tree)
    scopes=[SimpleNamespace(expression=_wrap(node),sources={},parent=None,columns=[_wrap(c) for c in columns])
            for node,_,_,columns in results]
    for scope,(_,parent,sources,_) in zip(scopes,results):
        scope.parent=scopes[parent] if parent>=0 else None
        scope.sources={key:scopes[nested] if nested>=0 else _wrap(table) for key,nested,table in sources}
    return scopes[0] if scopes else None



def annotate_types(node,schema=None,**options):
    node._schema=schema
    return node


def lineage(column,sql,schema=None,dialect=None):
    tree=parse_one(sql,dialect)
    pairs=_c.lineage(tree._tree,column,schema)
    nodes={}
    for parent,child in pairs:
        for k in (parent,child):
            if k not in nodes:
                nodes[k]=SimpleNamespace(name=k,downstream=[],expression=None)
        nodes[parent].downstream.append(nodes[child])
    children={c for _,c in pairs}
    key=next((p for p,_ in pairs if p not in children),column)
    return nodes.get(key,SimpleNamespace(name=key,downstream=[],expression=None))


def execute(sql,tables):
    return Table(*_c.execute(parse_one(sql)._tree,tables))


def dump_sgast(tree,path):
    _c.dump(tree._tree,os.fspath(path))


def load_sgast(path):
    return _wrap(_c.load(os.fspath(path)))
