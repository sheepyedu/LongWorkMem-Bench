"""Reproduce the historical PR inventory from a local clone. No online calls at runtime."""
import argparse
import json
from pathlib import Path
import re
import subprocess

FIRST = "556a3529bd8c68824634eecd84fdc78b07b504f1"
LAST = "dd3a2e1fe3efab76fbc085285e9666194824cceb"
UPSTREAM = "https://github.com/saleor/saleor"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True)


def extract(repo):
    baseline = git(repo, "rev-parse", FIRST + "^1").strip()
    log = git(repo, "-c", "diff.renames=false", "log", "--first-parent", "--reverse",
              "--format=@%H%x09%P%x09%as%x09%an%x09%s", "--numstat",
              "--diff-merges=first-parent", "--no-renames", f"{baseline}..{LAST}")
    records = []
    for line in log.splitlines():
        if line.startswith("@"):
            sha, parents, date, author, title = line[1:].split("\t", 4)
            numbers = re.findall(r"(?:\(#|pull request #)(\d+)", title)
            record = dict(commit=sha, parent=parents.split()[0], date=date, title=title,
                          author=author, pr=int(numbers[-1]) if numbers else None,
                          paths=[], insertions=0, deletions=0)
            records.append(record)
        elif line:
            added, removed, path = line.split("\t", 2)
            record["paths"].append(path)
            record["insertions"] += int(added) if added != "-" else 0
            record["deletions"] += int(removed) if removed != "-" else 0
    assert records[0]["commit"] == FIRST and records[-1]["commit"] == LAST
    prev = baseline
    personal = []
    for row in records:
        if row["parent"] != prev:
            raise ValueError("first-parent chain is incomplete")
        prev = row["commit"]
        if row["pr"] and "[bot]" not in row["author"]:
            personal.append(row["pr"])
    if len(set(personal)) != 240:
        raise ValueError("unexpected number of human PRs")
    return dict(upstream=UPSTREAM, first_parent=baseline, last=LAST, human_prs=personal, commits=records)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.write_text(json.dumps(extract(args.checkout), indent=2, ensure_ascii=False)+"\n")
