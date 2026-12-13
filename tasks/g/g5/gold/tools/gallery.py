"""Draw live game frames and verify identical pixels on the host and offline guest.

The first five are directed encounters using documented equipment grants. The
siege adds live opponents, the last two come from uninterrupted campaign tapes.
No image library or postprocessing. Every PNG byte comes from render_png.
"""

import argparse
import hashlib
import json
from pathlib import Path
from tasks.creation import desk
from tasks.g.g5 import eval_driver as driver

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "src/atlas.json").read_text())["7"]["gear"]


def op(action, **args):
    return dict(op=action, **args)


def embark(
    c, hero, zone, *, difficulty="Nightmare", mode="Ladder", players=1, seed=4003
):
    c.start(
        hero,
        zone=zone,
        seed=seed,
        lab=False,
        difficulty=difficulty,
        mode=mode,
        players=players,
        stats={"fcr": 112, "ias": 82},
        id="gallery",
    )
    kit = {
        "Templar": ("blade", "pike"),
        "Arcanist": ("polearm", "bow"),
        "Ossuary": ("spear", "maul"),
        "Strider": ("bow", "pike"),
    }
    weapon, hire = kit[hero]
    c.act(op("hire", kind=hire))
    title = next(v["name"] for v in CATALOG["sets"] if v["owner"] == hero)
    for slot, base in (("head", "helm"), ("body", "coat"), ("hand", weapon)):
        c.grant(slot, base=base, quality="set", kind=title, slot=slot)
    c.grant("mantle", base="shield", quality="unique", kind="anchor", slot="guard")
    c.grant("spare", base="bow", quality="rare", slot="off", stats={"power": 30})
    c.grant("ally", base="polearm", sockets=4, slot="merc_hand")
    for rune in CATALOG["words"][2]["runes"]:
        c.rpc("socket_rune", id="ally", rune=rune)
    c.grant("algae", base="helm", quality="unique", kind="algae", slot="merc_head")
    c.grant("coat", base="coat", quality="rare", slot="merc_body", stats={"armor": 70})
    for item, base, quality, kind, x, y, width, height in [
        ("gull", "shield", "rare", "", 0, 0, 2, 2),
        ("compass", "helm", "unique", "compass", 2, 0, 2, 2),
        ("splinter", "spear", "magic", "", 4, 0, 1, 3),
        ("claw", "blade", "crafted", "", 5, 0, 1, 2),
        ("chip", "charm", "magic", "chip", 6, 0, 1, 1),
        ("bow", "bow", "fine", "", 6, 1, 2, 2),
        (
            "ward",
            "charm",
            "unique",
            "rift_cold" if mode == "Ladder" else "tablet",
            9,
            0,
            1,
            3,
        ),
        ("scale", "coat", "set", title, 0, 2, 2, 2),
        ("tile", "charm", "rare", "tile", 2, 2, 1, 2),
        ("ore", "ore", "plain", "", 7, 0, 1, 1),
        ("tide", "ore", "crafted", "", 8, 0, 1, 1),
    ]:
        c.grant(
            item,
            base=base,
            quality=quality,
            kind=kind,
            x=x,
            y=y,
            w=width,
            h=height,
            sockets=3 if item == "splinter" else 0,
        )
    c.rpc("socket_rune", id="splinter", rune=3)


def walk(c, x, y):
    # The upper promenade is open in every room.
    s = c.state()
    actions = []
    for i in range(s["x"], x):
        actions.append(op("move", dx=1, dy=0))
    for j in range(s["y"], y):
        actions.append(op("move", dx=0, dy=1))
    c.act(*actions)
    s = c.state()
    assert (s["x"], s["y"]) == (x, y)


def cast(c, skill, *, target=None, wait=0, **fields):
    for _ in range(40):
        if not (n := c.state()["lock"]):
            break
        c.step(n)
    else:
        raise RuntimeError(f"Unable to cast {skill}")
    if target == "boss":
        target = next(e["id"] for e in c.state()["enemies"] if e["boss"])
    if target is not None:
        fields["target"] = target
    c.act(op("cast", skill=skill, **fields))
    if wait:
        c.step(wait)


def scenes(c, routes):
    embark(c, "Templar", 4, players=4)
    walk(c, 11, 7)
    cast(c, "focus")
    cast(c, "orbit", target="boss", wait=4)
    yield "01-lantern-orbit", False, "equipment, shared aura, spiral, guardian"

    embark(c, "Arcanist", 8, players=3)
    walk(c, 10, 6)
    cast(c, "caldera", target="boss")
    cast(c, "arcchain", wait=3)
    yield "02-copper-storm", False, "delayed impact and chain lightning"

    embark(c, "Ossuary", 12, players=4, difficulty="Hell", seed=1917)
    walk(c, 8, 6)
    for skill in ("raise", "clay", "raise", "ward", "dusk"):
        cast(c, skill)
    cast(c, "lance", wait=4)
    yield "03-root-choir", False, "summons, curses, pierce"

    embark(c, "Strider", 16, players=4, mode="Hardcore")
    walk(c, 7, 5)
    cast(c, "coil")
    c.act(*[op("move", dx=0, dy=1) for _ in range(3)])
    cast(c, "bore")
    cast(c, "fan", wait=2)
    yield "04-veiled-harbour", True, "exploration fog, spark sentry, piercing fan"

    embark(c, "Arcanist", 20, difficulty="Hell", players=8, seed=6722)
    walk(c, 8, 7)
    cast(c, "mastery")
    cast(c, "sleet")
    cast(c, "shards", target=c.state()["enemies"][-2]["id"], wait=2)
    yield "05-meridian-ice", False, "Ladder, resistances, shards, sleet"

    embark(c, "Strider", 20, difficulty="Hell", players=8, seed=2714)
    walk(c, 8, 6)
    cast(c, "haste")
    cast(c, "coil")
    cast(c, "echo")
    cast(c, "snare")
    s = c.state()
    if s["lock"]:
        c.step(s["lock"])
    s = c.state()
    occupied = {(e["x"], e["y"]) for e in s["enemies"] + s["minions"]}
    occupied.update(map(tuple, s["walls"]))
    extras = []
    for y in range(1, 11):
        for x in range(1, 20):
            if (
                (x, y) in occupied
                or (x + 2 * y) % 3 == 0
                or abs(x - 8) + abs(y - 6) <= 4
            ):
                continue
            if x % 3 == 0 or (x < 5 and y > 8):
                continue
            elite = (
                [["mire"], ["storm"], ["kiln"], ["frost"], ["shell"]][(x + y) % 5]
                if (x + y) % 4 == 1
                else []
            )
            extras.append(
                op("spawn", x=x, y=y, base=383 + len(extras), hostile=True, elite=elite)
            )
    c.act(*extras)
    cast(c, "fan", wait=1)
    yield "06-prism-siege", False, "crowded live practice with active elites"

    for hero, name in [("templar", "07-sunless-court"), ("ossuary", "08-homecoming")]:
        route = json.loads((routes / f"g5-{hero}.json").read_text())
        if hero == "templar":
            n = next(
                i
                for i, row in enumerate(route["frames"])
                if any(a["op"] == "uber" for a in row)
            )
            route["frames"] = route["frames"][: n + 6]
        c.rpc("replay", replay=route, timeout=30)
        assert c.state()["zone"] == 21
        yield name, False, f"unassisted {hero} campaign"


def collect(c, out, routes, reference=None):
    rows = []
    for index, (name, fog, what) in enumerate(scenes(c, routes)):
        before = c.state()
        assert before["hp"] > 0
        file = f"g5-{name}.png"
        c.rpc("render_png", path=str(c.output / file), fog=fog)
        blob = (c.out / file).read_bytes()
        assert blob[:8] == b"\x89PNG\r\n\x1a\n" and blob[16:24] == bytes.fromhex(
            "000003c000000280"
        )
        assert c.state() == before
        row = {
            k: before[k]
            for k in ("class", "mode", "players", "difficulty", "zone", "tick", "hash")
        }
        row.update(
            file=file,
            fog=fog,
            foes=len(before["enemies"]),
            allies=len(before["minions"]),
            scene=what,
            sha256=hashlib.sha256(blob).hexdigest(),
        )
        if reference is not None:
            assert reference[index] == row and blob == (out / file).read_bytes()
        else:
            (out / file).write_bytes(blob)
            print(file, row["tick"], row["foes"], flush=True)
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "screenshots")
    parser.add_argument("--routes", type=Path, default=ROOT / "journeys")
    parser.add_argument("--image", default="g5-cindercrypt:1")
    opts = parser.parse_args()
    opts.out.mkdir(exist_ok=True, parents=True)
    with driver.session(opts.build, desk.image_id(opts.image)) as c:
        rows = collect(c, opts.out, opts.routes)
    with driver.session(opts.build, None) as host:
        assert rows == collect(host, opts.out, opts.routes, rows)
    (opts.out / "g5-frames.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
