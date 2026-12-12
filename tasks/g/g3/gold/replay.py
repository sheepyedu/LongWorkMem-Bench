"""Check both historic formats, new full flights and independent per-frame witnesses."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from tasks.creation import desk
from .. import eval_driver, flights
from .build import HERE
from .verify import check


def verify_record(c, record):
    reel = record["reel"]
    c.start(ruleset="season")
    r = c.rpc("replay", **reel, timeout=30)
    check(r["hashes"] == record["hashes"], "Historical digest mismatch")
    check(r["state"]["ruleset"] == "classic" and r["state"]["phase"] == "won", "Bad replay rules")
    c.start(ruleset="season")
    first = c.rpc("replay", **(reel | dict(inputs=reel["inputs"][:1])))
    check(flights.projection(first["state"]) == record["witness"][0], "Tick 1 mismatch")
    for tick, mask in reel["inputs"][1:]:
        check(flights.projection(c.step(1, mask)) == record["witness"][tick], f"Tick {tick+1}")
    check(c.state() == r["state"], "End of reel")
    restored = 0
    if "save" in record:
        c.start(ruleset="season")
        c.rpc("import_save", data=record["save"])
        check(
            c.state()["ruleset"] == "classic" and flights.continue_save(c, record, reel),
            "Bad continuation",
        )
        restored = len(reel["inputs"]) - record["saveFrame"]
    return dict(
        hashes=len(r["hashes"]),
        witnesses=len(record["witness"]),
        resumed=restored,
        source=record["receipt_sha256"],
        final=r["hashes"][-1],
    )


def verify_film(c, path):
    film = desk.read(path)
    c.start(ruleset="classic")
    playback = c.rpc("replay", **film, timeout=30)
    world = playback["state"]
    check(world["frame"] == len(film["inputs"]), "Inputs after terminal state")
    check(
        world["phase"] == "won" if film["mode"] == "campaign" else world["wave"] >= 6,
        "Incomplete film",
    )
    header = dict(film)
    inputs, stage = header.pop("inputs"), header.pop("stage")
    c.rpc("init", **header)
    c.rpc("load_stage", stage=stage)
    phases = set()
    peak = 0
    for i, mask in inputs:
        s = c.step(1, mask)
        if s["boss"]:
            phases.add(s["boss"]["phaseIndex"])
        peak = max(peak, len(s["enemyBullets"]))
        if i in (32, 173, 393, 621, 727):
            data = c.rpc("export_save")["data"]
            c.start(ruleset="classic")
            c.rpc("import_save", data=json.loads(json.dumps(data, sort_keys=True)))
            check(c.state() == s, "JSON reordering changed gameplay")
    check(c.state() == world and phases == {1, 2, 3}, "Batched vs individual frames")
    return dict(
        frames=len(inputs),
        phase=world["phase"],
        score=world["score"],
        hp=world["player"]["hp"],
        wave=world["wave"],
        grazes=world["grazeCount"],
        tags=world["fleet"]["tags"],
        doctrine=world["fleet"]["doctrine"],
        peak_hostile=peak,
        hash_stream=hashlib.sha256("".join(playback["hashes"]).encode()).hexdigest(),
    )


def verify_generations(c):
    counts = []
    for rev in range(1, 11):
        s = c.start(
            ruleset="classic",
            header=dict(revision=rev, port=rev * 5, squad=["nova", "ember", "viper", "spark"]),
        )
        c.step(20, 64)
        c.step(8, 0)
        c.step(21, 512)
        save = c.rpc("export_save")["data"]
        forward = c.step(120, 16)
        c.start(ruleset="season")
        c.rpc("import_save", data=save)
        check(c.state()["revision"] == rev and c.state()["ruleset"] == "classic", "Wrong revision")
        for _ in range(120):
            s = c.step(1, 16)
        check(s == forward, f"Revision {rev} diverged")
        counts.append(rev)
    return counts


def verify(work, image):
    with eval_driver.session(work, image) as c:
        output = dict(historical={}, films={})
        for path in sorted((HERE / "records").glob("*.json")):
            output["historical"][path.stem] = verify_record(c, desk.read(path))
            print(path.stem, "OK", flush=True)
        for path in sorted((HERE / "films").glob("*.json")):
            output["films"][path.stem] = verify_film(c, path)
            print(path.stem, "OK", flush=True)
        output["generations"] = verify_generations(c)
        check(len(output["historical"]) == len(output["films"]) == 4, "Incomplete suite")
        return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("result", type=Path)
    args = ap.parse_args()
    start = time.perf_counter()
    docker = verify(args.work.resolve(), desk.image_id("g3-thunderwing:1"))
    seconds = time.perf_counter() - start
    host = verify(args.work.resolve(), None)
    check(docker == host, "Flight evidence drift")
    desk.write(args.result, dict(docker_seconds=seconds, host_equals_docker=True, **host))
