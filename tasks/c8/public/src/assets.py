"""Trace commissioning records across survey, field, receiving and OEM books."""

from collections import defaultdict, deque
from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class Link:
    left: str
    right: str
    relation: str
    source: str
    issued: str


def book_links(root, relations, cutoff=None):
    """Yield typed ledger entries and preserve the evidence required to revisit a join.

    Department stamps are literal identifiers. Do not strip punctuation or convert
    numeric suffixes to a common asset number. The same two digits can refer to a
    room, an electric bus or a piece of hardware in different registers.
    """
    for path in sorted(Path(root).rglob("*.json")):
        data=json.loads(path.read_text())
        issued=data.get("issued","")
        if cutoff and issued>cutoff:
            continue
        kind=data.get("type")
        if kind not in relations:
            continue
        a,b,relation=relations[kind]
        for row in data["records"]:
            if cutoff and row.get("signed_at","")[:10]>cutoff:
                continue
            if a in row and b in row:
                yield Link(row[a],row[b],relation,str(path),issued)


def chains(links, start, stop, limit=5):
    """Find simple paths with edge-level provenance, in either direction."""
    graph=defaultdict(list)
    for link in links:
        graph[link.left].append((link.right,link))
        graph[link.right].append((link.left,link))
    found=[]
    queue=deque([(start,[],{start})])
    while queue:
        node,path,visited=queue.popleft()
        if stop(node) and path:
            found.append(path)
            continue
        if len(path)>=limit:
            continue
        for neighbour,link in graph[node]:
            if neighbour not in visited:
                queue.append((neighbour,path+[(neighbour,link)],visited|{neighbour}))
    return found


def review(paths):
    """Group evidence by final identifier without losing competing editions."""
    result=defaultdict(list)
    for path in paths:
        end=path[-1][0]
        result[end].append([{"to":n,"source":e.source,"date":e.issued,
                             "relation":e.relation} for n,e in path])
    return dict(result)


def conflicting_links(links):
    """Find competing assignments from the same office for engineering review.

    A transfer can legitimately supersede an earlier assignment. Keep its time
    and provenance rather than discarding all but a single apparent match.
    """
    grouped=defaultdict(list)
    for link in links:
        grouped[link.left,link.relation].append(link)
    result=[]
    for (origin,relation),records in sorted(grouped.items()):
        if len({r.right for r in records})>1:
            result.append({"origin":origin,"relation":relation,
                           "assignments":[{"to":r.right,"issued":r.issued,"source":r.source}
                               for r in sorted(records,key=lambda e:(e.issued,e.source,e.right))]})
    return result


def located_at(links,key,issue):
    """Return the exact dated joins available when a named record was issued."""
    return [edge for edge in links if edge.issued<=issue and key in (edge.left,edge.right)]
