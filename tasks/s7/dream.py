"""Playback of conversation 8. The four predicate forms below exhaust its guards."""

import re


def enabled(expression, flags):
    if not expression:
        return True
    match = re.fullmatch(
        r'\(?Variable\["([^"]+)"\]\)?(?: (>=|==) (2|true|false))?', expression
    )
    if not match:
        raise ValueError("Unsupported opening condition")
    key, op, expected = match.groups()
    actual = flags.get(key, False)
    if op == ">=":
        return actual >= 2
    if op == "==":
        return actual == (expected == "true")
    return bool(actual)


def choices(db, memory):
    rows = db.execute(
        """SELECT e.id,a.name,e.dialoguetext,e.conditionstring
        FROM dlinks l JOIN dentries e ON e.conversationid=l.destinationconversationid
        AND e.id=l.destinationdialogueid LEFT JOIN actors a ON a.id=e.actor
        WHERE l.originconversationid=8 AND l.origindialogueid=? AND e.conversationid=8
        ORDER BY l.priority,e.id""",
        (memory["node"],),
    )
    return [(i, a, t) for i, a, t, c in rows if enabled(c, memory["flags"])]


def advance(db, memory, target):
    """Traverse housekeeping nodes. Only a player line or a branching response needs input."""
    lines = []
    for _ in range(100):
        speaker, text, script = db.execute(
            """SELECT a.name,e.dialoguetext,e.userscript FROM dentries e
            LEFT JOIN actors a ON a.id=e.actor WHERE e.conversationid=8 AND e.id=?""",
            (target,),
        ).fetchone()
        if text and text != "0":
            lines.append({"speaker": speaker, "text": text})
        memory["node"] = target
        for key in re.findall(r'SetVariableValue\("([^"]+)", true\)', script):
            memory["flags"][key] = True
        if "+once(1)" in script and target not in memory["counted"]:
            key = "whirling.dreamone_apes_counter"
            memory["flags"][key] = memory["flags"].get(key, 0) + 1
            memory["counted"].append(target)
        if target == 74:
            return lines, True
        options = choices(db, memory)
        if len(options) != 1 or options[0][1] == "You":
            return lines, False
        target = options[0][0]
    raise ValueError("Opening traversal did not reach a choice")
