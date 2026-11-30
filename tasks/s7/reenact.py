"""Follow published source edges in a counterfactual reconstruction at the inquest."""

import ast
import hashlib
import operator
import re

OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Add: operator.add,
    ast.Sub: operator.sub,
}


def expression(db, world, text):
    """Interpret only the supported portion of the game's condition language."""

    def value(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name) and node.id in ("true", "false"):
            return node.id == "true"
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "Variable"
        ):
            key = value(node.slice)
            if key in world["flags"]:
                return world["flags"][key]
            row = db.execute(
                "SELECT initialvalue FROM variables WHERE name=?", (key,)
            ).fetchone()
            if not row:
                raise ValueError
            if row[0] in ("True", "False"):
                return row[0] == "True"
            try:
                return float(row[0])
            except (ValueError, TypeError):
                return row[0]
        if isinstance(node, ast.BoolOp):
            parts = (value(v) for v in node.values)
            return all(parts) if isinstance(node.op, ast.And) else any(parts)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not value(node.operand)
        if (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and type(node.ops[0]) in OPS
        ):
            return OPS[type(node.ops[0])](value(node.left), value(node.comparators[0]))
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            args = [value(a) for a in node.args]
            if name == "IsKimHere" and not args:
                return True
            if name == "IsCunoInParty" and not args:
                return False
            if name == "CheckItem" and len(args) == 1:
                return args[0] in world["items"]
            if name == "IsTaskActive" and len(args) == 1:
                return args[0] in world["tasks"]
        raise ValueError

    return value(ast.parse(text.strip(), mode="eval").body)


def enabled(db, w, condition):
    if not condition:
        return True
    try:
        return bool(expression(db, w, condition))
    except (TypeError, ValueError, SyntaxError):
        return False


def start(db, state, volume, args, field=False):
    scene = args.get("conversation")
    entry = args.get("entry", 0)
    if type(scene) is not int or type(entry) is not int:
        raise ValueError("Choose a released conversation and a numeric entry")
    row = db.execute(
        """SELECT 1 FROM dentries d JOIN shelves s ON d.conversationid=s.id
        WHERE d.conversationid=? AND d.id=? AND s.volume<=?""",
        (scene, entry, 5 if field else volume),
    ).fetchone()
    if not row:
        raise ValueError("Unavailable reconstruction")
    state["reenactment"] = {
        "scene": scene,
        "entry": entry,
        "items": ["fractured_bullet"] if "bag" in state["found"] else [],
        "field_scene": scene if field else None,
        "tasks": [],
        "flags": {},
        "rolls": 0,
        "visited": [],
    }
    return advance(db, state["reenactment"], volume, scene, entry)


def choices(db, w, volume):
    rows = db.execute(
        """SELECT DISTINCT d.conversationid,d.id,a.name,d.dialoguetext,d.conditionstring
        FROM edges l JOIN dentries d ON d.conversationid=l.destinationconversationid AND d.id=l.destinationdialogueid
        JOIN shelves s ON s.id=d.conversationid LEFT JOIN actors a ON a.id=d.actor
        WHERE l.originconversationid=? AND l.origindialogueid=? AND s.volume<=? AND (? IS NULL OR d.conversationid=?)
        ORDER BY d.conversationid,d.id""",
        (
            w["scene"],
            w["entry"],
            5 if w["field_scene"] is not None else volume,
            w["field_scene"],
            w["field_scene"],
        ),
    )
    return [(c, i, a, t) for c, i, a, t, condition in rows if enabled(db, w, condition)]


def effects(db, w, c, i, script):
    addr = f"{c}.{i}"
    first = addr not in w["visited"]
    if first:
        w["visited"].append(addr)
    for call in script.split(";"):
        call = call.partition("--")[0].strip()
        m = re.fullmatch(r'SetVariableValue\("([^"]+)",\s*(.+)\)', call)
        if m:
            expr = m[2].replace("once(1)", "1" if first else "0")
            try:
                w["flags"][m[1]] = expression(db, w, expr)
            except (ValueError, TypeError, SyntaxError):
                pass
        m = re.fullmatch(
            r'(GainItem|LoseItem|GainTask|FinishTask|CancelTask|XP\w+SetBool)\("([^"]+)"\)',
            call,
        )
        if m:
            op, key = m.groups()
            if op in ("GainItem", "GainTask"):
                bucket = w["items" if op == "GainItem" else "tasks"]
                if key not in bucket:
                    bucket.append(key)
            elif op == "LoseItem":
                if key in w["items"]:
                    w["items"].remove(key)
            elif op in ("FinishTask", "CancelTask"):
                w["tasks"] = [
                    t
                    for t in w["tasks"]
                    if t != key.removesuffix("_done").removesuffix("_cancelled")
                ]
            if op not in ("GainItem", "LoseItem"):
                w["flags"][key] = True


def advance(db, w, volume, c, i):
    lines = []
    visited = set()
    while (c, i) not in visited and len(visited) < 80:
        visited.add((c, i))
        w.update(scene=c, entry=i)
        speaker, text, script = db.execute(
            """SELECT a.name,d.dialoguetext,d.userscript FROM dentries d
            LEFT JOIN actors a ON a.id=d.actor WHERE d.conversationid=? AND d.id=?""",
            (c, i),
        ).fetchone()
        for cond, alt in db.execute(
            "SELECT condition,alternateline FROM variants WHERE conversationid=? AND dialogueid=?",
            (c, i),
        ):
            if cond and enabled(db, w, cond):
                text = alt
                break
        if text and text != "0":
            lines.append({"speaker": speaker, "text": text})
        effects(db, w, c, i, script)
        check = db.execute(
            "SELECT difficulty,flagname FROM checks WHERE conversationid=? AND dialogueid=?",
            (c, i),
        ).fetchone()
        if check:
            difficulty, key = check
            roll = hashlib.sha256(f"17217/{c}/{i}/{w['rolls']}".encode()).digest()
            w["rolls"] += 1
            w["flags"][key] = 2 + roll[0] % 6 + roll[1] % 6 + 3 >= difficulty
        options = choices(db, w, volume)
        if len(options) != 1 or options[0][2] == "You":
            break
        c, i, _, _ = options[0]
    return {"lines": lines, "reconstruction_at": [w["scene"], w["entry"]]}
