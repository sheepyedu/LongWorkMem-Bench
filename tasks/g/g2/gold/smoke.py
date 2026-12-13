"""Exercise the actual published Linux app, including automatic playback, without the SDK."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from time import monotonic, sleep

EXAMPLES = Path(__file__).resolve().parent / "examples"


def read(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


@contextmanager
def launch(binary, *args):
    environment = {**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
    proc = subprocess.Popen([str(binary), "--automation", *args], env=environment, text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    serial = 0

    def command(op, value=None):
        nonlocal serial
        serial += 1
        print(json.dumps(dict(id=serial, op=op, value=value)), file=proc.stdin, flush=True)
        if not select.select([proc.stdout], [], [], 12)[0]:
            raise TimeoutError(op)
        response = json.loads(proc.stdout.readline())
        if not response["ok"] or response["id"] != serial:
            raise RuntimeError(response.get("error", op))
        return response["data"]

    try:
        yield command, proc.pid
    finally:
        proc.stdin.close()
        try:
            code = proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        proc.stdout.close()
        if code != 0:
            raise RuntimeError(f"Game exited with {code}")


def frame_hash(state):
    frame = {k: state[k] for k in ("levelId", "ruleset", "phase", "entities", "stepCount", "undoDepth")}
    frame["entities"].sort(key=lambda p: p["id"])
    return sha256(json.dumps(frame, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def rss(pid):
    status = Path(f"/proc/{pid}/status").read_text()
    return int(next(row for row in status.splitlines() if row.startswith("VmRSS:")).split()[1]) * 1024


def verify(binary):
    routes, album = read("routes.json"), read("playthrough.json")
    observed = {}
    start = monotonic()
    with launch(binary, "--watch=" + str(EXAMPLES / "playthrough.json")) as (call, _):
        while len(observed) < len(routes) and monotonic() - start < 100:
            state = call("getState")
            if state["phase"] == "won":
                observed[state["levelId"]] = frame_hash(state)
            sleep(0.05)
    if list(observed.items()) != [(row["id"], row["finalHash"]) for row in routes]:
        raise RuntimeError("Automatic playback missed a win or produced a different state")
    duration = round(monotonic() - start, 2)

    samples = []
    with launch(binary, "--save=" + str(EXAMPLES / "foundry-turn-06.json")) as (call, pid):
        foundry = next(r for r in routes if r["id"] == "season_1")
        loaded = call("getState")
        if loaded["stepCount"] != 6 or loaded["levelId"] != foundry["id"]:
            raise RuntimeError("The release did not open the saved position")
        continued = call("runReplay", foundry["actions"][6:])
        if frame_hash(continued["state"]) != foundry["finalHash"]:
            raise RuntimeError("Mismatched continuation")
        # Use the public batch envelope so timings include the rule engine,
        # serialisation and one redraw per pack, with no physical input delay.
        batch = []
        for entry in album["replays"]:
            batch.extend([dict(op="loadLevel", value=entry["level"]),
                          dict(op="runReplay", value=entry["actions"], collect=True)])
        start = monotonic()
        cycles = 120
        for i in range(1, cycles + 1):
            answers = call("batch", batch)
            for trace, route in zip(answers, routes, strict=True):
                if (len(trace["hashes"]) != route["depth"] or trace["hashes"][-1] != route["finalHash"]
                        or frame_hash(trace["state"]) != route["finalHash"]):
                    raise RuntimeError(f"Divergence on cycle {i}")
            if i == 1 or i % 10 == 0:
                samples.append(dict(cycle=i, rssBytes=rss(pid)))
        seconds = round(monotonic() - start, 3)
    return dict(automaticPlayback=observed, watchSeconds=duration, saveTurn=6, saveContinuation="won",
                cycles=cycles, rooms=cycles * len(routes), moves=cycles * sum(r["depth"] for r in routes),
                batchSeconds=seconds, rss=samples)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]).resolve()), indent=2))
