"""Independent host interpreter. It never loads participant JavaScript."""

from collections import defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
from hashlib import sha256
import json
import re

from . import scenario as s

ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
SUBJECTS = frozenset((*s.NOUNS, "text"))
TARGETS = frozenset((*s.NOUNS, *s.PROPERTIES))
MAX_PIECES = 192


@dataclass(frozen=True, order=True)
class Piece:
    id: str
    kind: str
    text: bool
    row: int
    col: int
    direction: str = "right"

    @property
    def cell(self):
        return self.row, self.col

    @property
    def subject(self):
        return "text" if self.text else self.kind

    def json(self, layer=0):
        return dict(id=self.id, kind=self.kind, isText=self.text, row=self.row, col=self.col, dir=self.direction, z=layer)


@dataclass(frozen=True)
class Law:
    subject: str
    conditions: tuple
    verb: str
    target: str
    negated: bool
    cells: tuple

    def json(self):
        return dict(subject=self.subject, cond=list(self.conditions) or None, verb=self.verb,
                    target=self.target, negated=self.negated, cells=[list(cell) for cell in self.cells])


@dataclass(frozen=True)
class Board:
    pieces: tuple
    phase: str = "playing"
    counter: int = 0


@dataclass(frozen=True)
class Level:
    id: str
    grid: tuple
    pieces: tuple
    ruleset: str

    def playable(self, cell):
        row, col = cell
        return 0 <= row < 9 and 0 <= col < 11 and self.grid[row][col] == "."


def parse_level(raw):
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not ID.fullmatch(raw["id"]):
        raise ValueError("Level needs a portable string ID")
    grid = raw.get("grid")
    if not isinstance(grid, list) or len(grid) != 9 or any(
        not isinstance(row, str) or len(row) != 11 or set(row) - {".", "#"} for row in grid
    ):
        raise ValueError("Grid needs nine rows of eleven cells")
    items = raw.get("entities")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_PIECES:
        raise ValueError("Level entities must be a nonempty bounded array")
    pieces = {}
    for item in items:
        if not isinstance(item, dict) or type(item.get("isText")) is not bool:
            raise ValueError("Invalid entity")
        uid, kind = item.get("id"), item.get("kind")
        row, col = item.get("row"), item.get("col")
        direction = item.get("dir", "right")
        if (not isinstance(uid, str) or not ID.fullmatch(uid) or uid in pieces or
                kind not in (s.WORDS if item["isText"] else s.NOUNS) or direction not in tuple(s.DIRECTIONS) or
                type(row) is not int or type(col) is not int or not 0 <= row < 9 or not 0 <= col < 11 or
                grid[row][col] != "."):
            raise ValueError("Invalid entity identifier, kind, coordinate or direction")
        pieces[uid] = Piece(uid, kind, item["isText"], row, col, direction)
    ruleset = raw.get("ruleset", "classic")
    if ruleset not in ("classic", "season"):
        raise ValueError("Unknown ruleset")
    return Level(raw["id"], tuple(grid), tuple(sorted(pieces.values())), ruleset)


def _matches(token, subject):
    return (subject != "text" and subject != token[4:]) if token.startswith("not ") else token == subject


def _choices(strip, index, words):
    if index < len(strip):
        yield from sorted(set(strip[index]) & words)


def _terms(strip, index, words):
    for word in _choices(strip, index, words | {"not"}):
        if word == "not":
            for other in _choices(strip, index + 1, words):
                yield "not " + other, index + 2
        else:
            yield word, index + 1


def _lists(strip, index, words):
    for term, stop in _terms(strip, index, words):
        yield (term,), stop
        if "and" in _choices(strip, stop, {"and"}):
            for tail, end in _lists(strip, stop + 1, words):
                yield (term, *tail), end


def _phrases(strip, start):
    for subjects, stop in _lists(strip, start, SUBJECTS):
        conditionals = (
            list(_lists(strip, stop + 1, SUBJECTS)) if "on" in _choices(strip, stop, {"on"}) else []
        )
        for conditions, verb_at in [((), stop), *conditionals]:
            for verb in _choices(strip, verb_at, {"is", "has", "make"}):
                allowed = TARGETS if verb == "is" else frozenset(s.NOUNS)
                for targets, end in _lists(strip, verb_at + 1, allowed):
                    yield end, subjects, conditions, verb, targets


@lru_cache(maxsize=8192)
def _laws(words):
    tiles = defaultdict(set)
    for row, col, kind in words:
        tiles[row, col].add(kind)
    laws = set()
    lines = [[(r, c) for c in range(11)] for r in range(9)]
    lines.extend([(r, c) for r in range(9)] for c in range(11))
    for cells in lines:
        strip = [tiles[cell] for cell in cells]
        candidates = []
        for start, choices in enumerate(strip):
            if choices & (SUBJECTS | {"not"}):
                candidates.extend((start, *phrase) for phrase in _phrases(strip, start))
        for start, end, subjects, conditions, verb, targets in candidates:
            if any(a <= start and b >= end and (a, b) != (start, end) for a, b, *_ in candidates):
                continue
            for subject in subjects:
                for target in targets:
                    laws.add(Law(subject, conditions, verb, target.removeprefix("not "),
                                 target.startswith("not "), tuple(cells[start:end])))
    return tuple(sorted(laws, key=lambda law: (law.cells, law.subject, law.verb, law.target, law.conditions, law.negated)))


def laws_for(pieces):
    return _laws(tuple(sorted({(p.row, p.col, p.kind) for p in pieces if p.text})))


class Rules:
    def __init__(self, pieces, disabled=()):
        self.pieces, self.disabled = pieces, frozenset(disabled)
        self.laws = laws_for(pieces)
        self.at = defaultdict(list)
        for p in pieces:
            self.at[p.cell].append(p)
        self.effects = {p.id: self.for_piece(p) for p in pieces}

    def for_piece(self, piece):
        others = [other.subject for other in self.at[piece.cell] if other.id != piece.id]
        active = []
        for law in self.laws:
            if (not _matches(law.subject, piece.subject) or law.verb in self.disabled or
                    law.target in self.disabled or ("on" in self.disabled and law.conditions) or
                    ("not" in self.disabled and (law.negated or law.subject.startswith("not ") or
                     any(term.startswith("not ") for term in law.conditions)))):
                continue
            if all((term[4:] not in others) if term.startswith("not ") else term in others
                   for term in law.conditions):
                active.append(law)
        return active

    def targets(self, piece, verb):
        active = self.effects[piece.id]
        yes = {law.target for law in active if law.verb == verb and not law.negated}
        no = {law.target for law in active if law.verb == verb and law.negated}
        if verb == "is" and piece.text:
            yes.add("push")
        return yes - no

    def has(self, piece, prop):
        return prop in self.targets(piece, "is")

    def layer(self, piece):
        return int(self.has(piece, "float"))


def _move(level, pieces, rules, uid, direction, gate_chain, displaced):
    dr, dc = s.DIRECTIONS[direction]
    proposed = dict(pieces)
    changed = set()

    def attempt(piece, depth):
        target = piece.row + dr, piece.col + dc
        if not level.playable(target):
            return False
        occupants = sorted(other for other in proposed.values() if other.cell == target)
        swaps = []
        for other in occupants:
            open_shut = rules.has(piece, "open") and rules.has(other, "shut")
            if open_shut and (depth < 2 or gate_chain):
                continue
            pushed = rules.has(other, "push")
            if rules.has(other, "stop") and not pushed:
                return False
            if rules.has(piece, "swap") and rules.layer(piece) == rules.layer(other):
                swaps.append(other)
            elif pushed and not attempt(other, depth + 1):
                return False
        proposed[piece.id] = replace(piece, row=target[0], col=target[1], direction=direction)
        changed.add(piece.id)
        for other in swaps:
            proposed[other.id] = replace(other, row=piece.row, col=piece.col)
            changed.add(other.id)
        return True

    if not attempt(proposed[uid], 0):
        return False
    pieces.update(proposed)
    displaced.update(changed)
    return True


def _motion(level, pieces, rules, action, policy):
    if action in s.DIRECTIONS:
        dr, dc = s.DIRECTIONS[action]
        order = sorted(rules.pieces, key=lambda p: (-p.row * dr - p.col * dc, p.id))
        displaced = set()
        for piece in order:
            if rules.has(piece, "you") and piece.id not in displaced:
                _move(level, pieces, rules, piece.id, action, policy["gate_chain"], displaced)
    moved = set()
    for piece in sorted(rules.pieces):
        if rules.has(piece, "move") and piece.id not in moved:
            live = pieces[piece.id]
            if not _move(level, pieces, rules, piece.id, live.direction, policy["gate_chain"], moved):
                dirs = tuple(s.DIRECTIONS)
                pieces[piece.id] = replace(live, direction=dirs[dirs.index(live.direction) ^ 1])
                moved.add(piece.id)


def _teleport(pieces, rules, policy):
    groups = defaultdict(list)
    for piece in sorted(rules.pieces, key=lambda item: (*item.cell, item.id)):
        if not piece.text and rules.has(piece, "tele"):
            groups[piece.kind].append(piece)
    moved = set()
    for group in groups.values():
        if len(group) < 2:
            continue
        for index, source in enumerate(group):
            dest = group[(index + 1) % len(group)]
            for passenger in sorted(rules.at[source.cell]):
                if (passenger.id in moved or rules.has(passenger, "tele") or
                        rules.layer(passenger) != rules.layer(source)):
                    continue
                if policy["stack_swap"] and passenger.text and rules.has(dest, "swap"):
                    residents = sorted(p for p in rules.at[dest.cell] if p.text and p.id not in moved)
                    if residents:
                        resident = residents[0]
                        pieces[resident.id] = replace(resident, row=source.row, col=source.col)
                        moved.add(resident.id)
                pieces[passenger.id] = replace(passenger, row=dest.row, col=dest.col)
                moved.add(passenger.id)


def _create(pieces, piece, kind, counter):
    if len(pieces) >= MAX_PIECES:
        return counter
    while f"spawn-{counter}" in pieces:
        counter += 1
    uid = f"spawn-{counter}"
    pieces[uid] = Piece(uid, kind, False, piece.row, piece.col, piece.direction)
    return counter + 1


def _produce(pieces, rules, policy, counter, eligible=None):
    sources = sorted(piece for piece in rules.pieces if eligible is None or piece.id in eligible)
    for piece in sources:
        if piece.text:
            continue
        targets = rules.targets(piece, "is") & set(s.NOUNS)
        identity = [law for law in rules.effects[piece.id] if law.verb == "is" and not law.negated and
                    law.target == piece.kind]
        exclusions = any(law.conditions and (law.negated or law.subject.startswith("not "))
                         for law in rules.effects[piece.id] if law.verb == "is" and law.target in s.NOUNS)
        protected = bool(identity) and not (policy["conditional_not"] and exclusions and
                                           all(not law.conditions for law in identity))
        if targets and not protected:
            first, *extra = sorted(targets - {piece.kind}) if targets - {piece.kind} else [piece.kind]
            pieces[piece.id] = replace(piece, kind=first)
            for kind in extra:
                counter = _create(pieces, piece, kind, counter)
    for piece in sources:
        for kind in sorted(rules.targets(piece, "make")):
            if not any(not p.text and p.kind == kind and p.cell == piece.cell for p in pieces.values()):
                counter = _create(pieces, piece, kind, counter)
    return counter


def _consume(pieces, rules, policy, counter):
    victims = set()
    for occupants in rules.at.values():
        for source in occupants:
            for target in occupants:
                if source.id == target.id:
                    continue
                same = rules.layer(source) == rules.layer(target)
                if same and rules.has(source, "sink"):
                    victims.update((source.id, target.id))
                if same and rules.has(source, "defeat") and rules.has(target, "you"):
                    victims.add(target.id)
                if (same or policy["heat_cross"]) and rules.has(source, "hot") and rules.has(target, "melt"):
                    victims.add(target.id)
                if same and rules.has(source, "open") and rules.has(target, "shut"):
                    victims.update((source.id, target.id))
    removed = [pieces.pop(uid) for uid in sorted(victims)]
    for piece in removed:
        for kind in sorted(rules.targets(piece, "has")):
            counter = _create(pieces, piece, kind, counter)
    return counter


def transition(level, board, action, variant, disabled=(), *, permissive=False):
    if board.phase != "playing":
        return board
    policy = s.SEASON[variant] if level.ruleset == "season" else s.CLASSIC
    if permissive and level.ruleset == "season":
        policy = {**policy, "gate_chain": True, "stack_swap": True}
    pieces = {piece.id: piece for piece in board.pieces}
    _motion(level, pieces, Rules(board.pieces, disabled), action, policy)
    _teleport(pieces, Rules(tuple(pieces.values()), disabled), policy)
    counter = board.counter
    rules = Rules(tuple(pieces.values()), disabled)
    if policy["hazards_first"]:
        eligible = set(pieces)
        counter = _consume(pieces, rules, policy, counter)
        counter = _produce(pieces, Rules(tuple(pieces.values()), disabled), policy, counter, eligible)
    else:
        counter = _produce(pieces, rules, policy, counter)
        counter = _consume(pieces, Rules(tuple(pieces.values()), disabled), policy, counter)
    final = tuple(sorted(pieces.values()))
    rules = Rules(final, disabled)
    players = [piece for piece in final if rules.has(piece, "you")]
    won = any(rules.has(other, "win") and rules.layer(piece) == rules.layer(other)
              for piece in players for other in rules.at[piece.cell])
    phase = "won" if won else ("playing" if players else "stalled")
    return Board(final, phase, counter)


def projection(state, *, keep_facing=True, move_ids=None):
    fields = ("id", "kind", "isText", "row", "col", "dir", "z")
    entities = [dict((k, piece[k]) for k in fields) for piece in state["entities"]]
    for piece in entities:
        if not keep_facing or (move_ids is not None and piece["id"] not in move_ids):
            piece["dir"] = "right"
    return dict(entities=sorted(entities, key=lambda piece: piece["id"]),
                **{key: state[key] for key in ("levelId", "phase", "ruleset", "stepCount", "undoDepth")})


def state_hash(state, *, keep_facing=True, move_ids=None):
    data = json.dumps(projection(state, keep_facing=keep_facing, move_ids=move_ids),
                      sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(data.encode()).hexdigest()


def state(level, board, history=(), *, include_move_ids=False):
    rules = Rules(board.pieces)
    result = dict(levelId=level.id, phase=board.phase, ruleset=level.ruleset, rows=9, cols=11,
                  stepCount=len(history), undoDepth=len(history),
                  entities=[p.json(rules.layer(p)) for p in board.pieces],
                  activeRules=[law.json() for law in rules.laws])
    if include_move_ids:
        result["moveIds"] = [piece.id for piece in board.pieces if rules.has(piece, "move")]
    return result


def replay(raw, actions, variant, *, include_move_ids=False):
    level = parse_level(raw)
    initial = board = Board(level.pieces)
    history = []
    frames = []
    for action in actions:
        if action == "undo":
            if history:
                board = history.pop()
        elif action == "restart":
            board = initial
            history.clear()
        elif action in (*s.DIRECTIONS, "wait"):
            if board.phase == "playing":
                history.append(board)
                board = transition(level, board, action, variant)
        else:
            raise ValueError("Unknown action")
        frames.append(state(level, board, history, include_move_ids=include_move_ids))
    return frames
