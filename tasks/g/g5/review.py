"""Re-evaluate a closed score/1 run on a separate copy. Never run player code on the host."""

from pathlib import Path
import argparse
import shutil

from tasks.creation import desk, grading
from . import suite, acceptance


def copy_closed(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if target.exists() or source in target.parents:
        raise ValueError("Choose a fresh output directory outside the original run")
    m = desk.read(source / "manifest.json")
    if (
        m["task"],
        m["status"],
        m["material_version"],
        m["scoring_version"],
        m["sealed"],
    ) != ("g5", "complete", "cindercrypt-en/1", "cindercrypt-score/1", 18):
        raise ValueError("Expected a complete G5 score/1 record")
    desk.verify(source, m)

    def ignore(path, entries):
        return {"g5-cache"} if Path(path) == source else set()

    shutil.copytree(source, target, ignore=ignore, symlinks=True)
    m["as_run_scoring"] = m["scoring_version"]
    m["scoring_version"] = suite.SCORING
    desk.write(target / "manifest.json", m)
    desk.verify(target, desk.load(target, "g5"))


def review(source, target):
    copy_closed(source, target)
    prior = desk.read(source / "grade.json")
    first = acceptance.table(source)
    post = grading.grade(target)
    second = acceptance.table(target)
    proof = dict(
        versions=[prior["scoring_version"], post["scoring_version"]],
        totals=[prior["total"], post["total"]],
        valid=[prior["valid"], post["valid"]],
        difference=round(post["observed_points"] - prior["observed_points"], 8),
        checks=len(first),
        changed={k: [v, second[k]] for k, v in first.items() if second[k] != v},
        original_manifest=desk.file_digest(source / "manifest.json"),
        original_table=desk.file_digest(source / "checks.csv"),
        new_table=desk.file_digest(target / "checks.csv"),
    )
    desk.write(target / "g5-review.json", proof)
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    print(review(args.source, args.target))
