"""Bounded exact graph search and per-level ablation evidence."""

from collections import deque
from dataclasses import dataclass
from time import monotonic

from . import oracle, scenario as s

MAX_NODES = 5000
MAX_SECONDS = 7.0
MAX_CERTIFICATE_EDGES = 1500


@dataclass(frozen=True)
class Search:
    status: str
    actions: tuple | None
    nodes: int
    edges: tuple = ()

    @property
    def depth(self):
        return len(self.actions) if self.actions is not None else None

    def json(self):
        return dict(status=self.status, actions=list(self.actions) if self.actions is not None else None,
                    depth=self.depth, nodes=self.nodes)


def solve(raw, variant, *, disabled=(), permissive=False, max_depth=None, max_nodes=MAX_NODES, certify=False,
          gameplay_facing=False):
    level = oracle.parse_level(raw)
    initial = oracle.Board(level.pieces)
    uses_move = any(p.text and p.kind == "move" for p in level.pieces)

    def key(board):
        small = tuple((p.id, p.kind, p.text, p.row, p.col, p.direction if uses_move else None)
                      for p in board.pieces)
        return small, board.phase, board.counter

    first = key(initial)
    parents = {first: (None, None, 0)}
    queue = deque([(first, initial)])
    edges = []
    expanded, horizon = 0, False
    deadline = monotonic() + MAX_SECONDS

    def path_to(location):
        path = []
        while parents[location][0] is not None:
            location, instruction, _ = parents[location]
            path.append(instruction)
        return tuple(reversed(path))

    while queue:
        if expanded >= max_nodes or monotonic() >= deadline:
            return Search("search_limit", None, expanded)
        location, current = queue.popleft()
        depth = parents[location][2]
        if max_depth is not None and depth >= max_depth:
            horizon = True
            continue
        expanded += 1
        prefix = path_to(location) if certify else None
        for action in ("right", "down", "left", "up", "wait"):
            after = oracle.transition(level, current, action, variant, disabled, permissive=permissive)
            if certify:
                if len(edges) >= MAX_CERTIFICATE_EDGES:
                    return Search("certificate_limit", None, expanded)
                frame = oracle.state(level, after, range(depth + 1))
                edges.append({"actions": (*prefix, action), "hash": oracle.state_hash(
                    frame, keep_facing=uses_move or not gameplay_facing,
                )})
            follow = key(after)
            if follow in parents or after.phase == "stalled":
                continue
            parents[follow] = location, action, depth + 1
            if after.phase == "won":
                return Search("solved", path_to(follow), expanded, tuple(edges))
            queue.append((follow, after))
    return Search("depth_limit" if horizon else "exhausted", None, expanded)


def quality(depth, classes):
    return (len(classes) / len(s.ABLATED_GROUPS)) * max(0.0, 1.0 - abs(depth - 22) / 12)


def level_identity(level):
    parsed = oracle.parse_level(level)
    # Ignore user-generated IDs and display metadata when detecting duplicates.
    return parsed.grid, tuple(sorted((p.kind, p.text, p.row, p.col, p.direction) for p in parsed.pieces))


def challenge(raw, variant, *, gameplay_facing=False):
    full = solve(raw, variant, max_depth=35, certify=True, gameplay_facing=gameplay_facing)
    row = dict(search=full.json(), ablations={}, permissive=None, quality=0.0, gate="depth",
               frames=[], branches=[], level=raw)
    if full.depth is None or full.depth < 10:
        return row
    required = []
    for group in s.ABLATED_GROUPS:
        probes = {}
        for mechanism in group:
            if not any(piece.get("isText") and piece.get("kind") == mechanism for piece in raw["entities"]):
                continue
            test = solve(raw, variant, disabled=(mechanism,))
            probes[mechanism] = test.json()
        row["ablations"].update(probes)
        if any(item["status"] == "exhausted" for item in probes.values()):
            required.append(group[0])
    permissive = solve(raw, variant, permissive=True, max_depth=max(0, full.depth - 3))
    shortcut = permissive.depth is not None
    row.update(permissive=permissive.json(), required=required,
               quality=quality(full.depth, required) if not shortcut else 0.0,
               gate="shortcut" if shortcut else ("ready" if permissive.status != "search_limit" else "search_limit"))
    if row["gate"] == "ready":
        row["frames"] = oracle.replay(raw, full.actions, variant)
        row["branches"] = list(full.edges)
    else:
        row["quality"] = 0.0
    return row
