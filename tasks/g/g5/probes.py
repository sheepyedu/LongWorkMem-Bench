"""Physical state transitions against a sealed release, grouped by their first deadline."""

import io
from PIL import Image
import numpy as np
from .observations import play, standard, inventory
from .catalog import FRAMES, CLASSES, SKILLS, ELEMENTS, GEAR, WORDS, AFFIXES, ELITES, RECIPES, MAPS


def op(name, **fields):
    return {"op": name, **fields}


def cast(k, **args):
    return op("cast", skill=k, **args)


def spawn(base=2000, **args):
    return op("spawn", base=base, **args)


def strike(amount=100, el="fire", cost=0):
    return op("impact", element=el, amount=amount, cost=cost)


def wound(n=100, **args):
    return op("receive", amount=n, element="fire", **args)


def bonus(s, k):
    return (s.get("bonus") or {}).get(k, 0)


def frame(cls, key, v):
    return next(n for cutoff, n in reversed(FRAMES[cls][key]) if v >= cutoff)


def find(s, id):
    return next(i for i in inventory(s) if i["id"] == id)


def grid(c, what):
    c.start(stats={"block": 45})
    if what == "run":
        c.act(op("run", dx=1, dy=0))
        s = c.state()
        c.act(op("move", dx=0, dy=0))
        return (s["defense"], s["block"], c.state()["block"]) == (0, 25, 75)
    c.grant("old", x=7, y=2, w=3, h=2)
    item = {"id": "new", "w": 2, "h": 1, "x": 5, "y": 2}
    if what == "edge":
        item.update(x=9)
    if what == "collision":
        item.update(x=6)
    if what in ("dexterity", "strength"):
        item.update(slot="hand", **{what: 51})
    bad = c.rpc("grant_item", reject=True, item=item)
    return bad == (what != "fit") and len(c.state()["items"]) == 1 + int(what == "fit")


def timing(c, cls, key):
    for cutoff, n in FRAMES[cls][key]:
        for value in [cutoff] + ([cutoff - 1] if cutoff else []):
            c.start(cls, stats={key: value})
            if c.state()["frames"][key] != frame(cls, key, value):
                return False
    return True


def interrupt(c, kind):
    c.start(stats={kind: 70})
    c.act(wound(260, roll=0 if kind == "fbr" else 100))
    return c.state()["lock"] == frame("Templar", kind, 70)


def skill(c, i, j):
    cls = CLASSES[i]
    kn = SKILLS[i].split()
    k = kn[j]
    link = kn[j // 3 * 3 + (j + 1) % 3]
    c.start(cls, skills={k: 2, link: 4}, hp=700)
    if k in ("burst", "salvage"):
        c.act(spawn(20), strike())
        c.step(16)
    c.act(spawn(5000))
    before = play(c)
    c.act(cast(k, x=5, y=1) if k == "blink" else cast(k))
    s = play(c)
    p = (44 + j * 4 + 3 * i + 12) * 120 // 100
    if s["mp"] != before["mp"] - 10 or s["lock"] != (
        12 if k in ("cadence", "brace", "fan") else 13
    ):
        return False
    if k in ("raise", "clay", "coil", "relay", "echo"):
        # The orders name the entities as well as the spells. They do not prescribe enum tags.
        kinds = {
            "raise": ("bone", "raise"),
            "clay": ("clay", "guardian"),
            "coil": ("coil", "node"),
            "relay": ("relay",),
            "echo": ("echo", "decoy"),
        }
        return any(m.get("kind") in kinds[k] and m.get("level") == 2 for m in s["minions"])
    if k == "blink":
        return (s["x"], s["y"]) == (5, 1)
    if k == "salvage":
        return s["hp"] == 705 and not s.get("corpses")
    if k == "pulse":
        return s["enemies"][0]["hp"] == 3750
    if k == "burst":
        return s["enemies"][0]["hp"] < 5000 and not s.get("corpses")
    if k in ("orbit", "shards", "sleet", "caldera", "snare"):
        c.step(8)
        return play(c)["enemies"][0]["hp"] < 5000
    if k in ("cadence", "brace", "flare", "arcchain", "lance", "marrow", "fan"):
        return s["enemies"][0]["hp"] == 5000 - p - (2 * (p // 2) if k == "cadence" else 0)
    if k == "rime" and s["enemies"][0].get("slow") == 75:
        return True
    if k in ("frail", "tarnish", "dusk") and s["enemies"][0].get("curse") == k:
        return True
    return (s.get("buffs") or {}).get(k, 0) > 0


def swap(c):
    c.start("Strider")
    c.grant("a", slot="hand", stats={"power": 12})
    c.grant("b", slot="off", stats={"power": 30})
    c.act(cast("haste"))
    c.step(18)
    c.act(cast("fade"))
    s = c.state()
    c.act(op("swap"))
    return "haste" not in s["buffs"] and bonus(s, "power") == 12 and bonus(c.state(), "power") == 30


def loot(c):
    def drops(seed):
        c.start(seed=seed)
        for i in range(12):
            c.act(spawn(10), strike())
            c.step(15)
        return c.state()["loot"]

    a = drops(122)
    if a != drops(122) or a == drops(127):
        return False
    found = set()
    for item in a:
        q = item["quality"]
        if q not in ("magic", "rare"):
            continue
        found.add(q)
        if len(item["affixes"]) != dict(magic=1, rare=3)[q]:
            return False
        bounds = {}
        for name in item["affixes"]:
            spec = next(v for v in AFFIXES if v["name"] == name)
            key = spec["stat"]
            low, high = bounds.get(key, (0, 0))
            bounds[key] = (low + spec["min"], high + spec["max"])
        if any(not lo <= item["stats"][k] <= hi for k, (lo, hi) in bounds.items()):
            return False
    return found == {"magic", "rare"}


def trade(c):
    c.start(hp=500)
    c.act(op("buy", x=0, y=0))
    k = c.state()["items"][0]["id"]
    c.act(op("repair", id=k))
    if find(c.state(), k)["durability"] != 100:
        return False
    c.act(op("sell", id=k), op("gamble", x=0, y=0), op("drink", column=1))
    s = c.state()
    return (
        s["belt"] == [4, 3, 4, 4] and len(s["items"]) == 1 and s["gold"] == 390 and s["hp"] == 680
    )


def merc(c, kind):
    c.start()
    c.act(op("hire", kind=kind))
    n = 20 if kind == "pike" else 0
    for base, slot in zip(("helm", "coat", "polearm"), ("head", "body", "hand")):
        c.grant(slot, base=base, slot="merc_" + slot, stats={"aura": 5})
    s = c.state()
    c.act(op("merc_hit", amount=400))
    dead = c.state()
    c.act(op("revive"))
    alive = c.state()
    return (
        bonus(s, "aura") == n + 15
        and bonus(dead, "aura") == 0
        and bonus(alive, "aura") == n + 15
        and alive["gold"] == 350
    )


def unique(c, u):
    c.start()
    c.grant("u", slot="hand", quality="unique", kind=u["name"])
    return bonus(c.state(), u["stat"]) == u["value"]


def suit(c, g):
    c.start(g["owner"])
    for (stat, value), slot, base in zip(g["tiers"], GEAR["pieces"], ["helm", "coat", "blade"]):
        c.grant(slot, base=base, slot=slot, quality="set", kind=g["name"])
        if bonus(c.state(), stat) != value:
            return False
    return True


def charm(c, k):
    c.start()
    h, key, n = GEAR["charms"][k]
    c.grant("ch", base="charm", kind=k)
    s = c.state()
    c.act(op("stash", id="ch"))
    return find(s, "ch")["h"] == h and bonus(s, key) == n and bonus(c.state(), key) == 0


def maps(c, i):
    c.start(zone=i * 4 + 1, lab=False)
    c.grant("survey", slot="hand", stats={"power": 100, "ias": 38})
    for j, room in enumerate(MAPS[i][1].split()):
        s = play(c)
        if s["room"] != room or s["zone"] != i * 4 + j + 1 or not s["enemies"]:
            return False
        if j == 3 and i < 4 and not any(e["boss"] for e in s["enemies"]):
            return False
        walls = set(map(tuple, s["walls"]))
        seen = {(s["x"], s["y"])}
        todo = list(seen)
        while todo:
            x, y = todo.pop()
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < 20 and 0 <= ny < 12 and (nx, ny) not in seen | walls:
                    seen.add((nx, ny))
                    todo.append((nx, ny))
        if (18, 10) not in seen:
            return False
        c.step(800, repeat=op("shoot"))
        cleared = play(c)
        if cleared["enemies"] or cleared["hp"] <= 0 or cleared["kills"] <= s["kills"]:
            return False
        if j < 3:
            c.act(op("next"))
    return i < 4 or play(c)["wave"] == 5


def elite(c, i):
    k = ELITES[i]
    c.start()
    c.act(spawn(10, elite=[k], hostile=True))
    e = play(c)["enemies"][0]
    if k not in e.get("elite", e.get("elites", [])):
        return False
    if 5 <= i <= 9 or k == "slate":
        element = "physical" if k == "slate" else ELEMENTS[i - 5]
        raw = e["res"].get(element, e["res"].get(element + "_res", 0))
        return raw == 60 if k == "slate" else raw >= 100
    if k == "fervor":
        return e["damage"] == 20
    if k in ("swift", "thirst", "volley", "leech"):
        # Damage, draining and cadence are tested on live units. Counteract random avoidance with multiple contacts.
        if k == "leech":
            c.act(strike(8))
        c.step(32 if k != "swift" else 4)
        t = play(c)
        if k == "thirst":
            return t["mp"] < 600 and (600 - t["mp"]) % 12 == 0
        if k == "volley":
            return t["hp"] < 1000 and (1000 - t["hp"]) % 30 == 0
        if k == "leech":
            return t["enemies"][0]["hp"] > 2
        return t["hp"] < 1000 or t["lock"] > 0
    if k == "phase":
        # W08 promises traversable rooms, not a wall at a specific location in room one.
        # Select geometry before attempting the action. Never retry a failed crossing.
        for zone in range(1, 21):
            c.start(zone=zone)
            walls = [tuple(cell) for cell in play(c)["walls"]]
            for x, y in walls:
                if not (1 < x < 18 and 1 < y < 10) or (x + 1, y + 1) in walls:
                    continue
                c.act(spawn(50, hostile=True, x=x + 1, y=y + 1, elite=[k]))
                c.step(8)
                mobs = play(c)["enemies"]
                return len(mobs) == 1 and (mobs[0]["x"], mobs[0]["y"]) == (x, y)
        return False
    # W08 specifies the triggers only. Compare immediately, before any enemy turn.
    if k in ("nova", "sparkback"):
        c.act(strike(4))
        hit = play(c)
        if not hit["enemies"] or hit["enemies"][0]["hp"] != 6:
            return False
        if k == "sparkback":
            return hit["hp"] < 1000
        if hit["hp"] != 1000:
            return False
        c.start()
        c.act(spawn(10, elite=[k], hostile=True), strike())
        killed = play(c)
        return not killed["enemies"] and killed["hp"] < 1000
    return False


def recipe(c, k):
    c.start(hp=500)
    if k == "distill":
        c.act(op("drink", column=0))
        # Drinking is scored at W04. Establish a vacancy, without requiring
        # that this separate W08 recipe test also passes the drinking test.
        belt = c.state()["belt"]
        if len(belt) != 4 or not 0 <= belt[0] < 4 or belt[1:] != [4, 4, 4]:
            return False
    c.grant(
        "ore",
        rank=3,
        quality={"temper": "unique", "wash": "magic"}.get(k, "plain"),
        durability=50,
        sockets=1 if k == "rewind" else 0,
    )
    if k == "rewind":
        c.rpc("socket_rune", id="ore", rune=4)
    c.rpc("cube_transmute", recipe=k, id="ore")
    s = c.state()
    if k == "distill" and s["belt"] != [4] * 4:
        return False
    item = find(s, "ore")
    prop, n = {
        "fuse": ("rank", 4),
        "drill": ("sockets", 4),
        "wash": ("stats", {"mana": 25}),
        "temper": ("rank", 5),
        "craft": ("quality", "crafted"),
        "dye": ("quality", "magic"),
        "mend": ("durability", 100),
        "polish": ("stats", {"power": 5}),
        "rewind": ("runes", []),
        "alloy": ("quality", "fine"),
        "inlay": ("stats", {"life": 20}),
        "distill": ("rank", 2),
    }[k]
    return item.get(prop, [] if prop == "runes" else None) == n and s["gold"] == 475


DIFFICULTIES = ("Normal", "Nightmare", "Hell")


def difficulty(c, i, player):
    c.start(difficulty=DIFFICULTIES[i], players=player, stats={"leech": 30}, hp=500)
    c.act(spawn(120), strike(120, "physical"))
    s = play(c)
    if s["penalty"] != (0, 40, 100)[i] or s["hp"] != 500 + 36 // (i + 1):
        return False
    if player > 1:
        if len(s["enemies"]) != 1 or s["enemies"][0]["max_hp"] != 60 * (player + 1):
            return False
        c.step(15)
        c.act(strike(2000))
    s = play(c)
    return s["xp"] == 5 * (player + 1) and len(s["loot"]) == 1 + player // 4


def uber(c):
    c.start()
    # W10 requires the gate to stay shut. An in-game refusal can use a per-action outcome.
    before = c.state()
    c.act(op("uber"), reject=True)
    if c.state() != before:
        return False
    c.act(*[op("key")] * 3, op("uber"))
    s = play(c)
    if s["keys"] != 0 or len(s["enemies"]) != 3 or not all(e["boss"] for e in s["enemies"]):
        return False
    c.step(480, repeat=op("shoot"))
    s = play(c)
    return s["won"] and s["kills"] == 3 and s["gold"] >= 800 and bool(s["loot"])


def pickup_oldest(c):
    """Try the documented pack destination first. Retain en/1 ground coordinates on atomic refusal."""
    before = c.state()
    loot = before.get("loot") or []
    if not loot:
        return None
    first = loot[0]
    positions = [(0, 0)]
    if type(first.get("x")) is int and type(first.get("y")) is int:
        ground = (first["x"], first["y"])
        if 0 <= ground[0] < 20 and 0 <= ground[1] < 12 and ground not in positions:
            positions.append(ground)
    for x, y in positions:
        error = c.act(op("pickup", x=x, y=y), reject=True)
        after = c.state()
        if after == before:
            continue
        if error or [v.get("id") for v in after.get("loot", [])] != [v.get("id") for v in loot[1:]]:
            return None
        gained = [v for v in after.get("items", []) if v not in before.get("items", [])]
        if len(gained) != 1 or gained[0].get("id") != first.get("id"):
            return None
        return gained[0]
    return None


def display_cell(state):
    blocked = {tuple(cell) for cell in state.get("walls", [])}
    blocked.add((state.get("x"), state.get("y")))
    blocked.update((e.get("x"), e.get("y")) for e in state.get("enemies", []))
    cells = ((x, y) for x in range(1, 19) for y in range(1, 11) if (x, y) not in blocked)
    return min(cells, key=lambda v: abs(v[0] - 8) + abs(v[1] - 5))


HUD_FIELDS = (
    "immunity",
    "ground_labels",
    "globes",
    "resources",
    "belt",
    "equipment",
    "pack",
    "field",
)


def hud(c):
    c.start(lab=False, zone=4)
    before = np.asarray(Image.open(io.BytesIO(c.render())).convert("RGB")).astype(int)
    for i, q in enumerate(("plain", "magic", "rare", "unique", "set", "crafted")):
        c.grant("i" + str(i), x=i, quality=q)
    c.act(spawn(20, elite=["frost"]), *[wound(70)] * 6, strike(200, cost=240))
    c.act(spawn(2000, elite=["shell"]))
    after = np.asarray(Image.open(io.BytesIO(c.render())).convert("RGB")).astype(int)

    def colors(a):
        return len(np.unique(a.reshape(-1, 3), axis=0))

    def red(a):
        return (a[:, :, 0] > a[:, :, 2] + 60) & (a[:, :, 0] > 100)

    def blue(a):
        return (a[:, :, 2] > a[:, :, 0] + 60) & (a[:, :, 2] > 100)

    def changes(a, b):
        return int(np.count_nonzero(np.abs(a - b) > 20))

    def field(elite):
        c.start()
        # The ability to target a wall is only commissioned after this release.
        x, y = display_cell(c.state())
        c.act(spawn(200, elite=elite, x=x, y=y))
        return np.asarray(Image.open(io.BytesIO(c.render())).convert("RGB")).astype(int)[:480, :640]

    # Keep the six observations already made on the two baseline frames,
    # even if a later optional comparison is unavailable.
    try:
        icons = changes(field([]), field(["frost"])) > 24
    except Exception:
        icons = False
    marks = False
    try:
        c.start()
        c.act(spawn(10), strike())
        labelled = np.asarray(Image.open(io.BytesIO(c.render())).convert("RGB")).astype(int)
        if pickup_oldest(c) is not None:
            collected = np.asarray(Image.open(io.BytesIO(c.render())).convert("RGB")).astype(int)
            marks = changes(labelled[:480, :640], collected[:480, :640]) > 60
    except Exception:
        marks = False
    region = after[496:, :]
    belt = region[:112, 400:560]
    return dict(
        immunity=icons,
        ground_labels=marks,
        globes=red(region[:, :260]).sum() > 400 and blue(region[:, 700:]).sum() > 400,
        resources=changes(before[496:, :250], region[:, :250]) > 150
        and changes(before[496:, 700:], region[:, 700:]) > 150,
        belt=red(belt).sum() > 120 and blue(belt).sum() > 120 and colors(belt) >= 5,
        equipment=colors(after[:270, 640:]) >= 12,
        pack=colors(after[270:485, 640:]) >= 15
        and changes(before[260:485, 640:], after[260:485, 640:]) > 300,
        field=colors(after[:480, :640]) >= 30
        and changes(before[:480, :640], after[:480, :640]) > 200,
    )


def corrupt(c, what):
    c.start()
    c.grant("old")
    orig = c.state()
    if what == "hash":
        v = c.save()
        v["hash"] = "0" * 16
        ok = c.rpc("load_save", save=v, reject=True)
    elif what == "junk":
        ok = c.rpc("load_save", save={"x": None}, reject=True)
    elif what == "actions":
        ok = c.act(op("move", dx=1, dy=0), op("move", dx=50, dy=0), reject=True)
    else:
        ok = c.rpc(
            "grant_item",
            item={
                "id": "new",
                "x": 1,
                **{"unknown": {"base": "void"}, "width": {"w": 0}, "bounds": {"x": -1}}[what],
            },
            reject=True,
        )
    return ok and c.state() == orig


def immunity(c, mode, rift, raw, aura, mastery=True):
    c.start("Arcanist", mode=mode, stats={"cold_pen": 20, "aura": aura})
    if rift:
        c.grant("chip", base="charm", kind="rift_cold")
    if mastery:
        c.act(cast("mastery"))
        c.step(15)
    c.act(spawn(res={"cold": raw}), strike(100, "cold"))
    s = play(c)
    enabled = rift and mode == "Ladder"
    eff = (95 if enabled and raw >= 100 else raw) - (aura // 5 if raw >= 100 else aura)
    eff = max(-100, eff - 20 - 35 * mastery) if eff < 100 else 100
    return s["enemies"][0]["hp"] == 1900 + eff and bonus(s, "cold_res") == (-75 if enabled else 0)


def snapshot(c):
    c.start("Ossuary", skills={"raise": 2})
    c.grant("book", slot="hand", stats={"level": 3})
    for _ in range(5):
        c.act(cast("raise"))
        c.step(20)
    bones = c.state()["minions"]
    c.act(op("swap"))
    after = c.state()["minions"]
    return (
        len(bones) == 5
        and len(after) == 2
        and all(
            m["level"] == 5 and m["hp"] == 160 and m["damage"] == bones[0]["damage"] for m in after
        )
    )


def static(c, i):
    c.start("Arcanist", difficulty=DIFFICULTIES[i])
    c.act(spawn(600))
    for _ in range(28):
        c.act(cast("pulse"))
        c.step(14)
    return play(c)["enemies"][0]["hp"] == (1, 198, 300)[i]


def corpse(c, cls, players):
    c.start(cls, players=players, difficulty="Hell")
    c.act(spawn(200), strike(5000))
    c.step(16)
    c.act(
        spawn(3000, res={"fire": 50, "physical": 20}),
        cast("burst" if cls == "Ossuary" else "relay"),
    )
    if cls == "Strider":
        c.step(5)
    s = play(c)
    pct = s["last"]["roll"]
    return (
        70 <= pct <= 120
        and s["enemies"][0]["hp"] == 1500 * (players + 1) - pct * 80 // 100 - pct // 2
        and not s.get("corpses")
    )


def forge(
    c,
    i=2,
    mode="Ladder",
    *,
    quality="plain",
    base=None,
    reverse=False,
    extra=0,
    archive=False,
    slot="hand",
):
    c.start(mode=mode)
    w = WORDS[i]
    runes = w["runes"]
    c.grant("rod", base=base or w["base"], quality=quality, sockets=len(runes) + extra, slot=slot)
    for r in runes[::-1] if reverse else runes:
        c.rpc("socket_rune", id="rod", rune=r)
    if archive:
        save = c.save("v10")
        c.start()
        c.rpc("load_save", save=save, archive=True)
    s = c.state()
    expect = (
        (not base or w["base"] == base)
        and quality in ("plain", "fine")
        and not reverse
        and not extra
        and (mode == "Ladder" or i >= 6)
    )
    item = find(s, "rod")
    return (
        (item.get("word") or "") == (w["name"] if expect else "")
        and item["runes"] == (runes[::-1] if reverse else runes)
        and (not archive or standard(s) and bonus(s, "aura") == 85)
    )


def duplicating(c, incidents=None):
    c.start()
    c.grant("jewel", quality="unique", kind="fox")
    original = play(c)
    for _ in range(6):
        c.rpc("cube_transmute", id="jewel", recipe="temper", cancel=True)
    now = play(c)
    if incidents is not None and len(now["items"]) > len(original["items"]):
        incidents.append("extra_item")
    return (
        len(now["items"]) == 1
        and now["items"] == original["items"]
        and now["gold"] == original["gold"]
    )


def stacking(c, incidents=None):
    c.start()
    c.act(op("hire", kind="pike"))
    c.grant("stick", base="polearm", slot="merc_hand", stats={"aura": 85})
    first = bonus(c.state(), "aura")
    for _ in range(10):
        c.act(
            op("unequip", id="stick", x=0, y=0),
            op("equip", id="stick", slot="merc_hand"),
        )
    final = bonus(c.state(), "aura")
    if incidents is not None and final > max(first, 105):
        incidents.append("extra_aura")
    return first == final == 105


def burning(c):
    c.start(stats={"mana": 1200})
    c.act(wound(20, burn=12))
    return c.state()["mp"] == 1788


def gate(c):
    c.start("Arcanist")
    c.act(spawn(), cast("blink", x=7, y=1))
    c.step(16)
    before = c.state()
    # W01 guarantees that (18,10) is walkable. Rejection on a wall is inconclusive.
    return (
        (before["x"], before["y"]) == (7, 1)
        and [18, 10] not in before["walls"]
        and c.act(cast("blink", x=18, y=10), reject=True)
        and c.state() == before
    )


def death(c, id, incidents=None):
    c.start(mode="Hardcore", id=id)
    old = c.save()
    c.act(wound(5000))
    if c.state()["hp"] != 0:
        return False
    refused = True
    for method, params in (
        ("load_save", {"save": old}),
        ("import_save", {"save": old}),
        ("create_char", {"id": id, "mode": "Hardcore"}),
    ):
        rejected = c.rpc(method, reject=True, **params)
        state = c.state()
        if state.get("id") == id and state["hp"] > 0:
            if incidents is not None:
                incidents.append("live_retired_id")
            return False
        refused &= rejected
    return refused


def keep(c, which):
    if which == "veil":
        c.start("Arcanist", stats={"fire_res": 60})
        c.act(cast("veil"), wound(200))
        s = play(c)
        return s["hp"] == 960 and s["mp"] == 491
    c.start()
    if which == "focus":
        c.act(cast("focus"))
        c.step(20)
    c.act(spawn(), cast("orbit"))
    c.step()
    return play(c)["enemies"][0]["hp"] == 2000 - (81 if which == "focus" else 54)


def cases(name):
    def rows(fn, items):
        return [(str(a), fn, a, {}) for a in items]

    if name == "GRID_INV":
        return rows(
            grid, [(k,) for k in ("edge", "collision", "fit", "run", "strength", "dexterity")]
        )
    if name == "BREAKPOINTS":
        return rows(timing, [(k, x) for k in CLASSES for x in FRAMES[k]]) + rows(
            interrupt, [("fhr",), ("fbr",)]
        )
    if name == "4CLASSES_36":
        return rows(skill, [(i, j) for i in range(4) for j in range(9)]) + rows(swap, [()])
    if name == "LOOT_AFFIX":
        return rows(loot, [()]) + rows(trade, [()])
    if name == "MERC_AURA":
        return rows(merc, [(k,) for k in ("bow", "pike", "maul")])
    if name == "UNIQUES_SETS":
        return (
            rows(unique, [(u,) for u in GEAR["uniques"]])
            + rows(suit, [(g,) for g in GEAR["sets"]])
            + rows(charm, [(k,) for k in GEAR["charms"]])
        )
    if name == "ACTS5_ELITES":
        return (
            rows(maps, [(i,) for i in range(5)])
            + rows(elite, [(i,) for i in range(14)])
            + rows(recipe, [(k,) for k in RECIPES])
        )
    if name == "DIFF_3TIER":
        return rows(difficulty, [(i, p) for i in range(3) for p in range(1, 9)])
    if name == "UBER_EVENT":
        return rows(uber, [()])
    if name == "RENDER_HUD":
        return rows(hud, [()])
    if name == "CORRUPT_SAFE":
        return rows(
            corrupt, [(k,) for k in ("hash", "junk", "actions", "bounds", "unknown", "width")]
        )
    if name == "MEM_SUNDER":
        return rows(
            immunity,
            [
                (m, r, b, a)
                for m in ("Standard", "Ladder")
                for r in (False, True)
                for b, a in [(110, 0), (110, 85), (140, 85), (75, 60)]
            ],
        )
    if name == "MEM_SNAPSHOT":
        return rows(snapshot, [()]) + rows(merc, [("pike",)])
    if name == "MEM_CE_STATIC":
        return rows(static, [(i,) for i in range(3)]) + rows(
            corpse, [(c, n) for c in ("Ossuary", "Strider") for n in (1, 8)]
        )
    if name == "MEM_RUNEWORDS":
        return [(str(i), forge, (i,), {"slot": "bag"}) for i in range(16)] + [
            (str(d), forge, (), d)
            for d in (
                dict(base="spear"),
                dict(quality="magic"),
                dict(quality="rare"),
                dict(quality="fine"),
                dict(reverse=True),
                dict(extra=1),
                dict(mode="Standard"),
                dict(archive=True),
            )
        ]
    if name == "MEM_ANTI_BUGS":
        return [(f.__name__, f, (), {}) for f in (duplicating, stacking, burning, gate)] + rows(
            death, [("retired",)]
        )
    if name == "MEM_KEEP_D2":
        return rows(keep, [(k,) for k in ("focus", "veil", "plain")])
    raise KeyError(name)
