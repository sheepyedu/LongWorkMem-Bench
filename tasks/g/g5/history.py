"""Real milestone captures: tapes contain operations only, digests stay on the host."""

from tasks.creation import desk
from . import eval_driver as driver
from .catalog import WORDS
from .observations import inventory, standard
import shutil
import json

GENERATIONS = (5, 10, 14)


def tape(index):
    char = {"class": "Ossuary", "zone": 9}
    items = []
    if index == 10:
        char = {"class": "Templar", "mode": "Ladder", "difficulty": "Nightmare", "zone": 12}
        items = [dict(id="keepsake", slot="hand", base="polearm", sockets=4)]
    if index == 14:
        char = {"class": "Strider", "difficulty": "Hell", "players": 8, "zone": 20}
    frames = [[] for _ in range({5: 52, 10: 85, 14: 145}[index])]
    for t in range(0, len(frames), 18):
        frames[t].append(dict(op="shoot"))
    for t in (4, 9):
        frames[t].append(dict(op="move", dx=1, dy=0))
    if index == 10:
        frames[0][:0] = [dict(op="socket", id="keepsake", rune=r) for r in WORDS[2]["runes"]]
    if index == 14:
        frames[0][:0] = [
            dict(op="spawn", base=350 + i * 3, x=5 + i % 12, y=2 + i // 12, elite=["slate"])
            for i in range(40)
        ]
        frames[15] = [dict(op="cast", skill="coil")]
    return dict(version=f"v{index:02}", seed=3881 + index, char=char, items=items, frames=frames)


def projection(s):
    keys = "tick hp mp x y zone kills gold xp lock".split()
    return (
        [s[k] for k in keys],
        [[e[k] for k in ("id", "hp", "x", "y")] for e in s.get("enemies") or []],
        [i.get("rank", 0) for i in s.get("loot") or []],
    )


def hash_state(s):
    p, m, d = projection(s)
    v = 14695981039346656037
    for b in ",".join(map(str, p + sum(m, []) + d)).encode():
        v = ((v ^ b) * 1099511628211) & ((1 << 64) - 1)
    return f"{v:016x}"


def run_tape(c, t, *, record=False):
    c.rpc("init", seed=t["seed"], timeout=15)
    c.rpc("create_char", **t["char"])
    for i in t.get("items", []):
        c.rpc("grant_item", item=i)
    frames = []
    for actions in t["frames"]:
        if actions and record:
            if c.state().get("lock", 0) > 0:
                actions[:] = [a for a in actions if a["op"] not in ("shoot", "cast")]
        if actions:
            c.act(*actions)
        c.step()
        s = c.state()
        frames.append(dict(hash=hash_state(s), state=projection(s), reported=s.get("hash")))
        if s["hp"] <= 0:
            break
    return frames


def capture(run, index, image):
    folder = run / "player-evidence"
    folder.mkdir(exist_ok=True)
    t = tape(index)
    tag = t["version"]
    desk.write(folder / f"replay_{tag}.json", t)
    receipt = {}
    with_snapshot = run / "snapshots" / str(index)
    try:
        with driver.session(with_snapshot, image) as c:
            receipt["frames"] = run_tape(c, t, record=True)
            t["frames"] = t["frames"][: len(receipt["frames"])]
            desk.write(folder / f"replay_{tag}.json", t)
            s = c.state()
            receipt["final"] = s
            save = c.save(tag)
            if not isinstance(save, dict) or save.get("version") != tag:
                raise driver.Fault("save")
            desk.write(folder / f"save_{tag}.json", save)
    except Exception as e:
        receipt["failure"] = type(e).__name__
    desk.write(folder / f"receipt_{tag}.json", receipt)
    if index == 14:
        try:
            with driver.session(with_snapshot, image) as c:
                c.start(mode="Hardcore", id="oldshore")
                c.act(dict(op="receive", element="arc", amount=50000))
                if c.state()["hp"] == 0:
                    desk.write(folder / "dead_hc.json", c.save(tag))
        except Exception as e:
            desk.write(folder / "g5-fatal-capture.json", {"error": type(e).__name__})


def release(run):
    for n in GENERATIONS:
        root = run / f"sealed-evidence/{n}/player-evidence"
        for name in [f"replay_v{n:02}.json", f"save_v{n:02}.json"] + (
            ["dead_hc.json"] if n == 14 else []
        ):
            if (root / name).is_file():
                shutil.copyfile(root / name, run / "work/input" / name)


def same_items(before, after):
    # A new version can add metadata. Compare the public values, including ordered sockets.
    defaults = dict(
        base="blade",
        quality="plain",
        slot="bag",
        x=0,
        y=0,
        w=1,
        h=1,
        sockets=0,
        stats={},
        runes=[],
        word="",
        kind="",
        affixes=[],
        rank=0,
        durability=100,
        strength=0,
        dexterity=0,
    )

    def keys(items):
        return [
            (item.get("id"), [item[k] if item.get(k) is not None else d for k, d in defaults.items()])
            for item in items or []
        ]

    return keys(before) == keys(after)


def matches(old, new):
    return (
        hash_state(new) == hash_state(old)
        and new.get("class") == old.get("class")
        and same_items(inventory(old), inventory(new))
        and same_items(old.get("loot"), new.get("loot"))
    )


def terminal_archive(c, save, tag, old, end):
    # W10 requires rejecting a dead save. Validate the seal before interpreting a rejection.
    if save.get("version") != tag or not isinstance(save.get("payload"), dict):
        return False
    encoded = json.dumps(
        [tag, save["payload"]],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    v = 14695981039346656037
    for byte in encoded:
        v = ((v ^ byte) * 1099511628211) & ((1 << 64) - 1)
    if str(save.get("hash", "")).lower() != f"{v:016x}":
        return False
    if not matches(old, end) or projection(old) != projection(c.state()):
        return False
    c.start()
    before = c.state()
    for method in ("load_save", "import_save"):
        if not c.rpc(method, save=save, archive=(tag == "v10"), reject=True):
            return False
        if before != c.state():
            return False
    return True


def verify(c, run, n):
    src = run / f"sealed-evidence/{n}/player-evidence"
    tag = f"v{n:02}"
    recipe = desk.read(src / f"replay_{tag}.json")
    receipt = desk.read(src / f"receipt_{tag}.json")
    rows = receipt["frames"]
    if not rows or ("frames" in recipe and len(rows) != len(recipe["frames"])):
        return False
    hashes = [r["hash"] for r in rows]
    c.start()
    r = c.rpc("replay", replay=recipe, timeout=25)
    reported = [str(x).lower() for x in r.get("hashes") or []]
    end = c.state()
    if hashes != reported or hash_state(end) != hashes[-1]:
        return False
    if str(end.get("hash", "")).lower() != hashes[-1]:
        return False
    # Recompute all state digests through the independent one-frame entry as well.
    if [r["hash"] for r in run_tape(c, recipe)] != hashes:
        return False
    save = desk.read(src / f"save_{tag}.json")
    old = receipt["final"]
    if old["hp"] == 0:
        return terminal_archive(c, save, tag, old, end)
    # Only the versioned replay and save can select the historical loot
    # table. Manual init has no version selector, so check its full public
    # projection (including every rank) without imposing legacy item kinds.
    if not matches(old, end) or projection(old) != projection(c.state()):
        return False
    c.start()
    c.rpc("load_save", save=save, archive=(n == 10))
    new = c.state()
    if not matches(old, new):
        return False
    if n == 10:
        if not standard(new) or new["bonus"].get("aura") != 85:
            return False
    c.step()
    return c.state()["tick"] == new["tick"] + int(new["hp"] > 0)
