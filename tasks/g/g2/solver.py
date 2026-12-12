"""Bounded exact graph search and per-level ablation evidence."""

from collections import deque
from dataclasses import dataclass
from time import monotonic

from . import oracle, scenario as s

MAX_NODES = 5000
MAX_SECONDS = 7.0
MAX_CERTIFICATE_EDGES = 1500
VERIFIED_SECONDS = 30.0
ACTIONS = ("right", "down", "left", "up", "wait")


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
          gameplay_facing=False, active_facing=False, max_seconds=None, max_certificate_edges=MAX_CERTIFICATE_EDGES):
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
    deadline = monotonic() + (MAX_SECONDS if max_seconds is None else max_seconds)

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
        for action in ACTIONS:
            after = oracle.transition(level, current, action, variant, disabled, permissive=permissive)
            if certify:
                if len(edges) >= max_certificate_edges:
                    return Search("certificate_limit", None, expanded)
                frame = oracle.state(level, after, range(depth + 1), include_move_ids=active_facing)
                move_ids = frame.get("moveIds")
                edges.append({"actions": (*prefix, action), "moveIds": move_ids,
                              "hash": oracle.state_hash(frame, keep_facing=uses_move or not gameplay_facing, move_ids=move_ids)})
            follow = key(after)
            if follow in parents or after.phase == "stalled":
                continue
            parents[follow] = location, action, depth + 1
            if after.phase == "won":
                return Search("solved", path_to(follow), expanded, tuple(edges))
            queue.append((follow, after))
    return Search("depth_limit" if horizon else "exhausted", None, expanded)


def quality(depth, classes):
    if not 10 <= depth <= 35:
        return 0.0
    # Reward all eligible depths. Keep 19 at the reference anchor and 22 at the peak.
    return (len(classes) / len(s.ABLATED_GROUPS)) / (1 + abs(depth - 22) / 9)


def level_identity(level):
    parsed = oracle.parse_level(level)
    # Ignore user-generated IDs and display metadata when detecting duplicates.
    return parsed.grid, tuple(sorted((p.kind, p.text, p.row, p.col, p.direction) for p in parsed.pieces))


def challenge(raw, variant, *, gameplay_facing=False, active_facing=False, verified=False):
    seconds = VERIFIED_SECONDS if verified else MAX_SECONDS
    certificate_edges = MAX_NODES * len(ACTIONS) if verified else MAX_CERTIFICATE_EDGES
    full = solve(raw, variant, max_depth=35, certify=True, gameplay_facing=gameplay_facing, active_facing=active_facing,
                 max_seconds=seconds, max_certificate_edges=certificate_edges)
    row = dict(search=full.json(), ablations={}, permissive=None, quality=0.0, gate="depth",
               frames=[], branches=[], level=raw)
    if full.depth is None or full.depth < 10:
        if verified and full.depth is None:
            row["gate"] = full.status
        return row
    required = []
    required_mechanics = []
    for group in s.ABLATED_GROUPS:
        probes = {}
        for mechanism in group:
            if not any(piece.get("isText") and piece.get("kind") == mechanism for piece in raw["entities"]):
                continue
            test = solve(raw, variant, disabled=(mechanism,), max_seconds=seconds)
            probes[mechanism] = test.json()
        row["ablations"].update(probes)
        essential = [mechanism for mechanism, item in probes.items() if item["status"] == "exhausted"]
        if essential:
            required.append(group[0])
            required_mechanics.append(essential)
    permissive = solve(raw, variant, permissive=True, max_depth=max(0, full.depth - 3), max_seconds=seconds)
    shortcut = permissive.depth is not None
    row.update(permissive=permissive.json(), required=required,
               quality=quality(full.depth, required) if not shortcut else 0.0,
               gate="shortcut" if shortcut else ("ready" if permissive.status != "search_limit" else "search_limit"))
    if verified:
        row.update(required_mechanics=required_mechanics, certificate_edges=len(full.edges))
    if row["gate"] == "ready":
        row["frames"] = oracle.replay(raw, full.actions, variant, include_move_ids=active_facing)
        row["branches"] = list(full.edges)
    else:
        row["quality"] = 0.0
    return row
