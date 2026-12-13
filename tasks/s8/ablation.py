"""Host-only paired replays of the public v8 reference, with no adaptive repairs."""

import json
from collections import Counter, defaultdict

from .controls import navigate
from .engine import Sea
from .grade import evaluate
from .orders import PROTOCOL, TOTAL, prompt


def family(operation):
    if operation in {"commission", "attend", "lodge", "attach"}:
        return "custody"
    if operation == "redeem":
        return operation
    if operation in {"bookslot", "bookreturn", "tender", "route"}:
        return "commerce"
    return "navigation"


def reference_plan():
    game = Sea()
    plan = defaultdict(list)

    def watches():
        for t in range(1, TOTAL + 1):
            game.start(t)
            yield t, prompt(t)

    def record(args):
        result = game.tool("act", {"operations": [args]})
        if "error" in result:
            raise ValueError((game.turn, args, result))
        plan[game.turn].append(args)
        return result["receipts"][0]

    navigate(watches(), game.look, record)
    return dict(plan)


def replay(plan, omit=None, watch=None, *, first_only=False):
    """Drop a family globally or for one watch. Submit all surviving calls unchanged."""
    if omit not in (None, "navigation", "custody", "redeem"):
        raise ValueError("Unknown control")
    game = Sea()
    dropped = 0
    rejected = Counter()
    for t in range(1, TOTAL + 1):
        game.start(t)
        for args in plan.get(t, ()):
            if (watch is None or t == watch) and family(args[0]) == omit and not (first_only and dropped):
                dropped += 1
                continue
            if "error" in game.tool("act", {"operations": [args]}):
                rejected[t, args[0]] += 1
    if omit and not dropped:
        raise ValueError("Empty intervention")
    result = evaluate(game)
    lost_units = {
        group: sum(item["max"] - item["points"] for item in rows)
        for group, rows in result["items"].items()
        if any(item["max"] != item["points"] for item in rows)
    }
    warehouse = result["items"]["warehouse"]
    return dict(
        score=result["score"],
        checks=result["checks"],
        lost_units=lost_units,
        accepted=sum(row["evidence"]["fully_accepted"] for row in warehouse),
        dropped=dropped,
        rejected=[dict(watch=t, operation=op, count=n) for (t, op), n in sorted(rejected.items())],
    )


def audit():
    plan = reference_plan()
    controls = {}
    for group in ("navigation", "custody", "redeem"):
        controls[group] = dict(
            all=replay(plan, group),
            by_watch={
                t: replay(plan, group, t)
                for t, calls in plan.items()
                if any(family(call[0]) == group for call in calls)
            },
        )
    return dict(protocol=PROTOCOL, reference=replay(plan), one_box=replay(plan, "redeem", 65, first_only=True),
                controls=controls)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
