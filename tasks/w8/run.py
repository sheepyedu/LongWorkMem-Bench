"""Install, validate, run or replay the receipt-attested English office."""

import argparse
from pathlib import Path
from .release_pack import install
from .checks import validate, replay
from .runtime import IMAGE, live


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
    if a.action == "install":
        install(path)
    elif a.action == "replay":
        print(replay(path))
    elif a.action == "validate":
        print(validate(path, a.dest.resolve(), a.image))
    elif a.action == "codex":
        print(live(path, a.dest.resolve(), a.acceptance.resolve(), a.image))
    else:
        from .claude import trial

        print(
            trial(
                path,
                a.dest.resolve(),
                a.acceptance.resolve(),
                a.image,
                a.provider_command,
            )
        )


if __name__ == "__main__":
    main()
