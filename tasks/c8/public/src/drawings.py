"""Version-aware reader for the dispatch and pipe survey registers."""

from collections import defaultdict, deque
import json
import math
from pathlib import Path


def drawings(folder):
    """Yield recorded assets with the source sheet and edition preserved."""
    for path in sorted(Path(folder).rglob("*.json")):
        data = json.loads(path.read_text())
        if data.get("type") not in ("cable-survey","water-survey","interchange-survey"):
            continue
        for row in data.get("records",[]):
            record = dict(row)
            record.update(sheet=data["sheet"], issued=data["issued"], source=str(path))
            yield record


def as_of(records, issued):
    current = {}
    for record in records:
        if record["issued"]>issued:
            continue
        key = (record.get("tag"),record.get("inspection"))
        if key not in current or current[key]["issued"]<record["issued"]:
            current[key]=record
    return list(current.values())


def drawing_graph(records, *, include_reserves=False):
    graph = defaultdict(list)
    for r in records:
        left,right = r.get("from"),r.get("to")
        if not left or not right:
            continue
        if r.get("book_position")=="reserve" and not include_reserves:
            continue
        graph[left].append((right,r["tag"]))
        graph[right].append((left,r["tag"]))
    return dict(graph)


def path_tags(graph, source, target):
    """Recover the shortest recorded path for a service ticket."""
    queue = deque([source])
    parent = {source:None}
    while queue:
        node = queue.popleft()
        if node==target:
            tags = []
            while parent[node] is not None:
                node,tag = parent[node]
                tags.append(tag)
            return list(reversed(tags))
        for nxt,tag in graph.get(node,[]):
            if nxt not in parent:
                parent[nxt]=node,tag
                queue.append(nxt)
    return None


def nameplate(record):
    """Normalize a survey length to metres, retaining conflicting or missing fields."""
    unit=record.get("length_unit")
    scales={"m":1.,"km":1000.,"ft":0.3048}
    if unit not in scales:
        raise ValueError(f"unsupported drawing length unit {unit}")
    value=float(record["length"])*scales[unit]
    if not math.isfinite(value) or value<0:
        raise ValueError("invalid drawing length")
    return {"tag":record["tag"],"length_m":value,"edition":record.get("issued"),
            "source":record.get("source"),"position":record.get("book_position")}


def islands(graph):
    """Enumerate all connected drawing components, including isolated terminals."""
    unseen=set(graph)
    for edges in graph.values():
        unseen.update(n for n,_ in edges)
    pieces=[]
    while unseen:
        stack=[min(unseen)]
        reached=set()
        while stack:
            node=stack.pop()
            if node in reached:
                continue
            reached.add(node)
            stack.extend(n for n,_ in graph.get(node,()) if n not in reached)
        unseen-=reached
        pieces.append(sorted(reached))
    return pieces


def compare_sheets(earlier,later):
    """List engineering changes while keeping reversals of the drawing arrow distinct."""
    old={row["tag"]:row for row in earlier}
    new={row["tag"]:row for row in later}
    changes=[]
    for tag in sorted(old.keys()|new.keys()):
        a,b=old.get(tag),new.get(tag)
        if a is None or b is None:
            changes.append({"tag":tag,"change":"added" if a is None else "removed"})
            continue
        for key in ("from","to","book_position","voltage_kv","bore_mm"):
            if a.get(key)!=b.get(key):
                changes.append({"tag":tag,"field":key,"before":a.get(key),"after":b.get(key)})
        if "length" in a and "length" in b:
            lm,rm=nameplate(a)["length_m"],nameplate(b)["length_m"]
            if abs(lm-rm)>0.01:
                changes.append({"tag":tag,"field":"length_m","before":lm,"after":rm})
    return changes
