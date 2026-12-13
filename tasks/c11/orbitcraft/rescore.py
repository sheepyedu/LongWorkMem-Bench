"""Re-adjudicate a sealed campaign in a new directory, using its original timed worker receipts."""

import argparse
import gzip
import json
from pathlib import Path

from .host.artifacts import sha, tree_hash
from .host.judge import Judge, file_json, save


class FrozenJudge(Judge):
    def __init__(self, run, vault, checker, original, output):
        super().__init__(run, vault, checker, output)
        self.original = original
        self.history_executions = 0
        self.workers_replayed = 0
        self.field_evidence = {}
        evidence = file_json(original / "item-evidence.json")
        for stage, release in self.releases.items():
            seal = file_json(run / "stages" / f"{stage}.json")
            actual = tree_hash(release) if (release / "solve").is_file() else None
            if (
                actual != seal["binary_sha256"]
                or sha(run / "source" / (seal["source_sha256"] + ".tar.gz"))
                != seal["source_sha256"]
            ):
                raise ValueError(f"Sealed release differs for attendance {stage}")
        # Legacy worker keys for signed notices included the absolute vault path.
        # Match archived field receipts by their docket, side and operating rule.
        for h in range(1, 8):
            cases = sorted((vault / "scope" / f"h{h}").glob("[0-9][0-9]/[01]"))
            for case, row in zip(cases, evidence[f"H{h}"], strict=True):
                if (
                    row["side"] != int(case.name)
                    or row["entity"] != file_json(case.parent / "scope.json")
                    or row["expected"] != file_json(case / "expect.json")
                ):
                    raise ValueError(f"Changed field docket {case}")
                if row["evidence"]:
                    self.field_evidence[case] = original / row["evidence"]

    def worker_receipt(self, tag, release, case, nominal, ms, args, amendment):
        folder = self.field_evidence.get(case, self.original / "measurements" / tag)
        with gzip.open(folder / "native.json.gz", "rt") as stream:
            receipt = json.load(stream)
        self.workers_replayed += 1
        return receipt

    def history_receipt(self, index, release, question):
        archive = self.original / "history" / f"{index}.json.gz"
        if archive.is_file():
            with gzip.open(archive, "rt") as stream:
                return json.load(stream)
        # Earlier editions kept only a text preview for these five short queries.
        self.history_executions += int((release / "solve").is_file())
        return super().history_receipt(index, release, question)


def replay(run, vault, checker, original, output):
    if output.exists() and any(output.iterdir()):
        raise ValueError(
            "Regrade into an empty directory to preserve the original receipts"
        )
    before = file_json(original / "grade.json")
    judge = FrozenJudge(run, vault, checker, original, output)
    result = judge.grade()
    old = {x["item"]: x["points"] for x in before["checks"]}
    changes = [
        dict(item=x["item"], before=old[x["item"]], after=x["points"])
        for x in result["checks"]
        if x["points"] != old[x["item"]]
    ]
    receipt = dict(
        original_score=before["score"],
        corrected_score=result["score"],
        changes=changes,
        original_grade_sha256=sha(original / "grade.json"),
        original_evidence_sha256=sha(original / "item-evidence.json"),
        new_model_requests=0,
        timed_worker_receipts_replayed=judge.workers_replayed,
        historical_queries_reexecuted=judge.history_executions,
    )
    save(output / "revision.json", receipt)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("run", "vault", "checker", "original", "output"):
        parser.add_argument(key, type=Path)
    print(json.dumps(replay(**vars(parser.parse_args()))))
