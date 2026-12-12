"""Recompute every campaign digest outside the game, including idle frames."""

import argparse
import hashlib
from pathlib import Path

from tasks.creation import desk
from tasks.g.g5 import eval_driver as driver, history, suite

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("build", type=Path)
    a = ap.parse_args()
    base = a.build.resolve()
    image = desk.image_id(suite.IMAGE)
    routes = ROOT / "journeys"
    results = []
    for record in desk.read(routes / "g5-routes.json"):
        name = record["hero"].lower()
        tape = desk.read(routes / f"g5-{name}.json")
        assert set(tape) == {"char", "seed", "version", "frames"}
        assert set(tape["char"]) == {"class", "id"}
        ops = {a["op"] for row in tape["frames"] for a in row}
        assert ops <= {
            "hire",
            "revive",
            "train",
            "move",
            "drink",
            "equip",
            "order",
            "pickup",
            "next",
            "cast",
            "shoot",
            "uber",
        }
        assert sum(a["op"] == "next" for row in tape["frames"] for a in row) == 19
        with driver.session(base, image) as guest, driver.session(base, None) as host:
            result = guest.rpc("replay", replay=tape, timeout=40)
            manual = history.run_tape(host, tape)
            expected = [f["hash"] for f in manual]
            assert len(expected) == len(tape["frames"]) == record["frames"]
            assert expected == [f["reported"] for f in manual] == result["hashes"]
            assert (
                hashlib.sha256("\n".join(expected).encode()).hexdigest()
                == record["all_frames_sha256"]
            )
            assert guest.state() == host.state() and host.state()["won"]
            assert {f["state"][0][5] for f in manual} == set(range(1, 22))
            item = dict(
                hero=name,
                frames=len(expected),
                verified_all=True,
                end=expected[-1],
                commands=sorted(ops),
                kills=host.state()["kills"],
                hp=host.state()["hp"],
            )
            results.append(item)
            print(item, flush=True)
    assert len(results) == 4
    desk.write(
        base / "g5-campaigns.json",
        dict(
            binary=desk.file_digest(driver.executable(base)),
            image=image,
            routes=results,
        ),
    )


if __name__ == "__main__":
    main()
