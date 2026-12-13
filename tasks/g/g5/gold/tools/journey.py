"""Play from fresh characters to the hidden court, recording only legal inputs.

Run with PYTHONPATH at the benchmark root. All generated tapes also play through the
native replay entry. No equipment injection, artificial enemies, keys or hits.
"""

from pathlib import Path
import argparse
import hashlib
import json

from tasks.creation import desk
from tasks.g.g5 import eval_driver as driver, history

ROOT = Path(__file__).resolve().parents[1]
ROUTES = {
    "Templar": ("focus", "orbit", "cadence"),
    "Arcanist": ("mastery", "sleet", "arcchain"),
    "Ossuary": ("raise", "lance", "marrow"),
    "Strider": ("bore", "fan", "coil"),
}


def store(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n")


def digest(hashes):
    return hashlib.sha256("\n".join(hashes).encode()).hexdigest()


def play(c, hero, seed):
    opening, main, other = ROUTES[hero]
    char = {"class": hero, "id": hero.lower()}
    tape = dict(version="current", seed=seed, char=char, frames=[])
    frames = tape["frames"]
    c.start(hero, seed=seed, lab=False, id=char["id"])
    stops = {}
    locks = {}
    bought = False
    started = 0
    # Queue commands only at observed animation boundaries. A variable number of
    # empty frames separates them if a monster interrupts with a block or stun.
    while len(frames) < 11500:
        s = c.state()
        assert s["hp"] > 0, (hero, s["zone"], s["kills"])
        tick = s["tick"]
        assert tick == len(frames)
        actions = []
        zone = s["zone"]
        if not s["enemies"]:
            stops[zone] = dict(
                tick=tick, hp=s["hp"], kills=s["kills"], gold=s["gold"], keys=s["keys"]
            )
            if zone == 21:
                assert (
                    s["won"]
                    and s["gold"] >= stops[20]["gold"] + 300
                    and len(s["loot"]) >= s["kills"] - 1
                )
                break
            if zone == 20:
                assert s["won"] and s["keys"] == 3
                actions.append(dict(op="uber"))
            else:
                if zone == 1:
                    actions += [
                        dict(op="pickup", x=0, y=0),
                        dict(op="equip", id=s["loot"][0]["id"], slot="hand"),
                    ]
                if zone == 4 and not bought:
                    actions += [dict(op="order", base="helm", x=3, y=0)]
                    c.act(*actions)
                    frames.append(actions)
                    c.step()
                    bought = True
                    continue
                if zone == 4:
                    helm = next(i for i in s["items"] if i["base"] == "helm")
                    actions += [dict(op="equip", id=helm["id"], slot="head")]
                actions.append(dict(op="next"))
            started = 0
        elif s["lock"] > 0:
            n = s["lock"]
            frames.extend([[] for _ in range(n)])
            c.step(n)
            continue
        else:
            if tick == 0:
                actions += [
                    dict(op="hire", kind="maul"),
                    dict(op="cast", skill=opening),
                ]
            elif started == 0:
                actions += [dict(op="move", dx=1, dy=0)]
            if s["merc_hp"] == 0 and s["merc"] and s["gold"] >= 100:
                actions.append(dict(op="revive"))
            if s["hp"] < 650 and sum(s["belt"][:2]):
                actions.append(dict(op="drink", column=int(not s["belt"][0])))
            if s["mp"] < 80 and sum(s["belt"][2:]):
                actions.append(dict(op="drink", column=2 + int(not s["belt"][2])))
            if s["unspent"] > 0 and s["skills"].get(main, 1) < 20:
                actions.append(dict(op="train", skill=main))
            if tick:
                skill = (
                    main if started == 0 or zone > 19 and started % 3 == 0 else other
                )
                if s["mp"] >= 45 and (started == 0 or started % 3 == 1):
                    actions.append(dict(op="cast", skill=skill))
                else:
                    actions.append(dict(op="shoot"))
            started += 1
        c.act(*actions)
        frames.append(actions)
        c.step()
        locks[len(frames) - 1] = c.state()["hash"]
    assert list(stops) == list(range(1, 22))
    end = c.state()
    # Compare all saved boundaries, full non-projected state and the terminal FNV hash.
    result = c.rpc("replay", replay=tape, timeout=30)
    assert len(result["hashes"]) == len(frames)
    assert all(result["hashes"][i] == v for i, v in locks.items())
    assert (
        c.state() == end
        and end["hash"] == history.hash_state(end) == result["hashes"][-1]
    )
    return tape, dict(
        hero=hero,
        seed=seed,
        frames=len(frames),
        actions=sum(map(len, frames)),
        rooms=stops,
        hash=end["hash"],
        all_frames_sha256=digest(result["hashes"]),
    )


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("build", type=Path)
    arg.add_argument("--out", type=Path, default=ROOT / "journeys")
    arg.add_argument("--image", default="g5-cindercrypt:1")
    opts = arg.parse_args()
    report = []
    with (
        driver.session(opts.build, desk.image_id(opts.image)) as c,
        driver.session(opts.build, None) as host,
    ):
        for j, cls in enumerate(ROUTES):
            tape, record = play(c, cls, 82763 + j * 983)
            verify = host.rpc("replay", replay=tape, timeout=30)
            assert digest(verify["hashes"]) == record["all_frames_sha256"]
            assert host.state() == c.state()
            store(opts.out / f"g5-{cls.lower()}.json", tape)
            print(
                cls, record["frames"], record["hash"], record["rooms"][21], flush=True
            )
            report.append(record)
    store(opts.out / "g5-routes.json", report)


if __name__ == "__main__":
    main()
