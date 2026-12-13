"""Compare completed and partial C5 runs using the original scorer."""

import argparse
from pathlib import Path

from .nightline import records, replay


COLUMNS = ("Run", "Provider", "Model", "Status", "Shifts", "Score", "New",
           "Continued", "Regression", "Seconds", "Tokens")


def summarize(root, *, verify=False):
    run, manifest = records(root)
    status = run["status"]
    total = None
    tracks = {}
    if status == "complete":
        score = replay(root, verify=verify)
        total, tracks = score["total"], score["tracks"]
    return (root.name, run["provider"], run["model"], status,
            f'{manifest["sealed"]}/{run["shifts"]}', total, tracks.get("new"),
            tracks.get("continued"), tracks.get("regression"), run.get("elapsedSeconds"),
            run.get("usage", {}).get("totalTokens"))


def markdown_row(values):
    cells = (str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")
             if value is not None else "—" for value in values)
    return "| " + " | ".join(cells) + " |"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path, metavar="RUN")
    parser.add_argument("--verify", action="store_true",
                        help="regrade each complete run and compare all scored checks")
    args = parser.parse_args(argv)
    rows = [summarize(root.resolve(), verify=args.verify) for root in args.runs]
    print(markdown_row(COLUMNS))
    print(markdown_row(["---"] * len(COLUMNS)))
    for row in rows:
        print(markdown_row(row))


if __name__ == "__main__":
    main()
