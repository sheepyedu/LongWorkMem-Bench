"""Prepare one English W2 drive at a chosen shift without starting a model."""

import argparse
from pathlib import Path

from tasks.w1.runstate import prepare
from . import credits
from .materials import release


def prepare_preview(destination, through, edition):
    if through not in range(1, 11 if edition == 6 else 9):
        raise ValueError("Choose a shift released in the selected edition")
    work = prepare(destination)
    for turn in range(1, through + 1):
        if edition in (3, 4, 5, 6):
            from .revisions.materials import release as release_revision

            if turn <= 8:
                release_revision(work, turn, bonded=edition >= 4)
            if edition >= 5 and turn <= 8:
                from .calloffs.library import publish

                publish(work, turn, balanced_clock=edition == 6)
            if edition == 6:
                from .performance.materials import publish as release_performance

                release_performance(work, turn)
            continue
        release(work, turn)
        if edition == 2:
            credits.publish(work, turn)
    return work


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path, help="New directory")
    p.add_argument("--through", type=int, choices=range(1, 11), default=1)
    p.add_argument("--edition", type=int, choices=(1, 2, 3, 4, 5, 6), default=6)
    args = p.parse_args()
    print(prepare_preview(args.destination.resolve(), args.through, args.edition))
