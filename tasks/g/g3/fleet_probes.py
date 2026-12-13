"""Independent fleet observations. Compare physical outcomes at the console boundary."""

import io
import json
from collections import defaultdict

from PIL import Image, ImageChops

from .chart import FOES, chart
from .eval_driver import DEFAULT, Fault
from .probes import beam, entity, grazer, shot

CASES = defaultdict(list)
DECK = ["nova", "pierce", "ember", "spark"]
SPECIAL = ["kite", "frost", "viper", "echo"]


def case(*keys):
    def add(fn):
        for key in keys:
            CASES[key].append(fn)
        return fn

    return add


def attempt(f, *args, strict_pipe=False):
    try:
        values = list(f(*args))
        if not values or not all(type(x) is bool for x in values):
            raise ValueError("nonboolean observation")
        return dict(tests=values, credit=sum(values) / len(values))
    except Exception as exc:
        if strict_pipe and isinstance(exc, (Fault, OSError, TimeoutError)):
            raise
        return dict(error=type(exc).__name__, reason=str(exc)[:120], credit=0.0)


def setup(
    c,
    deck=DECK,
    *,
    slots=None,
    mode="campaign",
    rules="classic",
    seed=501,
    stage=1,
    port=0,
    threat="standard",
    sandbox=True,
    fleet=None,
    **patch,
):
    patch = dict(patch, sandbox=sandbox, fleet=dict(fleet or {}))
    if slots is not None:
        patch["fleet"]["slots"] = [dict(fighter=x, **slots.get(i, {})) for i, x in enumerate(deck)]
    return c.start(
        kit=DEFAULT | dict(fighter=deck[0]),
        mode=mode,
        ruleset=rules,
        seed=seed,
        stage=stage,
        header=dict(squad=deck, port=port, threat=threat),
        **patch,
    )


def foe(kind="scout", ident="foe", x=240, y=230, **props):
    return entity(ident, kind, x, y, **(dict(hp=100) | props))


def ordnance(kind="nova", owner=None, **props):
    return entity("round", kind, 240, 230, **(dict(owner=owner or kind, damage=20) | props))


def image(c):
    return Image.open(io.BytesIO(c.render())).convert("RGB")


def rejects(c, obj):
    before = c.state()
    reply = c.line(json.dumps(obj).encode(), 4)
    return reply.get("ok") is False and c.state() == before


def patrol(c, port, seed, stage, wave, side, threat="standard"):
    row = (((stage - 1) * 8 + seed % 8) * 16 + (wave - 1) % 16) * 2 + side
    r = chart(port)[row]
    kind, x, y, k, hp, reward, pattern, interval, speed, affinity, span, vx, vy, *_ = r
    if threat == "mirror":
        x, vx, affinity = 479 - x, -vx, (affinity + 1) % 3
    if threat == "siege":
        hp += stage * 12
    if threat == "rush":
        vy *= 2
        interval //= 2
    if kind == 8:
        vx = max(-3, min(3, 240 - x))
    setup(c, seed=seed, stage=stage, wave=wave, waveTick=k, port=port, sandbox=False, threat=threat)
    state = c.step()
    yield state["port"] == port and state["route"] == seed % 8 and state["wave"] == wave
    e = next(a for a in state["enemies"] if a.get("routeRow") == row)
    yield (e["kind"], e["x"], e["y"], e["vx"], e["vy"]) == (FOES[kind], x + vx, y + vy, vx, vy)
    yield (e["hp"], e["reward"], e["affinity"], e.get("elite", False)) == (
        hp,
        reward,
        affinity,
        threat == "siege" or wave % 4 == 0,
    )
    if threat == "swarm":
        yield sorted(a["x"] for a in state["enemies"] if a["kind"] == "drone") == [x - 16, x + 16]
    # Observe the change of track and first shot before an automatic volley can reach the patrol.
    if interval <= 19:
        prev = c.step(interval - 2)
        old = next(a for a in prev["enemies"] if a.get("routeRow") == row)
        after = c.step()
        a = next(a for a in after["enemies"] if a.get("routeRow") == row)
        seg = (interval - 1) // span
        dx, dy = r[11 + 2 * seg : 13 + 2 * seg]
        if threat == "mirror":
            dx = -dx
        if kind == 8:
            dx = max(-3, min(3, 240 - old["x"]))
        yield (a["x"], a["y"]) == (old["x"] + dx, old["y"] + dy * (2 if threat == "rush" else 1))
        typ = ("normal", "normal", "sniper", "homing")[pattern]
        matches = [
            u
            for u in after["enemyBullets"]
            if u["kind"] == typ
            and u["vy"] == speed
            and abs(u["y"] - old["y"] - speed) < 0.001
            and abs(u["x"] - old["x"]) <= 4.01
        ]
        yield len(matches) >= (3 if pattern == 1 else 1)


@case("boot")
def binding(c):
    for deck in [DECK, SPECIAL]:
        s = setup(c, deck, rules="classic")
        f = s["fleet"]
        yield f["active"] == 0 and [a["fighter"] for a in f["slots"]] == deck
        yield all(a["mastery"] == a["weaponLv"] == 1 and a["xp"] == 0 for a in f["slots"])
        yield s["player"]["loadout"]["fighter"] == deck[0] and s["frame"] == 0


@case("core", "keep")
def tags(c):
    setup(
        c,
        slots={1: dict(lockout=12), 2: dict(weaponLv=3, heat=72)},
        player=dict(hp=3, shield=2, bombs=1, overdriveMs=2000),
    )
    first = c.step(1, 64)
    f = first["fleet"]
    yield (f["active"], f["tags"], f["last"], f["tagCd"], f["link"]) == (2, 1, "nova", 15, 12)
    yield f["slots"][2]["heat"] == 69 and f["slots"][1]["lockout"] == 11
    p = first["player"]
    yield (p["hp"], p["shield"], p["bombs"], p["weaponLv"], p["loadout"]["fighter"]) == (
        3,
        2,
        1,
        3,
        "ember",
    )
    yield c.step(30, 64)["fleet"]["tags"] == 1
    c.step()
    yield c.step(1, 192)["fleet"]["active"] == 2
    c.step()
    yield c.step(1, 128)["fleet"]["active"] == 1
    c.step(14)
    yield c.step(1, 128)["fleet"]["active"] == 0
    c.step(15)
    yield c.step(1, 128)["fleet"]["active"] == 3


@case("core", "loadout")
def thermal(c):
    setup(c, slots={0: dict(heat=93)})
    a = c.step(1, 256)["fleet"]["slots"][0]
    yield a["heat"] == 100 and a["reload"] == 8
    setup(c, slots={0: dict(heat=94)})
    s = c.step(1, 256)
    a = s["fleet"]["slots"][0]
    yield a["heat"] == 93 and a["lockout"] == 24 and not s["playerBullets"]
    # Charge is first requested in W02.3. Preserve both W01 heat boundary probes.
    if getattr(c, "delivery_chapter", None) == 1:
        return
    setup(c)
    c.step(29, 512)
    s = c.step()
    yield len(s["playerBullets"]) == 3 and all(
        (u["rank"], u["damage"]) == (2, 60) for u in s["playerBullets"]
    )
    yield s["fleet"]["slots"][0]["heat"] == 20
    setup(c)
    c.step(31, 512)
    s = c.step(1, 64)
    yield not s["playerBullets"] and s["fleet"]["slots"][0]["charge"] == 0


@case("render", "visual")
def airframes(c):
    colors = []
    shapes = []
    for deck in (DECK, SPECIAL):
        for i in range(4):
            setup(c, deck, fleet=dict(active=i))
            c.step(1, 16)
            before = c.state()
            im = image(c).crop((214, 496, 267, 545))
            colors.append(im.tobytes())
            shapes.append(bytes(max(pixel) > 148 for pixel in im.getdata()))
            yield c.state() == before and max(im.getpixel((26, 24))) >= 180
    yield len(set(colors)) == 8
    yield len(set(shapes)) >= 5


@case("loadout", "campaign")
def patterns(c):
    expect = {
        "nova": [(-2, -14), (0, -14), (2, -14)],
        "pierce": [(0, -23)],
        "kite": [(-7, -11), (7, -11)],
        "frost": [(0, -10)] * 2,
        "echo": [(0, -12)],
        "spark": [(0, -18)],
        "ember": [(0, -9)],
        "viper": [(-1, -13), (1, -13)],
    }
    for deck in [DECK, SPECIAL]:
        for i, kind in enumerate(deck):
            setup(c, deck, fleet=dict(active=i))
            shots = c.step(1, 256)["playerBullets"]
            yield (
                sorted((u["vx"], u["vy"]) for u in shots if u["kind"] == u["owner"] == kind)
                == expect[kind]
            )
            yield bool(shots) and all(u["damage"] == 20 and u["y"] == 506 + u["vy"] for u in shots)


@case("once", "wingman")
def relay(c):
    setup(c, enemyBullets=[grazer()], fleet=dict(sync=10))
    yield c.step(2, 16)["fleet"]["sync"] == 12
    s = c.step(1, 4096)
    f = s["fleet"]
    yield (f["relayCd"], f["sync"], f["slots"][3]["heat"]) == (45, 0, 20)
    yield any(
        u["owner"] == "spark" and u["relay"] and u["damage"] == 40 for u in s["playerBullets"]
    )
    setup(c, slots={3: dict(heat=84)}, fleet=dict(sync=30))
    yield not c.step(1, 4096)["playerBullets"]
    setup(c, slots={3: dict(heat=83)}, fleet=dict(sync=30))
    yield c.step(1, 4096)["fleet"]["slots"][3]["heat"] == 100
    yield c.step(60, 4096)["fleet"]["sync"] == 18


@case("pierce", "boss_parts")
def returning(c):
    setup(c, SPECIAL, enemies=[foe(radius=20)], playerBullets=[ordnance("echo", age=16)])
    yield c.step(2)["enemies"][0]["hp"] == 80
    yield c.step()["enemies"][0]["hp"] == 60
    yield c.step()["enemies"][0]["hp"] == 60
    setup(c, SPECIAL, player=dict(x=3))
    yield sorted(u["vx"] for u in c.step(1, 256)["playerBullets"]) == [7, 7]
    setup(
        c,
        enemies=[foe(), foe(ident="b", x=220), foe(ident="a", x=260)],
        playerBullets=[ordnance("spark")],
    )
    yield sorted((a["id"], a["hp"]) for a in c.step()["enemies"]) == [
        ("a", 90),
        ("b", 100),
        ("foe", 80),
    ]


@case("pierce", "swept")
def elements(c):
    setup(c, SPECIAL, enemies=[foe(vx=1)], playerBullets=[ordnance("frost")])
    yield c.step(7)["enemies"][0]["x"] == 241
    yield c.step()["enemies"][0]["x"] == 242
    setup(
        c,
        ["nova", "viper", "spark", "pierce"],
        enemies=[foe()],
        playerBullets=[ordnance("viper"), ordnance() | dict(id="other")],
    )
    yield c.step()["enemies"][0]["hp"] == 48
    setup(c, enemies=[foe()], playerBullets=[ordnance("ember")])
    yield c.step(4)["enemies"][0]["hp"] == 80
    yield c.step(9)["enemies"][0]["hp"] == 65


@case("boss_parts", "campaign")
def packs(c):
    for species, kind, mask, rank, loss in [
        ("shade", "nova", 0, 0, 0),
        ("shade", "nova", 16, 0, 20),
        ("shade", "nova", 0, 1, 20),
        ("bulwark", "nova", 0, 0, 5),
        ("bulwark", "pierce", 0, 0, 20),
        ("mimic", "nova", 0, 0, 0),
    ]:
        setup(c, enemies=[foe(species)], playerBullets=[ordnance(kind, rank=rank)])
        s = c.step(1, mask)
        yield s["enemies"][0]["hp"] == 100 - loss and (
            species != "mimic" or any(x["kind"] == "fragment" for x in s["enemyBullets"])
        )
    for affinity, loss in enumerate([10, 30, 20]):
        setup(c, enemies=[foe(affinity=affinity)], playerBullets=[ordnance()])
        yield c.step()["enemies"][0]["hp"] == 100 - loss


@case("boss_parts", "block", "campaign")
def swarm(c):
    setup(c, enemies=[foe("brood", hp=1)], playerBullets=[ordnance()])
    s = c.step()
    yield sorted((x["kind"], x["vx"], x["hp"]) for x in s["enemies"]) == [
        ("drone", -2, 12),
        ("drone", 2, 12),
    ]
    yield c.step(1, 32)["score"] == s["score"]
    setup(c, enemies=[foe("hive", age=29), foe("hunter", "h", x=193)])
    s = c.step()["enemies"]
    yield any(a["kind"] == "drone" for a in s) and next(a for a in s if a["id"] == "h")["x"] == 196
    setup(c, enemies=[foe("nurse", age=14), foe(ident="b", x=210), foe(ident="a", x=270)])
    yield sorted((a["id"], a["hp"]) for a in c.step()["enemies"]) == [
        ("a", 106),
        ("b", 100),
        ("foe", 100),
    ]
    setup(c, enemies=[foe("siphon", age=19, y=420)], fleet=dict(sync=12))
    f = c.step()["fleet"]
    yield (f["jam"], f["sync"]) == (12, 9)
    yield c.step(18, 64)["fleet"]["active"] == 0


@case("visual")
def status_art(c):
    def frame(**props):
        setup(c, enemies=[foe(**props)])
        return image(c).crop((212, 202, 268, 258)).tobytes()

    yield len({frame(kind=x) for x in FOES}) == len(FOES)
    yield len({frame(), frame(mark="nova"), frame(slow=5), frame(burn=8)}) == 4


@case("hud")
def ribbons(c):
    setup(c)
    a = image(c)
    for fleet, slots, bounds in [
        (dict(sync=20), {}, (0, 0, 480, 80)),
        (dict(level=4, xp=8), {}, (0, 0, 480, 80)),
        (dict(reserve=27), {}, (0, 0, 480, 80)),
        (dict(tagCd=14), {}, (0, 0, 480, 80)),
        ({}, {0: dict(charge=21)}, (0, 0, 480, 80)),
        ({}, {2: dict(heat=79)}, (0, 581, 480, 640)),
        ({}, {1: dict(mastery=5)}, (0, 581, 480, 640)),
        ({}, {3: dict(weaponLv=4)}, (0, 581, 480, 640)),
    ]:
        setup(c, slots=slots, fleet=fleet)
        b = image(c)
        yield ImageChops.difference(a.crop(bounds), b.crop(bounds)).getbbox() is not None


@case("endless", "scope", "campaign")
def academy(c):
    for value in (9, 10, 12, 24, 36, 42, 99, 142, 777):
        setup(c, enemies=[foe(hp=1, reward=value)], playerBullets=[ordnance()])
        f = c.step()["fleet"]
        a = f["slots"][0]
        level = max(i for i in range(1, 11) if 6 * i * (i - 1) <= value)
        mastery = max(i for i in range(1, 7) if (i - 1) * (6 + 2 * i) <= value)
        leftover = value - (mastery - 1) * (6 + 2 * mastery)
        yield (f["level"], f["xp"]) == (
            level,
            0 if level == 10 else value - 6 * level * (level - 1),
        )
        yield (a["mastery"], a["xp"], a["kills"], f["reserve"]) == (
            mastery,
            0 if mastery == 6 else leftover,
            1,
            min(60, leftover) if mastery == 6 else 0,
        )
    setup(c, drops=[entity("a", "cache", reward=24), entity("b", "crystal")])
    f = c.step(1, 64)["fleet"]
    yield f["xp"] == 0 and f["slots"][1]["mastery"] == 3 and f["slots"][1]["weaponLv"] == 2
    yield f["slots"][0]["weaponLv"] == 1
    setup(c, enemies=[foe(reward=90, hp=20)])
    f = c.step(1, 32)["fleet"]
    yield f["xp"] == 0 and f["level"] == 1 and f["slots"][0]["xp"] == 0


@case("endless", "wingman")
def licensing(c):
    for key in (1024, 2048):
        setup(c, slots={0: dict(mastery=3)})
        s = c.step(1, key | 256)
        red = key == 1024
        a = s["fleet"]["slots"][0]
        yield (a["path"], a["heat"], a["reload"]) == (("red", 12, 8) if red else ("blue", 8, 6))
        yield s["playerBullets"][0]["damage"] == (35 if red else 26)
        yield c.step(1, 3072 - key)["fleet"]["slots"][0]["path"] == a["path"]
    setup(c, slots={0: dict(heat=90, lockout=9)}, fleet=dict(reserve=17))
    f = c.step(1, 8192)["fleet"]
    yield f["reserve"] == 9 and f["slots"][0]["heat"] == 39 and f["slots"][0]["lockout"] == 8
    yield c.step(2, 8192)["fleet"]["reserve"] == 9


@case("swept", "shock", "campaign")
def delayed(c):
    setup(c, enemies=[foe(hp=25, reward=17)], playerBullets=[ordnance("ember")])
    c.step(4)
    s = c.step(1, 64)
    f = s["fleet"]
    yield not s["enemies"] and f["slots"][2]["kills"] == 1 and f["slots"][1]["kills"] == 0
    yield (f["slots"][2]["xp"], f["slots"][1]["xp"], f["sync"]) == (7, 4, 5)
    setup(
        c,
        enemies=[foe(hp=5, reward=9)],
        playerBullets=[
            ordnance("pierce") | dict(y=340, vy=-220),
            ordnance("nova") | dict(id="late"),
        ],
    )
    f = c.step(1, 128)["fleet"]
    yield [a["kills"] for a in f["slots"]] == [0, 1, 0, 0] and f["slots"][3]["xp"] == 2
    setup(
        c,
        enemies=[foe(hp=100), foe(x=255, ident="chain", hp=9, reward=7)],
        playerBullets=[ordnance("spark")],
    )
    f = c.step()["fleet"]
    yield (f["slots"][3]["kills"], f["slots"][3]["xp"], f["slots"][0]["xp"]) == (1, 7, 1)


@case("corrupt", "save")
def invalid(c):
    setup(c)
    c.step(11, 512)
    for patch in [
        dict(active=4),
        dict(slots=[dict(fighter="nova")] * 4),
        dict(slots=[dict(fighter=x, heat=101) for x in DECK]),
    ]:
        yield rejects(c, dict(cmd="load_stage", stage=1, override=dict(fleet=patch)))
    h = dict(seed=19, ruleset="classic", mode="campaign", squad=DECK, loadout=DEFAULT)
    for squad in [DECK[:3], DECK[::-1], DECK[:3] + ["ghost"]]:
        yield rejects(c, dict(h, cmd="init", squad=squad))
    yield rejects(c, dict(h, cmd="replay", stage=1, inputs=[[0, 64], [2, 0]]))
    yield rejects(c, dict(cmd="step", frames=2, input=16384))


@case("record", "save", "corrupt")
def postcard(c):
    setup(
        c,
        SPECIAL,
        rules="classic",
        slots={3: dict(reload=3, heat=90)},
        enemies=[foe(hp=60)],
        playerBullets=[ordnance("echo", age=11)],
    )
    c.step(4, 512 | 128)
    data = c.rpc("export_save")["data"]
    after = c.step(16, 512 | 128)
    s = c.step(1, 256)
    # Season is commissioned only after the service desk. Keep W09 cross-ruleset.
    c.start(ruleset="classic" if getattr(c, "delivery_chapter", None) in (3, 6) else "season")
    c.rpc("import_save", data=json.loads(json.dumps(data, sort_keys=True)))
    yield c.step(16, 512 | 128) == after
    yield c.step(1, 256) == s and s["ruleset"] == "classic" and s["fleet"]["tags"] == 1
    data["payload"] = {}
    yield rejects(c, dict(cmd="import_save", data=data))


@case("legacy")
def replay(c):
    header = dict(
        seed=321,
        stage=1,
        ruleset="classic",
        mode="campaign",
        squad=DECK,
        port=15,
        revision=getattr(c, "reel_generation", 3),
        loadout=DEFAULT,
    )
    masks = [0] * 34 + [64] * 2 + [512] * 23 + [16] * 50 + [128] + [0] * 80
    reel = dict(header, inputs=list(map(list, enumerate(masks))))
    c.start()
    a = c.rpc("replay", **reel)
    c.start()
    b = c.rpc("replay", **reel)
    yield a["hashes"] == b["hashes"] and len(set(a["hashes"])) == len(masks)
    yield a["state"] == c.state() and a["state"]["ruleset"] == "classic"
    c.start(
        ruleset="classic",
        seed=321,
        header=dict(revision=getattr(c, "reel_generation", 3), port=15, squad=DECK),
    )
    for mask in masks:
        s = c.step(1, mask)
    yield s == a["state"] and s["fleet"]["tags"] == 2


@case("scope", "block", "campaign")
def premiums(c):
    for mode in ["campaign", "endless"]:
        for rules in ["season", "classic"]:
            setup(
                c,
                mode=mode,
                rules=rules,
                enemies=[foe(ident=str(i), hp=2, reward=2, elite=True) for i in range(3)],
                playerBullets=[ordnance("pierce")],
            )
            f = c.step()["fleet"]
            restricted = mode == "endless" and rules == "season"
            yield (f["level"], f["xp"], f["salvage"]) == ((1, 10, 4) if restricted else (2, 6, 0))
            a = f["slots"][1]
            yield (a["mastery"], a["xp"], a["kills"]) == (2, 0 if restricted else 8, 3)
    setup(
        c,
        mode="endless",
        rules="season",
        sandbox=False,
        wave=1,
        waveTick=159,
        fleet=dict(salvage=4, doctrine="harbor", reserve=7),
    )
    for _ in range(200):
        s = c.step(12)
        if s["wave"] > 1:
            break
    yield s["wave"] == 2 and s["fleet"]["salvage"] == 0 and s["fleet"]["reserve"] == 11


@case("wingman", "keep", "scope")
def doctrine(c):
    for path, key in [("storm", 1024), ("harbor", 2048)]:
        setup(c, slots={0: dict(mastery=3)}, fleet=dict(level=4))
        f = c.step(1, 16 | key)["fleet"]
        yield f["doctrine"] == path and f["slots"][0]["path"] == "none"
    for mode in ("campaign", "endless"):
        for rules in ("season", "classic"):
            setup(
                c,
                mode=mode,
                rules=rules,
                fleet=dict(level=4, doctrine="harbor"),
                enemies=[foe(hp=1, reward=9)],
                playerBullets=[ordnance("pierce")],
            )
            f = c.step()["fleet"]
            yield f["slots"][0]["xp"] == (4 if mode == "campaign" and rules == "season" else 2)
    setup(c, rules="season", fleet=dict(level=4, doctrine="storm", sync=14))
    s = c.step(1, 64 | 4096 | 256)
    yield s["fleet"]["slots"][1]["heat"] == 11
    yield sorted(x["damage"] for x in s["playerBullets"]) == [40, 46, 46, 46]


@case("gate")
def relay_gate(c):
    for rules in ("classic", "season"):
        for relay in (False, True):
            setup(
                c,
                rules=rules,
                phase="boss_fight",
                boss=dict(coreHp=665),
                enemyBullets=[entity(x=160, y=182)],
                playerBullets=[
                    shot(x=160, damage=140, name="left-shot") | dict(owner="pierce", relay=relay),
                    shot(damage=3000) | dict(owner="pierce", relay=True),
                ],
            )
            s = c.step(1, 64)
            yield s["boss"]["phaseIndex"] == 2 and s["boss"]["coreHp"] == 660
            yield s["fleet"]["sync"] == (4 if relay and rules == "season" else 0)
            yield not s["enemyBullets"] and not s["grazeCount"] and len(s["drops"]) == 1
            yield c.step(50, 128)["boss"]["coreHp"] == 660


@case("block")
def focused(c):
    setup(c, rules="season", lasers=[beam()], enemyBullets=[grazer()], fleet=dict(sync=20))
    s = c.step(10, 16 | 128)
    yield (s["fleet"]["sync"], s["grazeCount"], s["player"]["hp"]) == (24, 2, 5)
    setup(c, lasers=[beam(240, "warning")])
    s = c.step(7, 16 | 8 | 64)
    yield s["player"]["x"] == 254 and s["player"]["hp"] == 5 and s["fleet"]["sync"] == 0


@case("campaign")
def bounty(c):
    for k in ["standard", "bounty"]:
        setup(
            c,
            rules="season",
            threat=k,
            mode="endless",
            fleet=dict(salvage=4),
            enemies=[foe(hp=1, reward=7, elite=True)],
            playerBullets=[ordnance("pierce")],
        )
        f = c.step()["fleet"]
        yield (f["level"], f["xp"], f["slots"][0]["xp"]) == (
            (2, 2, 3) if k == "bounty" else (1, 7, 1)
        )


def convoy(c, seed, index):
    deck = (DECK, SPECIAL, DECK[::-1], SPECIAL[::-1])[index]
    mode = "campaign" if seed % 4 < 2 else "endless"
    threat = ("siege", "rush", "mirror", "swarm", "bounty")[(seed + index) % 5]
    port = 1 + (seed * 17 + index * 13) % 50
    setup(
        c,
        deck,
        rules="season",
        seed=seed,
        stage=1 + seed % 3,
        mode=mode,
        sandbox=False,
        port=port,
        threat=threat,
    )
    seen = set()
    owners = set()
    max_xp = 0
    for i in range(18):
        mask = (64 if i in (2, 6, 11, 15) else 0) | (512 if i in (3, 4, 7, 8) else 0)
        s = c.step(8, mask)
        f = s["fleet"]
        seen.add(f["active"])
        owners.update(a.get("owner", "") for a in s["playerBullets"])
        max_xp = max(max_xp, f["level"] - 1 + f["xp"])
    yield s["frame"] == 144 and s["player"]["hp"] > 0
    yield len(seen) == 4 and f["tags"] == 4 and f["active"] == 0
    yield set(deck) <= owners
    yield s["port"] == port and s["threat"] == threat and s["mode"] == mode
    yield max_xp > 0
    yield s["score"] > 0
    yield any(a["mastery"] > 1 or a["kills"] for a in f["slots"])
    yield bool(s["enemyBullets"])


@case("shock")
def part_refund(c):
    for rules in ("classic", "season"):
        setup(
            c,
            rules=rules,
            phase="boss_fight",
            boss={},
            fleet=dict(sync=28),
            enemyBullets=[entity(x=175, y=180)],
            playerBullets=[
                shot(x=160, damage=180, name="mount-a") | dict(owner="pierce", relay=True),
                shot(x=160, damage=180, name="mount-b") | dict(owner="pierce", relay=True),
            ],
        )
        s = c.step()
        yield s["fleet"]["sync"] == (30 if rules == "season" else 28)
        yield len(s["drops"]) == 1 and not s["enemyBullets"] and s["grazeCount"] == 0
