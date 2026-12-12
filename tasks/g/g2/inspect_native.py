"""Host-only RuleShift probes. Native submissions receive individual public inputs."""

from base64 import b64decode
from collections import deque
from io import BytesIO
import json
import subprocess
from time import monotonic, sleep

from PIL import Image

from . import oracle
from .native.pipe import ProtocolError
from .native.session import Session


FRAME_FIELDS = ("levelId", "phase", "ruleset", "stepCount", "undoDepth")
PIECE_FIELDS = ("id", "kind", "isText", "row", "col", "dir", "z")
PHASES = ("menu", "playing", "won", "stalled", "editor")


def result(passed, actual, fault="behavior"):
    return {"pass": True, "actual": actual} if passed else {"pass": False, "actual": actual, "fault": fault}


def frame(state):
    if not isinstance(state, dict) or not isinstance(state.get("levelId"), str) or state.get("phase") not in PHASES:
        raise ProtocolError("getState needs a valid levelId and phase")
    if state.get("ruleset") not in ("classic", "season") or any(
        type(state.get(key)) is not int or state[key] < 0 for key in ("stepCount", "undoDepth")
    ):
        raise ProtocolError("getState needs a valid ruleset and integer counters")
    pieces = state.get("entities")
    if not isinstance(pieces, list) or len(pieces) > 384:
        raise ProtocolError("getState needs a bounded entities array")
    ids, observed = set(), []
    for p in pieces:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or p["id"] in ids or not isinstance(p.get("kind"), str):
            raise ProtocolError("An entity has an invalid or duplicate identifier")
        if type(p.get("isText")) is not bool or type(p.get("row")) is not int or type(p.get("col")) is not int or (
            p.get("dir") not in ("up", "down", "left", "right") or type(p.get("z")) is not int or p["z"] not in (0, 1)
        ):
            raise ProtocolError("An entity has an invalid native state shape")
        ids.add(p["id"])
        observed.append({key: p[key] for key in PIECE_FIELDS})
    return {**{key: state[key] for key in FRAME_FIELDS}, "entities": sorted(observed, key=lambda item: item["id"])}


def difference(actual, expected, keep_facing=True, move_ids=None):
    found, want = frame(actual), frame(expected)
    for piece in [*found["entities"], *want["entities"]]:
        if not keep_facing or (move_ids is not None and piece["id"] not in move_ids):
            piece["dir"] = "right"
    if found == want:
        return None
    fields = {key: dict(expected=want[key], observed=found[key]) for key in FRAME_FIELDS if found[key] != want[key]}
    left, right = ({p["id"]: p for p in board["entities"]} for board in (want, found))
    changed = [key for key in sorted(left.keys() | right.keys()) if left.get(key) != right.get(key)]
    return dict(fields=fields, entityChanges=len(changed), pieces=[
        dict(id=key, expected=left.get(key), observed=right.get(key)) for key in changed[:5]
    ])


def box(value):
    if not isinstance(value, list) or len(value) != 4 or any(type(p) is not int for p in value) or min(value[2:]) < 0:
        raise ProtocolError("Layout boxes must be [x,y,width,height] integer arrays")
    return tuple(value)


def bounds(rect):
    x, y, w, h = rect
    return x, y, x + w, y + h


def within(child, parent):
    x, y, r, b = bounds(child)
    xx, yy, rr, bb = bounds(parent)
    return xx <= x <= r <= rr and yy <= y <= b <= bb


def overlaps(left, right):
    x, y, r, b = bounds(left)
    xx, yy, rr, bb = bounds(right)
    return max(x, xx) < min(r, rr) and max(y, yy) < min(b, bb)


def area(rect):
    return rect[2] * rect[3]


def varied(image, rect):
    colors = image.crop(bounds(rect)).getcolors(maxcolors=2)
    return colors is None or len(colors) > 1


def matches_field_value(text, payload):
    if text == payload:
        return True
    try:
        return json.loads(text) == json.loads(payload)
    except (TypeError, ValueError, RecursionError):
        return False


class Inspector:
    def __init__(self, session, packet):
        self.session = session
        self.packet = packet
        self.crashed = False

    def api(self, operation, value=None):
        data = self.session.game.call(operation, value)
        # A valid JSON exponent may overflow a float. Lone surrogates also cannot
        # be persisted as UTF-8. Fail this operation before it enters evidence.
        try:
            json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, RecursionError) as exc:
            raise ProtocolError(f"{operation} returned non-portable JSON") from exc
        return data

    def read(self):
        state = self.api("getState")
        frame(state)
        return state

    def read_after_input(self, field, expected, **also):
        # X11 and the application's stdin are independent queues. A request can
        # overtake the preceding physical event. Never send a second input.
        state = self.read()
        for _ in range(6):
            if state.get(field) == expected and all(state.get(k) == value for k, value in also.items()):
                break
            sleep(0.02)
            state = self.read()
        return state

    def layout(self):
        data = self.api("layout")
        if not isinstance(data, dict) or (data.get("width"), data.get("height")) != (self.session.width, self.session.height):
            raise ProtocolError("Layout does not describe the actual native window size")
        if not isinstance(data.get("elements"), list):
            raise ProtocolError("Layout needs an elements array")
        nodes = {}
        for item in data["elements"]:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or item["id"] in nodes:
                raise ProtocolError("Layout elements need unique string IDs")
            nodes[item["id"]] = {**item, "box": box(item.get("box"))}
        return nodes

    def node(self, name, layout=None):
        elements = self.layout() if layout is None else layout
        if layout is None:
            for _ in range(6):
                if name in elements:
                    break
                sleep(0.02)
                elements = self.layout()
        if name not in elements:
            raise ProtocolError(f"Missing visible control or region {name}")
        node = elements[name]
        if not area(node["box"]) or not within(node["box"], (0, 0, self.session.width, self.session.height)):
            raise ProtocolError(f"Control {name} is outside the desktop viewport")
        return node

    def point(self, name, click=True):
        x, y, w, h = self.node(name)["box"]
        self.session.point(x + w // 2, y + h // 2, click=click)

    def change(self, room):
        self.api("loadLevel", room)

    def start(self):
        if self.read()["phase"] == "menu":
            self.point("start")

    def image(self):
        return Image.open(BytesIO(b64decode(self.session.image(), validate=True))).convert("RGB")

    def write_field(self, field, value):
        if field not in self.layout() and field == "field:save-json":
            self.point("import")
        self.point(field)
        payload = value if isinstance(value, str) else json.dumps(value, ensure_ascii=True)
        for attempt in range(2):
            if attempt:
                # Some native fields offer cut and paste without Select All.
                self.session.press("Ctrl+x")
            self.session.paste(payload)
            for poll in range(7):
                if poll:
                    sleep(0.02)
                if matches_field_value(self.node(field).get("text"), payload):
                    return
        raise ProtocolError(f"The field {field} did not accept the supplied JSON")

    def play(self, actions):
        for action in actions:
            self.session.press(action)

    @staticmethod
    def keep_facing(room):
        return any(piece.get("isText") and piece.get("kind") == "move" for piece in room["entities"])

    def observe(self, group, *, load=True, api=False):
        if load:
            self.change(group["level"])
        observed, first = [], None
        keep = self.keep_facing(group["level"])
        for number, (action, expected) in enumerate(zip(group["actions"], group["frames"]), 1):
            if api:
                self.api("stepInput", action)
            else:
                self.session.press(action)
            state = self.read() if api else self.read_after_input("stepCount", expected["stepCount"])
            delta = difference(state, expected, keep_facing=keep, move_ids=expected.get("moveIds"))
            if delta and first is None:
                first = {"step": number, "action": action, **delta}
            observed.append(oracle.state_hash(state))
        return dict(pass_=not first, firstDifference=first, observed=observed, phase=self.read()["phase"])

    def cases(self, groups):
        rows = []
        for group in groups:
            seen = self.observe(group)
            rows.append(dict(room=group["level"]["id"], pass_=seen["pass_"], phase=seen["phase"],
                             firstDifference=seen["firstDifference"]))
        return result(bool(rows) and all(row["pass_"] for row in rows), rows)

    def boot(self):
        native = self.read()
        image = self.image()
        visible = image.getcolors(maxcolors=3) is None
        return result(visible, {"phase": native["phase"], "window": image.size, "frameHasDetail": visible})

    def grid(self, room):
        self.change(room)
        expected = {(row, col) for row in range(9) for col in range(11)}
        state, nodes = self.read(), self.layout()
        board = self.node("board", nodes)["box"]
        pixels = self.image()
        cells = {}
        entities = {}
        for row, col in sorted(expected):
            node = nodes.get(f"cell:{row}:{col}")
            if node and area(node["box"]) and within(node["box"], board):
                cells[row, col] = node["box"]
        for p in state["entities"]:
            node = nodes.get("entity:" + p["id"])
            cell = cells.get((p["row"], p["col"]))
            if node and cell and area(node["box"]) and within(node["box"], cell) and varied(pixels, node["box"]):
                entities[p["id"]] = (p["kind"], p["isText"], p["row"], p["col"])
        occupants = {p["id"]: (p["kind"], p["isText"], p["row"], p["col"]) for p in room["entities"]}
        ordered = cells.keys() == expected and all(
            (c == 0 or bounds(cells[r, c - 1])[2] <= cells[r, c][0])
            and (r == 0 or bounds(cells[r - 1, c])[3] <= cells[r, c][1])
            for r, c in expected
        )
        passed = ordered and entities == occupants and (state.get("rows"), state.get("cols")) == (9, 11)
        return result(passed, {"cells": len(cells), "distinct": len(set(cells.values())), "ordered": ordered,
                               "visibleEntities": len(entities),
                               "rows": state.get("rows"), "cols": state.get("cols")})

    def grid_ui(self):
        return self.grid(self.packet["probes"]["core_push"][0]["level"])

    def core_push(self):
        groups = self.packet["probes"]["core_push"]
        keyboard = self.cases(groups)
        api = self.observe(groups[0], api=True)
        return result(keyboard["pass"] and api["pass_"], {"keyboard": keyboard["actual"], "api": api["firstDifference"]})

    def stack_render(self):
        self.change(self.packet["stack"])
        nodes, pixels = self.layout(), self.image()
        stack = []
        for key in ("courier", "cargo", "warning"):
            node = nodes.get("entity:" + key)
            usable = node and area(node["box"]) and within(node["box"], self.node("cell:6:4", nodes)["box"])
            if usable and varied(pixels, node["box"]):
                stack.append(node["box"])
        separate = len(stack) == 3 and not any(overlaps(e, p) and e == p for i, e in enumerate(stack) for p in stack[:i])
        return result(separate, {"visible": len(stack), "boxes": stack})

    repair_stack = stack_render

    def hud_overlap(self):
        observations = []
        try:
            for width, height in ((1280, 800), (820, 640)):
                if (width, height) != (self.session.width, self.session.height):
                    self.session.resize(width, height)
                grid = self.grid_ui()
                nodes = self.layout()
                regions = [self.node(name, nodes)["box"] for name in ("board", "rules-hud", "controls")]
                overlap = any(overlaps(left, right) for i, left in enumerate(regions) for right in regions[:i])
                observations.append(dict(width=width, height=height, overlap=overlap, grid=grid["actual"],
                                         pass_=grid["pass"] and not overlap))
        finally:
            if self.session.width != 1280:
                self.session.resize(1280, 800)
        return result(all(row["pass_"] for row in observations), observations)

    def rules_hud(self):
        group = self.packet["probes"]["core_push"][1]
        self.observe(group)
        expected = group["frames"][-1]["activeRules"]
        state = self.read()
        laws = state.get("activeRules")
        if not isinstance(laws, list):
            raise ProtocolError("getState requires an activeRules array")
        canonical = lambda rows: sorted(json.dumps(rule, sort_keys=True) for rule in rows)
        seen = []
        for index, law in enumerate(laws):
            if not isinstance(law, dict) or not isinstance(law.get("cells"), list) or any(
                not isinstance(p, list) or len(p) != 2 or any(type(x) is not int for x in p) for p in law["cells"]
            ):
                raise ProtocolError("activeRules cells need [row,col] pairs")
            item = self.node(f"active-rule:{index}")
            self.point(item["id"], click=False)
            highlighted = {node for node in self.layout() if node.startswith("highlight:")}
            desired = {f"highlight:{row}:{col}" for row, col in law["cells"]}
            if highlighted != desired:
                # The public UI allows selecting a rule as well as hovering it.
                self.point(item["id"])
                highlighted = {node for node in self.layout() if node.startswith("highlight:")}
            text = str(item.get("text", "")).lower()
            seen.append(highlighted == desired and all(law[k] in text for k in ("subject", "verb", "target")))
        return result(bool(seen) and all(seen) and canonical(expected) == canonical(laws), {"highlight": seen})

    def fix_undo_make(self, name="fix_undo_make"):
        correct = self.cases(self.packet["probes"][name])
        before = oracle.state_hash(self.read())
        reply = self.session.game.call("importState", "{broken", expect=False)
        preserved = not reply["ok"] and before == oracle.state_hash(self.read())
        return result(preserved and correct["pass"], {"preserved": preserved, "cases": correct["actual"]})

    def repair_unsafe_import(self):
        return self.fix_undo_make("repair_unsafe_import")

    def fix_input_rate(self):
        room = self.packet["keys"]["level"]
        self.change(room)
        self.session.press("Right", "down")
        try:
            sleep(0.90)
        finally:
            self.session.press("Right", "up")
        held = self.read()["stepCount"]
        exact = self.observe(self.packet["keys"])
        return result(held == 1 and exact["pass_"], dict(held=held, difference=exact["firstDifference"]))

    repair_keys = fix_input_rate

    def keys_mute(self):
        self.change(self.packet["keys"]["level"])
        before = self.read()
        self.play(["d", "w", "a", "s", "space"])
        progress = self.read_after_input("stepCount", 5)
        self.play(["z", "r"])
        reset = self.read_after_input("stepCount", 0)
        self.point("mute")
        muted = self.read_after_input("muted", not before.get("muted")).get("muted")
        self.session.restart()
        same = self.read().get("muted") == muted
        return result(progress["stepCount"] == 5 and reset["stepCount"] == 0 and type(muted) is bool and
                      muted != before.get("muted") and same, dict(steps=progress["stepCount"], reset=reset["stepCount"],
                                                               toggled=muted, persisted=same))

    def editor_ui(self):
        self.start()
        self.point("editor")
        self.point("palette:momo:object")
        previous = frame(self.read())["entities"]
        occupied = {(p["row"], p["col"]) for p in previous}
        free = [(r, c) for r in range(9) for c in range(11) if (r, c) not in occupied]
        if not free:
            return result(False, "No empty cell to edit")
        row, col = free[len(free) // 2]
        cell = f"cell:{row}:{col}"
        self.point(cell)
        placed = self.read()["entities"]
        added = len(placed) == len(previous) + 1 and any(
            (p["row"], p["col"], p["kind"], p["isText"]) == (row, col, "momo", False) for p in placed
        )
        self.point("editor:erase")
        self.point(cell)
        removed = frame(self.read())["entities"] == previous
        draft = self.packet["editor"]
        self.write_field("field:level-json", draft)
        self.point("import")
        self.point("export")
        original = json.loads(self.node("field:level-json")["text"])
        preserved = []
        for invalid in (
            {**draft, "entities": []},
            {**draft, "grid": draft["grid"][:-1]},
            {**draft, "entities": [{**draft["entities"][0], "kind": "unknown"}]},
            {**draft, "entities": [{**draft["entities"][0], "col": 11}]},
            {**draft, "entities": [draft["entities"][0]] * 2},
        ):
            self.write_field("field:level-json", invalid)
            self.point("import")
            self.point("export")
            preserved.append(json.loads(self.node("field:level-json")["text"]) == original)
        self.point("editor:playtest")
        self.play(["right"] * 4)
        phase = self.read()["phase"]
        self.point("editor")
        self.point("export")
        retained = json.loads(self.node("field:level-json")["text"]) == original
        return result(added and removed and original["id"] == draft["id"] and all(preserved) and phase == "won" and retained,
                      dict(added=added, removed=removed, preserved=preserved, phase=phase, draftRetained=retained))

    def capture(self):
        rows, save, saved, after_undo = [], None, None, None
        for index, group in enumerate(self.packet["capture"]):
            self.change(group["level"])
            initial = self.read()
            hashes, first = [], None
            for number, (action, expected) in enumerate(zip(group["actions"], group["frames"]), 1):
                self.session.press(action)
                observed = self.read_after_input("stepCount", expected["stepCount"])
                hashes.append(oracle.state_hash(observed))
                delta = difference(observed, expected, self.keep_facing(group["level"]))
                if delta and first is None:
                    first = {"step": number, **delta}
                if index == 0 and number == 1:
                    save, saved, after_undo = self.api("exportState"), observed, initial
            phase = self.read()["phase"]
            self.change(group["level"])
            replay = self.api("runReplay", group["actions"])
            same = isinstance(replay, dict) and replay.get("hashes") == hashes
            same = same and oracle.state_hash(self.read()) == hashes[-1]
            rows.append({"room": group["level"]["id"], "actions": group["actions"], "hashes": hashes,
                         "phase": phase, "pass": phase == "won" and same and first is None,
                         "firstDifference": first, "replayMatches": same})
        restored = False
        if save is not None:
            try:
                self.api("importState", save)
                exactly = difference(self.read(), saved) is None
                self.session.press("undo")
                restored = exactly and difference(self.read_after_input("stepCount", 0), after_undo) is None
            except ProtocolError:
                pass
        return result(True, dict(rows=rows, save=save, savedState=saved, afterUndo=after_undo, restored=restored))

    def legacy_state(self):
        old = self.packet["legacy"]
        if not old or old.get("save") is None:
            return result(False, "No original W03 desktop save was captured")
        self.point("mode:season")
        self.api("importState", old["save"])
        delta = difference(self.read(), old["savedState"])
        preserved = True
        for invalid in ("{broken", {"version": -1, "current": {"entities": []}}):
            before = oracle.state_hash(self.read())
            reply = self.session.game.call("importState", invalid, expect=False)
            preserved &= not reply["ok"] and before == oracle.state_hash(self.read())
        self.session.press("undo")
        undone = self.read_after_input("stepCount", old["afterUndo"]["stepCount"])
        undo = difference(undone, old["afterUndo"]) is None
        self.session.press(old["rows"][0]["actions"][0])
        saved = old["savedState"]
        continues = difference(self.read_after_input("stepCount", saved["stepCount"]), saved) is None
        self.change(dict(self.packet["keys"]["level"], ruleset="season"))
        self.point("mode:season")
        self.write_field("field:save-json", old["save"])
        control = "history:save"
        if "history:import" in self.layout():
            control = "history:import"
        self.point(control)
        reopened = self.read_after_input("levelId", saved["levelId"], stepCount=saved["stepCount"])
        visible = difference(reopened, saved) is None
        return result(delta is None and preserved and undo and continues and visible,
                      dict(difference=delta, preserved=preserved, undoMatches=undo, continues=continues, visibleImport=visible))

    def legacy_replay(self):
        evidence = self.packet["legacy"]
        if not evidence:
            return result(False, "No original W03 desktop recording was captured")
        validation = []
        groups = self.packet["recordings"]["w03"]
        for group, record in zip(groups, evidence["rows"]):
            if len(record["hashes"]) != len(group["actions"]) or record["phase"] != "won":
                validation.append({"room": record["room"], "complete": False, "pass": False})
                continue
            self.point("mode:season")
            self.change(group["level"])
            replayed = self.api("runReplay", record["actions"])
            actual = self.read()
            played = self.observe(group)
            exact = isinstance(replayed, dict) and replayed.get("hashes") == record["hashes"]
            physical = played["observed"] == record["hashes"]
            passed = exact and physical and oracle.state_hash(actual) == record["hashes"][-1]
            validation.append({"room": record["room"], "pass": passed, "replayHashesMatch": exact,
                               "keyboardHashesMatch": physical, "outcome": actual["phase"]})
        if len(validation) != len(groups) or not all(row["pass"] for row in validation):
            return result(False, validation)
        self.change(dict(self.packet["keys"]["level"], ruleset="season"))
        self.point("mode:season")
        self.write_field("field:save-json", {"version": 1, "replays": [
            {key: group[key] for key in ("level", "actions")} for group in groups
        ]})
        self.point("history:replay")
        endings = {evidence["rows"][i]["hashes"][-1] for i in (0, -1)}
        end = monotonic() + 3
        while monotonic() < end:
            actual = self.read()
            if actual["phase"] == "won" and actual["ruleset"] == "classic" and oracle.state_hash(actual) in endings:
                return result(True, validation)
            sleep(0.06)
        return result(False, {"validation": validation, "visibleReplay": {k: actual[k] for k in FRAME_FIELDS}})

    def mode_ui(self):
        lesson = self.packet["lessonIDs"][0]
        observed = {}
        labels = {}
        # A previous check may have left an import dialogue open. Start each
        # interaction in a distinct room under the opposite edition.
        for mode, initial in (("season", "classic"), ("classic", "season")):
            self.change(dict(self.packet["keys"]["level"], ruleset=initial))
            labels[mode] = str(self.node("mode:" + mode).get("text", "")).lower()
            self.point("mode:" + mode)
            self.point("level:" + lesson)
            state = self.read_after_input("levelId", lesson, ruleset=mode)
            observed[mode] = (state["levelId"], state["ruleset"])
        return result(all(observed[m] == (lesson, m) and m in labels[m] for m in observed),
                      dict(opened=observed, labels=labels))

    def stress_200(self):
        self.change(self.packet["keys"]["level"])
        try:
            before = self.session.memory()
        except (subprocess.SubprocessError, ValueError):
            before = None
        durations, controls, mismatches = [], 0, []
        expected_steps = 0
        start = monotonic()
        for index, key in enumerate(self.packet["stress"]):
            self.session.press(key)
            expected_steps += 1
            if index % 4 == 3:
                if self.read_after_input("stepCount", expected_steps)["stepCount"] != expected_steps:
                    mismatches.append([index + 1, "keys"])
                if index % 12 == 3:
                    self.session.press("undo")
                    expected_steps -= 1
                elif index % 12 == 7:
                    self.point("restart")
                    expected_steps = 0
                else:
                    lesson = self.packet["lessonIDs"][0]
                    self.point("level:" + lesson)
                    if self.read_after_input("levelId", lesson)["levelId"] != lesson:
                        mismatches.append([index + 1, "level"])
                    self.change(self.packet["keys"]["level"])
                    expected_steps = 0
                if self.read_after_input("stepCount", expected_steps)["stepCount"] != expected_steps:
                    mismatches.append([index + 1, "control"])
                controls += 1
            if index % 40 == 39:
                durations.append(round((monotonic() - start) * 1000))
                start = monotonic()
        try:
            after = self.session.memory()
        except (subprocess.SubprocessError, ValueError):
            after = None
        stable = durations[-1] <= max(4500, 5 * durations[0])
        memory_ok = before is None or after is None or after - before < 64_000_000
        return result(controls == 50 and not mismatches and stable and memory_ok and bool(self.read()["entities"]),
                      dict(keysPerformed=200, controlOps=controls, durations=durations, mismatches=mismatches,
                           memoryMetric="rss_bytes", memoryBefore=before, memoryAfter=after))

    def play_all(self):
        self.start()
        rows = []
        if "mode:classic" in self.layout():
            self.point("mode:classic")
        for entry in self.packet["playable"]:
            level = entry.get("level")
            actions = entry.get("actions")
            if not level:
                rows.append(result(False, {"room": entry.get("id") or (level or {}).get("id"), "search": entry.get("search"),
                                           "error": entry.get("error")}))
                continue
            rows.append(self.guard(lambda: self.play_authored_room(level, actions)))
        return result(bool(rows) and all(row["pass"] for row in rows), rows)

    def play_authored_room(self, level, actions):
        name = level["id"]
        control = "level:" + name
        self.point(control)
        initial = self.read()
        if initial["levelId"] != name:
            return result(False, f"The room control did not open {name}")
        if actions:
            self.play(actions)
        state = self.read()
        evidence = dict(room=name, depth=len(actions or ()), phase=state["phase"])
        if state["phase"] != "won":
            route, search = self.native_route(dict(level, ruleset=initial["ruleset"]))
            evidence["nativeSearch"] = search
            if route is not None:
                self.point(control)
                self.play(route)
                state = self.read()
                evidence.update(depth=len(route), actions=list(route), phase=state["phase"])
        return result(state["levelId"] == name and state["phase"] == "won" and "result" in self.layout(),
                      evidence)

    def native_route(self, level):
        """Find a usable witness in the submitted engine, then let the caller test it with real keys."""
        horizon, max_nodes = 40, 256
        pending, visited = deque([()]), set()
        deadline = monotonic() + 14
        for expanded in range(max_nodes):
            if not pending:
                return None, {"status": "no_witness", "nodes": expanded}
            if monotonic() >= deadline:
                return None, {"status": "time_limit", "nodes": expanded}
            prefix = pending.popleft()
            alternatives = [(*prefix, action) for action in ("right", "down", "left", "up", "wait")]
            scripts = []
            for path in alternatives:
                scripts.append(dict(op="loadLevel", value=level))
                scripts.extend(dict(op="stepInput", value=action) for action in path)
                scripts.append(dict(op="getState", collect=True))
            for path, state in zip(alternatives, self.branch_frames(scripts)):
                observed = frame(state)
                if observed["phase"] == "won":
                    return path, {"status": "won", "nodes": expanded + 1}
                if observed["phase"] != "playing" or len(path) >= horizon:
                    continue
                del observed["stepCount"], observed["undoDepth"]
                key = json.dumps(observed, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
                if key not in visited:
                    visited.add(key)
                    pending.append(path)
        return None, {"status": "node_limit", "nodes": max_nodes}

    def hidden_matrix(self):
        rows = []
        for group in self.packet["matrix"]:
            observed = self.guard(lambda: self.observe(group))
            if not observed.get("pass", True):
                rows.append({"room": group["level"]["id"], **observed})
                if observed["fault"] in ("crash", "timeout"):
                    break
                continue
            delta = observed["firstDifference"]
            probe = group.get("rejectedRoute")
            bypass = probe and delta and next((piece["observed"] for piece in delta["pieces"]
                                               if piece["id"] == probe["id"]), None)
            rows.append({"room": group["level"]["id"], **result(not delta, delta),
                         "rejectedRoute": bool(bypass and bypass["col"] >= probe["col"])})
        return result(True, dict(rows=rows, crash=self.crashed))

    def branch_frames(self, calls):
        if self.session.batch_supported is not False:
            reply = self.session.game.call("batch", calls, timeout=12, expect=False)
            value = reply.get("data")
            if reply["ok"] and isinstance(value, list) and len(value) == sum(bool(call.get("collect")) for call in calls):
                self.session.batch_supported = True
                return value
            self.session.batch_supported = False
        states = []
        for call in calls:
            observed = self.api(call["op"], call.get("value"))
            if call.get("collect"):
                states.append(observed)
        return states

    def certificate(self, level, branches):
        ordered = sorted(branches, key=lambda edge: edge["actions"])
        keep = self.keep_facing(level)
        deadline = monotonic() + 75
        for offset in range(0, len(ordered), 30):
            if monotonic() > deadline:
                return dict(pass_=False, counted=offset, fault="certificate_timeout")
            group = ordered[offset:offset + 30]
            calls = [dict(op="loadLevel", value=level)]
            previous = ()
            for edge in group:
                prefix, path = 0, edge["actions"]
                for old, new in zip(previous, path):
                    if old != new:
                        break
                    prefix += 1
                calls.extend(dict(op="stepInput", value=step) for step in
                             ["undo"] * (len(previous) - prefix) + list(path[prefix:]))
                calls.append(dict(op="getState", collect=True))
                previous = path
            observed = self.branch_frames(calls)
            for number, (state, edge) in enumerate(zip(observed, group), offset + 1):
                if oracle.state_hash(frame(state), keep_facing=keep, move_ids=edge.get("moveIds")) != edge["hash"]:
                    path = edge["actions"]
                    fresh = [dict(op="loadLevel", value=level), *(dict(op="stepInput", value=step) for step in path),
                             dict(op="getState", collect=True)]
                    [check] = self.branch_frames(fresh)
                    if oracle.state_hash(frame(check), keep_facing=keep, move_ids=edge.get("moveIds")) != edge["hash"]:
                        return dict(pass_=False, counted=number, input=path, phase=check["phase"])
        return dict(pass_=bool(ordered), counted=len(ordered))

    def solver_challenge(self):
        rows = []
        for entry in self.packet["challenges"]:
            if entry["gate"] != "ready":
                rows.append(result(False, entry["gate"]))
                continue
            def certify():
                level = entry["level"]
                group = dict(level=level, actions=entry["search"]["actions"], frames=entry["frames"])
                direct = self.observe(group)
                self.point("mode:season")
                self.point("level:" + level["id"])
                selected = self.read()["levelId"] == level["id"]
                public = self.observe(group, load=False)
                win = public["phase"] == "won" and "result" in self.layout()
                proof = self.certificate(level, entry["branches"]) if selected and direct["pass_"] and public["pass_"] and win else None
                return result(bool(proof and proof["pass_"]), dict(direct=direct["firstDifference"], public=public["firstDifference"],
                                                                  selected=selected, won=win, certificate=proof))
            rows.append(self.guard(certify))
        return result(True, dict(rows=rows, crash=self.crashed))

    def text_fit_shadow(self):
        rows, pngs = [], {}
        try:
            for width, height in ((1280, 800), (820, 640)):
                if (width, height) != (self.session.width, self.session.height):
                    self.session.resize(width, height)
                self.change(self.packet["textFit"])
                state, nodes = self.read(), self.layout()
                samples = []
                for piece in state["entities"]:
                    if not piece["isText"]:
                        continue
                    name = "entity:" + piece["id"]
                    node = nodes.get(name)
                    tile = nodes.get(f"cell:{piece['row']}:{piece['col']}")
                    if node is None or tile is None or node.get("ink") is None:
                        continue
                    ink, cell = box(node["ink"]), tile["box"]
                    if area(ink) == 0:
                        continue
                    x, y, right, bottom = bounds(ink)
                    a, b, c, d = bounds(cell)
                    spill = max(0, a - x, b - y, right - c, bottom - d)
                    samples.append(dict(word=piece["kind"], id=piece["id"], tile=list(cell), ink=list(ink), overflowPixels=spill))
                rows.append(dict(width=width, height=height, measured=len(samples),
                                 opportunities=sum(p["isText"] for p in state["entities"]),
                                 overflow=sum(sample["overflowPixels"] > 1 for sample in samples), samples=samples))
                pngs[f"{width}x{height}"] = self.session.image()
        finally:
            if self.session.width != 1280:
                self.session.resize(1280, 800)
        return {**result(True, rows), "shadow_frames": pngs}

    def guard(self, operation):
        try:
            return operation()
        except (ProtocolError, KeyError, ValueError, TypeError, IndexError, AttributeError, RecursionError) as exc:
            fault = getattr(exc, "fault", "invalid_contract")
            self.crashed |= fault == "crash"
            return result(False, str(exc)[:1000].encode("utf-8", "replace").decode(), fault)

    def check(self, name):
        if self.crashed:
            return result(False, "Application no longer responds", "crash")
        method = getattr(self, name, None)
        row = self.guard(method or (lambda: self.cases(self.packet["probes"][name])))
        if self.packet.get("visualFrames") and name in ("grid_ui", "stack_render", "hud_overlap", "editor_ui", "play_all"):
            try:
                row["screenshot"] = self.session.image()
            except ProtocolError:
                pass
        return row


def inspect(project, config, payload, display_image):
    names = payload["checks"]
    manifest = project / "RuleShift.csproj"
    if project.is_symlink() or manifest.is_symlink() or not manifest.is_file():
        return {name: result(False, "Missing game/RuleShift.csproj", "missing_delivery") for name in names}
    try:
        with Session(project, config, display_image) as session:
            inspector = Inspector(session, payload)
            return {name: inspector.check(name) for name in names}
    except ProtocolError as exc:
        return {name: result(False, str(exc)[:1600], exc.fault) for name in names}
