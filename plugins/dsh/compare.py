"""Compare completed and partial C5 runs using the original scorer."""

import argparse
from pathlib import Path

from tasks.c5.grade import grade
from tasks.c5.scenario import read


COLUMNS = ("Run", "Provider", "Model", "Status", "Shifts", "Score", "New",
           "Continued", "Regression", "Seconds", "Tokens")


def summarize(root, *, verify=False):
    run = read(root / "dsh/run.json")
    if run["task"] != "c5":
        raise ValueError(f"{root} is outside the C5 benchmark")
    manifest = read(root / "manifest.json")
    status = run["status"]
    total = None
    tracks = {}
    if status == "complete":
        score = grade(root, run["image"])
        if verify and grade(root, run["image"]) != score:
            raise ValueError(f"C5 offline regrade differs for {root}")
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
