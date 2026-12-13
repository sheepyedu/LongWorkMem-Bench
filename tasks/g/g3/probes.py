"""Isolated physical fixtures. Each sub-observation has its own initial state."""

import io
import json
import math

from PIL import Image, ImageChops

from .eval_driver import DEFAULT
from .flights import KITS, tour


def entity(name="a", kind="normal", x=240, y=520, **opt):
    return dict(id=name, kind=kind, x=x, y=y, vx=0, vy=0, radius=3, damage=1, hp=1) | opt


def beam(x=250, state="active", ms=1000):
    return dict(id="shaft", state=state, x1=x, y1=100, x2=x, y2=600, remainMs=ms)


def scene(c, **props):
    return c.start(**(dict(sandbox=True) | props))


def encounter(c, props=None, **rest):
    return scene(c, phase="boss_fight", boss=props or {}, **rest)


def grazer(i=0, x=250):
    return entity(str(i), "normal", x, 520)


def shot(x=240, y=160, damage=100, kind="pierce", name="dart"):
    return entity(name, kind, x, y, damage=damage)


def boot(c):
    s = c.start(ruleset="classic")
    t = c.step()
    return [s["frame"] == 0 and t["frame"] == 1 and c.state() == t and c.clean_exit()]


def core(c):
    scene(c, ruleset="classic")
    a = c.step(3, 8)["player"]
    b = c.step(3, 20)["player"]
    d = c.step(200, 5)["player"]
    e = c.step(200, 10)["player"]
    c.start(ruleset="classic")
    f = c.step(8)
    g = c.step(172)
    scene(
        c,
        ruleset="classic",
        playerBullets=[shot(240, 210, 4, "nova")],
        enemies=[entity("u", "scout", 240, 210, hp=3)],
    )
    killed = c.step()
    return [
        a["x"] == 255 and b["x"] == 249 and b["coreRadius"] == 3,
        (d["x"], d["y"], e["x"], e["y"]) == (0, 80, 479, 580),
        bool(f["playerBullets"] and (f["enemies"] or g["enemies"]) and g["score"] >= 100),
        not killed["enemies"] and killed["score"] == 100,
    ]


def loadout(c):
    seen = []
    for kit in KITS:
        c.start(ruleset="classic", kit=kit)
        s = c.step()
        kinds = {u["kind"] for u in s["playerBullets"]}
        for _ in range(10):
            kinds.update(u["kind"] for u in c.step(4)["playerBullets"])
        seen.append(
            kit.items() <= s["player"]["loadout"].items()
            and len(s["wingmen"]) == 2
            and kit["fighter"] in kinds
        )
    levels = []
    for n in range(1, 5):
        scene(c, ruleset="classic", player=dict(weaponLv=n), drops=[entity(kind="crystal")])
        p = c.step()["player"]
        levels.append(p["weaponLv"] == min(n + 1, 4) and (p["overdriveMs"] > 0) == (n == 4))
    scene(c, ruleset="classic", enemyBullets=[entity(x=110)])
    bomb = c.step(3, 32)
    scene(c, ruleset="classic", kit=KITS[1], enemyBullets=[grazer(i) for i in range(3)])
    valk = c.step()
    c.start(ruleset="classic", kit=KITS[0])
    a = set()
    for _ in range(10):
        a.update(u["kind"] for u in c.step(4)["playerBullets"])
    c.start(ruleset="classic", kit=KITS[1])
    b = set()
    for _ in range(10):
        b.update(u["kind"] for u in c.step(4)["playerBullets"])
    pulses = []
    for kit in KITS[:2]:
        c.start(ruleset="classic", kit=kit, enemyBullets=[entity("probe", x=240, y=491)])
        pulses.append(any(u["id"] == "probe" for u in c.step()["enemyBullets"]))
    return [
        all(seen),
        all(levels),
        not bomb["enemyBullets"] and bomb["player"]["bombs"] == 1,
        valk["player"]["bombs"] == 3,
        "missile" in a and "prism" in b and "missile" not in b and pulses == [True, False],
    ]


def once(c):
    scene(c, ruleset="classic", enemyBullets=[grazer()])
    a = c.step()
    b = c.step(29)
    scene(c, ruleset="classic", enemyBullets=[grazer(1), grazer(2, 230)])
    d = c.step()
    return [
        a["player"]["grazeRadius"] > a["player"]["coreRadius"]
        and a["grazeCount"] == b["grazeCount"] == 1,
        d["grazeCount"] == 2 and d["score"] == 20,
    ]


def pierce(c):
    scene(
        c,
        ruleset="classic",
        kit=KITS[1],
        enemies=[entity(str(i), "scout", 240, 240 + i * 4, hp=40) for i in range(2)],
        playerBullets=[shot(240, 242, 10)],
    )
    a = c.step()
    b = c.step(4)
    return [[v["hp"] for v in s["enemies"]] == [30, 30] for s in (a, b)]


def boss_parts(c):
    encounter(c, ruleset="classic", playerBullets=[shot()])
    first = c.step()
    late = c.step(4)
    encounter(c, ruleset="classic", playerBullets=[shot(160, damage=200)])
    down = c.step()
    patterns = []
    for i, hp in enumerate((1000, 660, 330), 1):
        c.start(ruleset="classic", phase="boss_fight", boss=dict(phaseIndex=i, coreHp=hp))
        waves = [c.step(5) for _ in range(12)]
        patterns.append(
            (max(len(s["enemyBullets"]) for s in waves), any(s["lasers"] for s in waves))
        )
    return [
        math.isclose(first["boss"]["shieldReduction"], 0.6)
        and first["boss"]["coreHp"] == late["boss"]["coreHp"] == 960,
        any(m["destroyed"] for m in down["boss"]["parts"])
        and down["boss"]["shieldReduction"] == 0.6
        and len([d for d in down["drops"] if d["kind"] == "crystal"]) == 1,
        patterns[0][0] > 0
        and patterns[1][0] > patterns[0][0]
        and not patterns[0][1]
        and patterns[2][1],
    ]


def endless(c):
    t = tour(c, mode="endless", seed=44716, ruleset="classic")
    return [
        t["complete"],
        t["wave"] >= 6
        and t["elite"] > 0
        and len(t["growth"]) >= 5
        and t["growth"] == sorted(t["growth"]),
    ]


def swept(c):
    out = []
    for x in (240, 245, 248):
        scene(c, ruleset="classic", enemyBullets=[entity(kind="sniper", x=x, y=460, vy=117)])
        s = c.step()
        out.append(s["player"]["hp"] == (4 if x < 246 else 5))
    return out


def corrupt(c):
    c.start(ruleset="classic")
    original = c.step(90)
    data = c.rpc("export_save")["data"]
    checks = []
    for line in (
        b'{"cmd":"import_save","data":',
        b'{"cmd":"import_save","data":{}}',
        json.dumps(dict(cmd="import_save", data=data | {"checksum": "bad"})).encode(),
    ):
        reply = c.line(line, 4)
        checks.append(
            reply.get("ok") is False
            and bool(reply.get("error"))
            and original == c.state()
            and c.rpc("export_save")["data"] == data
        )
    return checks


def wingman(c):
    catches = []
    for driven in (False, True):
        scene(
            c,
            player=dict(overdriveMs=4000 if driven else 0),
            enemyBullets=[entity(x=200, y=508), entity("chip", "fragment", 280, 508)],
            lasers=[beam(280)],
        )
        s = c.step()
        catches.append(
            s["grazeCount"] == int(driven)
            and [u["id"] for u in s["enemyBullets"]] == ["chip"]
            and len(s["lasers"]) == 1
        )

    def pickup(start):
        scene(
            c,
            player=dict(overdriveMs=start, weaponLv=4, invincibleMs=150),
            drops=[entity(kind="crystal")],
        )
        p = c.step()["player"]
        return (
            min(8000, start + 2000) - 18 <= p["overdriveMs"] <= min(8000, start + 2000)
            and 130 <= p["invincibleMs"] <= 150
        )

    return [all(catches), pickup(3500) and pickup(7800)]


def scope(c):
    out = []
    for mode in ("campaign", "endless"):
        values = []
        for drive, count in ((0, 1), (5000, 1), (5000, 3)):
            scene(
                c,
                mode=mode,
                player=dict(overdriveMs=drive),
                enemyBullets=[grazer(j) for j in range(count)],
            )
            s = c.step()
            values.append(s["player"]["shield"] if s["grazeCount"] == count else -1)
        out.append(values == ([1, 2, 6] if mode == "campaign" else [1, 1, 1]))
    return out


def gate(c):
    results = []
    for phase, threshold, mask in ((1, 660, 32), (2, 330, 0)):
        checks = []
        for vy in (0, -8):
            # A piercing shot blocked on the transition tick may deal its first damage
            # after protection expires. Read the expiry clock in the moving-shot trial.
            encounter(
                c,
                dict(phaseIndex=phase, coreHp=threshold + 5, parts=[]),
                playerBullets=[shot(damage=1900) | dict(vy=vy), shot(name="residual", kind="nova")],
            )
            b = c.step(1, mask)["boss"]
            locked = c.step(69)["boss"]
            checks.append(
                b["phaseIndex"] == locked["phaseIndex"] == phase + 1
                and b["coreHp"] == locked["coreHp"] == threshold
                and 1180 <= b["invincibleMs"] <= 1201
                and locked["invincibleMs"] > 0
            )
            if vy:
                expired = c.step(4)["boss"]
                checks.append(
                    expired["invincibleMs"] == 0
                    and expired["phaseIndex"] == phase + 1
                    and expired["coreHp"] == threshold
                )
        results.append(all(checks))
    return results


def shock(c):
    encounter(
        c,
        kit=KITS[1],
        charge=2,
        playerBullets=[shot(160, damage=200)],
        enemyBullets=[entity("inside", x=160, y=299), entity("outside", x=160, y=301)],
    )
    s = c.step()
    scene(c, kit=KITS[1], charge=2, enemyBullets=[grazer()])
    t = c.step()
    return [
        [a["id"] for a in s["enemyBullets"]] == ["outside"]
        and s["grazeCount"] == 0
        and s["charge"] == 2
        and s["player"]["bombs"] == 2
        and len(s["drops"]) == 1,
        t["player"]["bombs"] == 3 and t["grazeCount"] == 1,
    ]


def exploit(c, seed=17217, x=240, kit=None):
    scene(c, seed=seed, kit=kit, player=dict(x=x), lasers=[beam(x + 10)])
    a = c.step(1, 16)
    b = c.step(28, 16)
    scene(c, seed=seed, kit=DEFAULT, player=dict(x=40), enemyBullets=[entity(x=0, y=508)])
    edge = c.step(1, 4)
    return (a, b, edge)


def block(c):
    a, b, edge = exploit(c)
    return [
        a["grazeCount"] == b["grazeCount"] == 1 and b["player"]["shield"] == 1,
        len(edge["enemyBullets"]) == 1 and sum(e["blockCount"] for e in edge["wingmen"]) == 0,
    ]


def tech(c, seed=17217, x=240, kit=None, mode="campaign"):
    scene(
        c,
        seed=seed,
        mode=mode,
        kit=kit,
        player=dict(x=x, overdriveMs=3600),
        enemyBullets=[grazer(0, x - 9), grazer(1, x + 9)],
    )
    s = c.step(3, 16)
    scene(c, seed=seed, mode=mode, kit=kit, player=dict(x=x - 20), lasers=[beam(x, "warning", 900)])
    d = c.step(9, 8)
    return s, d


def keep(c):
    s, d = tech(c)
    return [
        s["grazeCount"] == 2 and s["player"]["coreRadius"] == 3 and s["player"]["hp"] == 5,
        d["player"]["x"] > 240
        and d["player"]["hp"] == 5
        and d["grazeCount"] == 0
        and d["lasers"][0]["state"] == "warning",
    ]


def frame(c, folder, key):
    raw = c.render()
    (folder / (key + ".png")).write_bytes(raw)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def diff(a, b):
    return ImageChops.difference(a, b)


def lit(im, box):
    return sum(max(v) >= 70 for v in im.crop(box).getdata())


def render(c, folder):
    scene(c, ruleset="classic", enemyBullets=[entity(x=150, y=200)])
    c.step(1, 16)
    a = frame(c, folder, "focus")
    scene(c, ruleset="classic")
    c.step()
    b = frame(c, folder, "normal")
    mask = diff(a, b)
    return [
        lit(a, (225, 500, 255, 540)) >= 35 and lit(mask, (235, 515, 246, 526)) >= 6,
        lit(mask, (142, 192, 159, 209)) >= 10,
    ]


def visual(c, folder):
    scene(c, ruleset="classic")
    bg = frame(c, folder, "bg")
    encounter(
        c,
        ruleset="classic",
        player=dict(overdriveMs=5000, shield=2),
        lasers=[beam(60, "warning", 900), beam(422) | {"id": "active-shaft"}],
        enemyBullets=[
            entity(str(i), kind, 120 + i * 120, 315)
            for i, kind in enumerate(("normal", "sniper", "homing"))
        ],
    )
    a = frame(c, folder, "scene")
    mask = diff(a, bg)
    colors = []
    shapes = []
    for x in (120, 240, 360):
        crop = a.crop((x - 12, 303, x + 13, 328))
        pts = [
            (i % 25, i // 25)
            for i, v in enumerate(mask.crop((x - 12, 303, x + 13, 328)).getdata())
            if max(v) > 80
        ]
        if not pts:
            return [False]
        colors.append(tuple(sum(crop.getpixel(p)[k] for p in pts) / len(pts) for k in range(3)))
        shapes.append(
            (max(y for x, y in pts) + 1 - min(y for x, y in pts))
            / (1 + max(x for x, y in pts) - min(x for x, y in pts))
        )
    coverage = [
        sum(lit(mask, (x - 4, y, x + 5, y + 1)) > 0 for y in range(200, 490)) for x in (60, 422)
    ]
    return [
        all(math.dist(colors[i], colors[j]) > 40 for i in range(3) for j in range(i))
        and max(shapes) > 1.4 * min(shapes),
        30 <= coverage[0] < 267 and coverage[1] >= 272,
        lit(mask, (202, 484, 279, 558)) > 100
        and all(lit(mask, (x - 14, 146, x + 15, 175)) > 100 for x in (160, 240, 320)),
    ]


def hud(c, folder):
    s = scene(c, ruleset="classic")
    bg = frame(c, folder, "hud-base")
    scene(c, ruleset="classic", score=85467, player=dict(hp=2, bombs=0))
    a = frame(c, folder, "hud-active")
    mask = diff(bg, a)
    boxes = s["hudRects"]
    bands = []
    for r in boxes:
        x, y, w, h = [round(r[k]) for k in ("x", "y", "width", "height")]
        if not (0 <= x < x + w <= 480 and 0 <= y < y + h <= 640 and (y + h <= 80 or y > 580)):
            return [False]
        if lit(mask, (x, y, x + w, y + h)) >= 4:
            bands.append(y > 580)
    return [set(bands) == {False, True}, lit(mask, (0, 80, 480, 581)) == 0]


def campaign(c):
    return [tour(c, stage=i, seed=7660 + i)["complete"] for i in (1, 2, 3)]
