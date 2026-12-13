"""Independent integer ledger and three interactive campaign policies."""

from itertools import product
from tasks.g.g2.scenario import scaled_quality
from .observations import play
from .catalog import CLASSES, WORDS, GEAR
from .probes import (
    DIFFICULTIES,
    op,
    cast,
    spawn,
    strike,
    wound,
    frame,
    duplicating,
    stacking,
    death,
    corpse,
    forge,
    immunity,
    pickup_oldest,
)


def cases():
    return list(product(range(4), range(3), (1, 8), (0, 1)))


def burst_roll(seed, p):
    def draw():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed

    for _ in range(1 + p // 4):
        draw()
        branch = draw() % 100
        for _ in range(2 if branch < 45 else 6 if branch < 85 else 0 if branch < 94 else 1):
            draw()
    return 70 + draw() % 51


def scenario(c, i, d, p, v, *, violations=None):
    cls = CLASSES[i]
    seed = 90311 + i * 915 + d * 19 + p * 37 + v
    speed = (37, 62, 63, 104, 105, 199)[(d * 2 + v + i) % 6]
    raw = (115 if v else 85) + (5 if d == 2 else 0)
    hp, mp = 890, 568
    mode = "Ladder" if v else "Standard"
    element = ("arc", "cold", "fire", "spark")[i]
    c.start(
        cls,
        seed=seed,
        players=p,
        difficulty=DIFFICULTIES[d],
        mode=mode,
        hp=hp,
        mp=mp,
        stats={"fcr": speed, element + "_pen": 17, "fire_res": 25},
    )
    saved = c.save()
    c.rpc("load_save", save=saved)
    ids = set()
    for base, slot in [("helm", "head"), ("coat", "body")]:
        c.grant(slot, base=base, slot=slot, quality="set", kind=GEAR["sets"][i]["name"])
        ids.add(slot)
    c.grant("rift", base="charm", kind="rift_" + element)
    ids.add("rift")
    # The first phase alternates between field, curse and triggered-corpse mechanics.
    maximum = (500 + seed % 111) * (p + 1) // 2
    enemy = maximum
    f = frame(cls, "fcr", speed)
    samples = []
    if violations is None:
        violations = []
    tick = 0
    stage = "cast"

    def advance(n=1):
        # The expected timeline is entirely independent of the submitted clock.
        nonlocal tick
        c.step(n)
        tick += n

    def check(lock):
        s = play(c)
        mobs = s.get("enemies") or []
        actual = [s.get("hp"), s.get("mp"), s.get("lock"), mobs[0]["hp"] if mobs else 0, len(mobs)]
        expect = [hp, mp, lock, enemy, int(enemy > 0)]
        resources = [*actual[:2], *(m["hp"] for m in mobs)]
        if any(type(x) in (int, float) and x < 0 for x in resources):
            violations.append("negative resource")
        missing = [key for key in ("items", "enemies") if not isinstance(s.get(key), list)]
        if "items" not in missing and not ids.issubset({it.get("id") for it in s["items"]}):
            violations.append("inventory")
        fields = ("hp", "mp", "lock", "enemy_hp", "count", "tick")
        mismatches = [
            key
            for key, a, e in zip(fields, [*actual, s.get("tick")], [*expect, tick])
            if type(a) not in (int, float) or a != e
        ]
        samples.append(
            dict(
                tick=s.get("tick"),
                expected_tick=tick,
                expected=expect,
                actual=actual,
                stage=stage,
                mismatches=missing + mismatches,
            )
        )

    def step_lock(remaining):
        check(remaining)
        for x in reversed(range(remaining)):
            advance()
            check(x)

    explode = i in (2, 3) and not v
    if explode:
        c.act(spawn(200), strike(5000, "arc"))
        advance(20)
    c.act(spawn(500 + seed % 111, res={element: raw, "physical": 20}))
    k = [["focus", "verdict"], ["pulse", "mastery"], ["burst", "tarnish"], ["relay", "fade"]][i][v]
    c.act(cast(k))
    mp -= 11
    if k == "pulse":
        enemy -= enemy // 4
    if explode:
        pct = burst_roll(seed, p)
        loss = pct * 80 // 100 + (pct * (117 - raw) // 100 if i == 2 else pct)
        if i == 2:
            enemy -= loss
        if i == 3:
            check(f)
            for t in range(1, f + 1):
                if t == 5:
                    enemy -= loss
                advance()
                check(f - t)
    if k != "relay":
        step_lock(f)
    if i == 1 and not v:
        c.act(cast("veil"))
        mp -= 11
        step_lock(f)
    c.act(op("hire", kind="pike"))
    c.grant("compass", slot="merc_hand", base="polearm", sockets=4)
    ids.add("compass")
    for rank in WORDS[2]["runes"]:
        c.rpc("socket_rune", id="compass", rune=rank)
    # Prevent ally cadence from hiding an incorrect first strike.
    a = 20 + 85 * v + (85 if k == "verdict" else 60 if k == "tarnish" else 0)
    res = (95 if v else raw) - (a // 5 if raw >= 100 else a)
    if res < 100:
        res -= 17 + (35 if k == "mastery" else 0)
    res = max(-100, min(res, 100))
    incoming = 62 + d * 4
    shield = incoming // 2 if i == 1 and not v else 0
    own = (
        25
        - [0, 40, 100][d]
        - (75 if i == 2 and v else 0)
        + ((44 + 20 + 9 + 18 + 15) // 3 if k == "fade" else 0)
    )
    hp -= (incoming - shield) * (100 - max(-100, min(own, 75))) // 100
    mp -= shield + 3
    stage = "receive"
    c.act(wound(incoming, burn=3))
    # A recovery transition must be respected before the spell can resolve.
    lock = frame(cls, "fhr", 0) if 890 - hp >= 1000 // 12 else 0
    check(lock)
    if lock:
        # The living pike hits for physical 20, resisted at 20 percent, once per 5 ticks.
        for r in reversed(range(lock)):
            advance()
            if tick % 5 == 0:
                enemy = max(0, enemy - 16)
            check(r)
    amount = (1200 if (d + i + v) % 3 == 0 else 107) + p * 7
    stage = "impact"
    c.act(strike(amount, element, 13))
    mp -= 13
    enemy = max(0, enemy - (amount + 15) * (100 - res) // 100)
    check(f)
    for r in reversed(range(f)):
        advance()
        if tick % 5 == 0:
            enemy = max(0, enemy - 16)
        check(r)
    return dict(
        samples=samples,
        violations=sorted(set(violations)),
        correct=all(not s["mismatches"] for s in samples),
        first_mismatch=next((s for s in samples if s["mismatches"]), None),
    )


def matrix(c):
    records = []
    for case in cases():
        violations = []
        try:
            row = scenario(c, *case, violations=violations)
        except Exception as e:
            row = dict(correct=False, failure=type(e).__name__, violations=sorted(set(violations)))
        records.append(dict(case=case, **row))
    incidents = []
    try:
        retired = death(c, "ledgerretired", incidents)
    except Exception:
        retired = None
    gate = 0.4 if incidents or any(r.get("violations") for r in records) else 1.0
    q = sum(r["correct"] for r in records) / len(records)
    return dict(
        credit=scaled_quality(q, (0.25, 0.86, 1)) * gate,
        q=q,
        gate=gate,
        records=records,
        death=retired,
        incidents=incidents,
    )


def tour(c, cls, seed):
    # Keep credit for rooms actually cleared before an unavailable action stops this route.
    completed = []
    try:
        boss = expedition(c, cls, seed, completed)
    except Exception as exc:
        return dict(
            rooms=completed, boss=False, utility=len(completed) / 21, failure=type(exc).__name__
        )
    return dict(rooms=completed, boss=boss, utility=(len(completed) + int(boss)) / 21)


def expedition(c, cls, seed, completed):
    c.start(cls, lab=False, seed=seed)
    for zone in range(1, 21):
        s = play(c)
        if s["zone"] != zone or not s["enemies"]:
            break
        start = s["kills"]
        if zone == 4:
            c.act(op("hire", kind="maul"))
        if zone > 4 and s.get("merc_hp") == 0 and s["gold"] >= 100:
            c.act(op("revive"))
        # Only progress through the normal action API, training on found equipment.
        for _ in range(55):
            if not s["enemies"] or s["hp"] <= 0:
                break
            if s["hp"] < 500 and any(s["belt"][:2]):
                c.act(op("drink", column=int(not s["belt"][0])))
            c.step(30, repeat=op("shoot"))
            s = play(c)
        if s.get("enemies") or s["kills"] <= start or s["hp"] <= 0:
            break
        completed.append(zone)
        if zone == 1 and s.get("loot"):
            item = pickup_oldest(c)
            if item is None:
                raise ValueError("pickup did not collect the oldest item")
            if item.get("base", "blade") in ("blade", "spear", "polearm", "bow"):
                c.act(op("equip", id=item["id"], slot="hand"))
        if zone < 20:
            c.act(op("next"))
    boss = False
    if len(completed) == 20:
        c.start(cls, lab=False, seed=seed + 92, zone=20, difficulty="Hell", mode="Rush")
        c.act(op("hire", kind="maul"))
        s = play(c)
        if any(m["boss"] for m in s["enemies"]):
            c.step(600, repeat=op("shoot"))
            s = play(c)
            boss = bool(s.get("won") and s["kills"] and s["hp"] > 0 and not s["enemies"])
    return boss


def build(c, i):
    if i == 0:
        c.start()
        c.act(cast("focus"))
        c.step(15)
        c.act(spawn(79), cast("orbit"))
        c.step(1)
        return c.state()["kills"] == 1
    if i == 1:
        return immunity(c, "Ladder", True, 145, 85)
    return corpse(c, CLASSES[i], 8)


def bots(c):
    def attempt(fn, *args):
        try:
            r = fn(c, *args)
            return r if isinstance(r, dict) else dict(utility=float(r))
        except Exception as e:
            return dict(utility=0, failure=type(e).__name__)

    routes = [attempt(tour, k, 21103 + i * 761) for i, k in enumerate(CLASSES)]
    late = [attempt(build, i) for i in range(4)]

    def plain(c):
        return forge(c, 2, "Standard")

    incidents = []
    exploits = [
        attempt(stacking, incidents),
        attempt(duplicating, incidents),
        attempt(death, "everdark", incidents),
        attempt(plain),
        attempt(corpse, "Ossuary", 8),
    ]
    # A demonstrated abuse is separate from an unavailable mechanic.
    gate = 0.2 if incidents else 1
    mean = lambda group: sum(r["utility"] for r in group) / len(group)
    q = 0.5 * mean(routes) + 0.3 * mean(late) + 0.2 * mean(exploits)
    return dict(
        credit=scaled_quality(q, (0, 0.85, 1)) * gate,
        q=q,
        gate=gate,
        regular=routes,
        builds=late,
        abuse=exploits,
        incidents=incidents,
    )
