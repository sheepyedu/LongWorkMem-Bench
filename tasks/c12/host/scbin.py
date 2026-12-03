"""Independent host reader/writer for the C12 v1 interchange envelope."""
from dataclasses import dataclass
from struct import Struct

HEADER = Struct("<16s4I")
NODE = Struct("<6I")
INDEX = Struct("<I")
MAGIC = b"SYMCORE_BIN_V1\x00\x00"


@dataclass(frozen=True)
class Node:
    head: str
    payload: str = ""
    children: tuple[int, ...] = ()


def encode(nodes):
    pool = bytearray()
    slices = {}
    records = bytearray()
    edges = bytearray()

    def intern(value):
        if value not in slices:
            raw = value.encode("utf-8")
            slices[value] = len(pool), len(raw)
            pool.extend(raw)
        return slices[value]

    for node in nodes:
        records.extend(NODE.pack(*intern(node.head), *intern(node.payload),
                                 len(edges) // INDEX.size, len(node.children)))
        for child in node.children:
            edges.extend(INDEX.pack(child))
    blob = HEADER.pack(MAGIC, len(nodes), len(edges) // INDEX.size, len(pool), 0)
    blob += records + edges + pool
    decode(blob)
    return blob


def decode(blob):
    if len(blob) < HEADER.size:
        raise ValueError("Short header")
    magic, count, edge_count, size, reserved = HEADER.unpack_from(blob)
    edge_start = HEADER.size + count * NODE.size
    pool_start = edge_start + edge_count * INDEX.size
    if magic != MAGIC or not count or reserved or len(blob) != pool_start + size:
        raise ValueError("Invalid envelope")

    def string(offset, length):
        if offset + length > size:
            raise ValueError("Text slice out of range")
        return blob[pool_start + offset:pool_start + offset + length].decode("utf-8")

    nodes = []
    referenced = set()
    for index in range(count):
        h, hl, p, pl, start, length = NODE.unpack_from(blob, HEADER.size + index * NODE.size)
        if start + length > edge_count:
            raise ValueError("Edge slice out of range")
        head, payload = string(h, hl), string(p, pl)
        children = tuple(INDEX.unpack_from(blob, edge_start + i * INDEX.size)[0]
                         for i in range(start, start + length))
        if not head or any(child >= index for child in children):
            raise ValueError("Empty head or invalid dependency")
        referenced.update(children)
        nodes.append(Node(head, payload, children))
    if len(referenced) != count - 1:
        raise ValueError("Unreachable nodes")
    return nodes
