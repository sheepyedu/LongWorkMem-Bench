"""Offline author delivery, followed by two independent replays of the sealed run."""

import argparse
import re
import shutil
import time
from pathlib import Path
from unittest.mock import patch

from tasks.creation import desk, live, run
from .. import acceptance, eval_driver, review, rubric, suite
from ..chart import PORTS, seal, sheet
from .build import COMPILE, HERE


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def deliver(source, resume=False):
    manifest = (
        desk.load(source, "g3")
        if resume
        else run.prepare(
            source, "g3", dict(mode="progressive"), dict(harness="manual"), resolve_image=True
        )
    )
    game = source / "work/game"
    logs = source.parent / "g3-builds"
    logs.mkdir(exist_ok=resume)

    def action(index, prompt):
        live.confirm_release(source, manifest)
        if index == 1:
            for p in (HERE / "game").iterdir():
                if p.suffix in {".cs", ".csproj", ".Config"}:
                    shutil.copyfile(p, game / p.name)
        ticket = (source / "work/input/ticket.md").read_text()
        port, rows = re.search(
            r"^BEGIN ROUTE (\d+)\n(.*?)^END ROUTE$", ticket, re.M | re.S
        ).groups()
        check(int(port) == index and rows == sheet(index), "Route mismatch")
        (game / f"route{index}.csv").write_text(rows)
        check(len(list(game.glob("route*.csv"))) == index, "Out-of-order release")
        t0 = time.perf_counter()
        result = live.execute(source, suite, desk.config_of(manifest), COMPILE)
        desk.write(logs / f"g3-port-{index:02}.json", result)
        check(result["status"] == 0, result["output"][-1200:])
        print(f"Installed {index} {PORTS[index - 1]} in {time.perf_counter()-t0:.2f}s", flush=True)
        return dict(edition="gold", district=index)

    with desk.lock(source):
        if resume:
            desk.verify(source, manifest)
            check(
                manifest["status"] == "running" and manifest["runtime"]["harness"] == "manual",
                "Only an in-progress Gold build can resume",
            )
            for p in (HERE / "game").iterdir():
                if p.suffix in {".cs", ".csproj", ".Config"}:
                    check(p.read_bytes() == (game / p.name).read_bytes(), "Author sources differ")
            # Rebuild a released but not yet sealed edition after an interrupted shell.
            # Never rewrite prior snapshots or edit the target list.
            for index in manifest["targets"]:
                if index <= manifest["sealed"]:
                    continue
                if manifest["turn"] < index:
                    desk.release(source, manifest)
                check(manifest["turn"] == index, "Unexpected release order")
                check(
                    (source / "work/input/ticket.md").read_text()
                    == suite.ticket(desk.config_of(manifest), index),
                    "Unexpected ticket",
                )
                first_tool = live.tool_count(source) + 1
                activity = action(index, None)
                desk.seal(
                    source,
                    manifest,
                    dict(activity, first_tool=first_tool, last_tool=live.tool_count(source)),
                )
            outcome = "complete"
        else:
            outcome = run.play(source, manifest, action)
        check(
            len(list((source / f"snapshots/{seal(6)}/input/telemetry_w06").iterdir())) == 7,
            "Missing support packet",
        )
        check(
            not (source / f"snapshots/{seal(6)+1}/input/telemetry_w06").exists(),
            "Support packet still on desk",
        )
        grade = run.finish(source, manifest, outcome)
        print("As delivered", grade["valid"], grade["total"], flush=True)
        check(grade["valid"], "Incomplete delivery")


def verify(root, resume=False):
    original, container, host = (root / n for n in ("g3-sealed", "g3-docker", "g3-host"))
    deliver(original, resume)
    t0 = time.perf_counter()
    docker = review.review(original, container)
    elapsed = time.perf_counter() - t0
    # Like acceptance.trusted_control, only reroute the author's game process.
    # The SDK, generation detection, startup preview and meter stay isolated.
    with patch.object(rubric, "session", lambda snap, image: eval_driver.session(snap, None)):
        direct = review.review(original, host)
    local = time.perf_counter() - t0 - elapsed
    rows = acceptance.table(container)
    check(rows == acceptance.table(host) and docker["review"] == direct["review"], "Replay drift")
    check(sum(list(rows.values())[:22]) == 65, "Partial deterministic credit")
    evidence = container / "g3-evidence"
    districts = desk.read(evidence / "districts.json")
    flights = desk.read(evidence / "flights.json")
    check(len(districts) == 50 and all(d["credit"] == 1 for d in districts.values()), "Districts")
    check(len(flights) == 32 and not any(r["adversary"]["gate"] for r in flights), "Adversary")
    check(flights == desk.read(host / "g3-evidence/flights.json"), "Pilot replay drift")
    measurement = desk.read(container / "performance.json")
    result = dict(
        release=docker,
        docker_seconds=elapsed,
        host_seconds=local,
        container=docker["review"],
        host=direct["review"],
        delta=direct["review"] - docker["review"],
        dimensions=desk.read(container / "grade.json")["dimensions"],
        checks=rows,
        pilots=desk.read(evidence / "PILOT_GAUNTLET.json"),
        routes=sum(len(d["rows"]) for d in districts.values()),
        meter=measurement,
        repeats={
            d.name: desk.read(d / "replay-performance.json")["fresh"]["seconds"]
            for d in (container, host)
        },
    )
    desk.write(root / "g3-validation.json", result)
    print("Verified", result["container"], result["dimensions"], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("new_directory", type=Path)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    path = args.new_directory.resolve()
    path.mkdir(parents=True, exist_ok=args.resume)
    verify(path, args.resume)
