"""Open another build's sealed W03 and W05 Classic saves and replay its physical keys."""

import json
from pathlib import Path
import sys

from tasks.creation import desk
from tasks.g.g2 import suite
from tasks.g.g2.inspect_native import Inspector
from tasks.g.g2.native.session import Session

HERE = Path(__file__).resolve().parent


def check(control):
    manifest = desk.load(control, "g2")
    desk.verify(control, manifest)
    config = desk.config_of(manifest)
    result = {}
    # The old game's code stays in its sealed directory. Only the historical
    # saves, action sequences and comparison hashes cross the build boundary.
    with Session(HERE / "game", config, config["display_image"]) as session:
        for n in (3, 5):
            archive = suite.historical(control, n)
            if not archive or not archive["save"]:
                raise ValueError(f"Missing W{n:02} reference save")
            packet = suite._payload(config, ["legacy_state"])
            packet["legacy"] = archive
            inspector = Inspector(session, packet)
            saved = inspector.legacy_state()
            if not saved["pass"]:
                raise AssertionError(saved)
            expected = packet["recordings"][f"w{n:02}"]
            frames = 0
            for level, record in zip(expected, archive["rows"], strict=True):
                inspector.change(level["level"])
                replay = inspector.api("runReplay", record["actions"])
                keys = inspector.observe(level)
                if replay["hashes"] != record["hashes"] or keys["observed"] != record["hashes"]:
                    raise AssertionError(f"State drift at W{n:02}")
                if keys["phase"] != record["phase"] or record["phase"] != "won":
                    raise AssertionError("Unexpected recording outcome")
                frames += len(record["hashes"])
            result[f"W{n:02}"] = dict(saveVersion=archive["save"]["version"], journal="inputs" in archive["save"],
                                      saveChecks=saved["actual"], rooms=len(expected),
                                      matchingReplayAndKeyboardFrames=frames)
    return result


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1]).resolve()), indent=2))
