"""Prepare one English W2 drive at a chosen shift without starting a model."""

import argparse
from pathlib import Path

from tasks.w1.runstate import prepare
from . import credits
from .materials import release


def prepare_preview(destination, through, edition):
    work = prepare(destination)
    for turn in range(1, through + 1):
        if edition in (3, 4, 5):
            from .revisions.materials import release as release_revision

            release_revision(work, turn, bonded=edition >= 4)
            if edition == 5:
                from .calloffs.library import publish

                publish(work, turn)
            continue
        release(work, turn)
        if edition == 2:
            credits.publish(work, turn)
    return work


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path, help="New directory")
    p.add_argument("--through", type=int, choices=range(1, 9), default=1)
    p.add_argument("--edition", type=int, choices=(1, 2, 3, 4, 5), default=5)
    args = p.parse_args()
    print(prepare_preview(args.destination.resolve(), args.through, args.edition))
