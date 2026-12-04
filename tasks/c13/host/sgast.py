"""Independent SGAST_V1 oracle and structural validator used by the host."""
from collections import deque
from enum import Enum
from functools import cache
import re
import struct

HEADER = struct.Struct("<8s8I")
NODE = struct.Struct("<6I")
EDGE = struct.Struct("<3I")
MAGIC = b"SGAST_V1"
SCALARS = {"#str", "#int", "#float", "#bool", "#none", "#enum"}
REPORT_ROLES = {"expressions":"#list", "from":"From", "where":"Where", "with":"With"}
INTEGER = re.compile(r"[+-]?[0-9]+")


def valid_scalar(kind,value):
    if kind=="#bool":
        return value in {"true","false"}
    if kind=="#none":
        return not value
    if kind=="#int":
        return bool(INTEGER.fullmatch(value))
    if kind=="#float":
        try:
            return float.fromhex(value).hex()==value
        except (ValueError,OverflowError):
            return False
    if kind=="#enum":
        names=value.split(".")
        return len(names)>=2 and all(name.isidentifier() for name in names)
    return True


def parts(value):
    from sqlglot import exp
    if isinstance(value, exp.Expression):
        args = dict(value.args)
        for name, obj in (("$comments", value.comments), ("$type", value.type), ("$meta", value._meta)):
            if obj is not None:
                args[name] = obj
        return type(value).__name__, "", sorted(args.items())
    if isinstance(value, (list, tuple)):
        return "#list", "", [("", x) for x in value]
    if isinstance(value, dict):
        return "#map", "", sorted(value.items())
    if isinstance(value, Enum):
        return "#enum", type(value).__qualname__ + "." + value.name, ()
    if isinstance(value, bool):
        return "#bool", str(value).lower(), ()
    if isinstance(value, str):
        return "#str", value, ()
    if isinstance(value, int):
        return "#int", str(value), ()
    if isinstance(value, float):
        return "#float", value.hex(), ()
    if value is None:
        return "#none", "", ()
    raise ValueError(f"Unsupported AST scalar {type(value).__name__}")


def encode(root, dialect="ansi"):
    seen = {"": (0, 0)}
    pool, nodes, edges = bytearray(), bytearray(), bytearray()

    def intern(text):
        if text not in seen:
            data = text.encode()
            seen[text] = (len(pool), len(data))
            pool.extend(data)
        return seen[text]

    dialect_span = intern(dialect)
    queue = deque([root])
    while queue:
        kind, scalar, children = parts(queue.popleft())
        first = len(edges) // EDGE.size
        nodes.extend(NODE.pack(*intern(kind), *intern(scalar), first, len(children)))
        for role, child in children:
            edges.extend(EDGE.pack(*intern(role), len(edges) // EDGE.size + 1))
            queue.append(child)
    return HEADER.pack(MAGIC, len(nodes)//NODE.size, len(edges)//EDGE.size,
                       len(pool), *dialect_span, 0, 0, 0) + nodes + edges + pool


def inspect(data, *, warehouse_report=False):
    if len(data) < HEADER.size:
        raise ValueError("Incomplete SGAST header")
    magic, n, e, size, doff, dlen, root, r1, r2 = HEADER.unpack_from(data)
    edge_start = HEADER.size + n * NODE.size
    pool_start = edge_start + e * EDGE.size
    if (magic != MAGIC or n == 0 or e != n-1 or (root, r1, r2) != (0, 0, 0)
            or pool_start + size != len(data)):
        raise ValueError("Invalid SGAST layout")
    data[pool_start:].decode("utf-8")
    def string(offset, length):
        if offset + length > size or (length == 0 and offset):
            raise ValueError("Invalid SGAST string span")
        return data[pool_start+offset:pool_start+offset+length].decode("utf-8")
    dialect = string(doff, dlen)
    if not dialect:
        raise ValueError("Missing dialect")
    cursor = 0
    for index in range(n):
        k, kl, s, sl, first, count = NODE.unpack_from(data, HEADER.size + index*NODE.size)
        kind, value = string(k, kl), string(s, sl)
        if first != cursor or first+count > e or not kind or (index == 0 and kind.startswith("#")):
            raise ValueError("Invalid SGAST node")
        if kind.startswith("#") and kind not in SCALARS | {"#list", "#map"}:
            raise ValueError("Invalid SGAST kind")
        if (kind in SCALARS and (count or not valid_scalar(kind,value))) or (kind not in SCALARS and value):
            raise ValueError("Invalid SGAST scalar")
        if index == 0 and warehouse_report:
            if kind != "Select":
                raise ValueError("Missing SGAST report expression")
            roles={}
            for edge in range(count):
                off,length,child=EDGE.unpack_from(data,edge_start+edge*EDGE.size)
                role=string(off,length)
                if role not in REPORT_ROLES:
                    continue
                if child!=edge+1 or child>=n:
                    raise ValueError("Invalid SGAST ownership")
                k_off,k_len,_,_,_,items=NODE.unpack_from(data,HEADER.size+child*NODE.size)
                roles[role]=string(k_off,k_len)
                if not items:
                    raise ValueError("Empty SGAST report argument")
            if any(roles.get(role)!=expected for role,expected in REPORT_ROLES.items()):
                raise ValueError("Invalid SGAST report expression arguments")
        previous = None
        for edge in range(first, first + count):
            off, length, child = EDGE.unpack_from(data, edge_start + edge*EDGE.size)
            role = string(off, length)
            if child != edge+1 or child <= index:
                raise ValueError("Invalid SGAST ownership")
            if kind == "#list":
                if role:
                    raise ValueError("Named SGAST list item")
            elif previous is not None and role <= previous:
                raise ValueError("Duplicate or unordered SGAST role")
            previous = role
        cursor += count
    if cursor != e:
        raise ValueError("Unclaimed SGAST edge")
    return {"dialect": dialect, "nodes": n, "edges": e, "pool_bytes": size}


@cache
def report_dialects():
    from .oracle import cache_inputs
    return {name:read for name,read,_ in cache_inputs()}


def inspect_report(data,name):
    info=inspect(data,warehouse_report=True)
    if info["dialect"]!=report_dialects().get(name):
        raise ValueError("SGAST report source dialect differs from the delivery list")
    return info
