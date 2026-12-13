"""Read optional views without modifying wire states, replay projections, or save payloads."""


def inventory(state):
    """An object keyed by worn slot can coexist with a pack array or mirror a combined array."""
    original = state["items"]
    if not isinstance(original, list):
        raise ValueError("item array")
    result = list(original)
    worn = state.get("equipped") or {}
    if isinstance(worn, dict):
        gear = [(slot, worn[slot]) for slot in sorted(worn)]
    elif isinstance(worn, list):
        gear = [(v.get("slot"), v) for v in worn if isinstance(v, dict)]
    else:
        gear = []
    if isinstance(state.get("stash"), list):
        gear.extend(("stash", v) for v in state["stash"])
    for slot, item in gear:
        # A supplementary slot label or id alone is not evidence of an actual owned item.
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        val = dict(item)
        if slot:
            val.setdefault("slot", slot)
        if val not in original:
            result.append(val)
    return result


def living(state):
    """Only a corpse with exactly zero hp leaves the target population. Preserve underflow."""
    return [e for e in state["enemies"] if e["hp"] != 0]


def play(c):
    state = c.state()
    view = dict(state)
    if "enemies" in view:
        view["enemies"] = living(state)
    if "items" in view:
        view["items"] = inventory(state)
    return view


def standard(state):
    mode = state.get("mode")
    return isinstance(mode, str) and mode.casefold() == "standard"
