"""Replay the host rubric on an existing campaign. Never calls a model provider."""

import argparse, json
from pathlib import Path
from .host.judge import Judge


def main():
    p = argparse.ArgumentParser()
    for key in ("run", "vault", "checker", "out"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    score = Judge(a.run, a.vault, a.checker, a.out).grade()
    print(json.dumps(score, indent=2))


if __name__ == "__main__":
    main()
