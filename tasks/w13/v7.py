"""Pin the DS1017 model before loading the execution, audit and scoring modules."""

import runpy
import sys
from pathlib import Path
from ds1017 import pin, DEPLOYMENT


def main():
    pin()
    from abc_v7.transport import install

    install()
    mode = sys.argv.pop(1)
    if mode not in ("offline", "runner", "audit", "intervene"):
        raise SystemExit("unsupported stage")
    if mode != "offline":
        from abc_v7.offline import source
        from wallguard.abc_client import digest, UPSTREAM
        from wallguard.audit import require, MODEL
        from wallguard.experiment import load

        base = Path(sys.argv[1])
        gate = load(base / "offline.json")
        require(
            gate["source"] == source()
            and gate["model"] == UPSTREAM.model == MODEL == DEPLOYMENT,
            "gate drift",
        )
        if mode != "audit":
            require(
                gate["exe"] == digest(Path(sys.argv[2]))
                and load(base / "probe.json")["model"] == MODEL,
                "preflight drift",
            )
    runpy.run_module("abc_v7." + mode, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
