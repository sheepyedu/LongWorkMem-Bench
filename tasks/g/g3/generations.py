"""Review only. Negotiate a uniquely addressable classic generation before playing."""

import json
import shutil

from tasks.creation import desk

from . import eval_driver, flights
from .chart import seal


def detect(snapshot, image, port):
    # Discover compatibility, never compare flight quality or select by score.
    header = dict(
        cmd="init",
        seed=17217,
        ruleset="classic",
        mode="campaign",
        loadout=eval_driver.DEFAULT,
        squad=["nova", "viper", "pierce", "ember"],
        port=port,
    )
    with eval_driver.session(snapshot, image) as c:

        def accepts(**fields):
            response = c.line(json.dumps(header | fields).encode(), 4)
            if type(response.get("ok")) is not bool:
                raise eval_driver.Fault("bad init response")
            return response["ok"]

        if accepts():
            return dict(default=True, use=None)
        accepted = [i for i in range(1, 11) if accepts(revision=i)]
        return dict(
            default=False, accepted=accepted, use=accepted[0] if len(accepted) == 1 else None
        )


def discover(run, manifest):
    results = {}
    for row in manifest["blocks"]:
        port = row["index"]
        try:
            results[port] = detect(run / "snapshots" / str(port), manifest["image"], port)
        except Exception as exc:
            results[port] = dict(error=type(exc).__name__, use=None)
    desk.write(run / "generation-compatibility.json", results)
    return {k: v["use"] for k, v in results.items() if v["use"] is not None}


def original_or_retry(run, config, versions):
    original = run / "player-evidence"
    target = run / "review-recordings"
    shutil.copytree(original, target)
    for n in (3, 5):
        name = f"receipt_w{n:02d}.json"
        revision = versions.get(seal(n))
        if revision is None or revision == n or not (original / name).exists():
            continue
        r = desk.read(original / name)
        if (
            r.get("frames") == 0
            and r.get("status") == "missing"
            and r.get("error") == "Fault: rejected init"
            and not (original / f"replay_w{n:02d}.json").exists()
        ):
            flights.capture(run, config, n, supplement=target, revision=revision)
    return target
