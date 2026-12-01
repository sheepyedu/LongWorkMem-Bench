"""Install, validate, run or replay the receipt-attested English office."""

import argparse, sys
from pathlib import Path
from ..v21 import run as previous
from ..v21.run import score, replay, fingerprint, IMAGE, CONTEXT
from .office import MATERIAL, SCORING, INTERFACE, TOOLS, init, release, dispatch, seal
from .materials import install, identity


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="action", required=True)
    for op in ("install", "validate", "codex", "claude", "replay"):
        p = subs.add_parser(op)
        p.add_argument("path", type=Path)
        if op in ("validate", "codex", "claude"):
            p.add_argument("dest", type=Path)
            p.add_argument("--image", default=IMAGE)
        if op in ("codex", "claude"):
            p.add_argument("acceptance", type=Path)
        if op == "claude":
            p.add_argument("--provider-command", nargs=argparse.REMAINDER)
    a = cli.parse_args()
    path = a.path.resolve()
    io = sys.modules[__name__]
    if a.action == "install":
        install(path)
    elif a.action == "replay":
        print(replay(path))
    elif a.action == "validate":
        print(previous.validate(path, a.dest.resolve(), a.image, edition=io))
    elif a.action == "codex":
        print(
            previous.live(
                path, a.dest.resolve(), a.acceptance.resolve(), a.image, edition=io
            )
        )
    else:
        from ..v21.claude import trial

        print(
            trial(
                path,
                a.dest.resolve(),
                a.acceptance.resolve(),
                a.image,
                a.provider_command,
                edition=io,
            )
        )


if __name__ == "__main__":
    main()
