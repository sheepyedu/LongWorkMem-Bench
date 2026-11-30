"""Verify a frozen run from JSON evidence, returning a structured technical status."""

import argparse
import json
from pathlib import Path

from .evidence import audit, fingerprint
from .run import replay


def verify(path):
    try:
        manifest = json.loads((path / "manifest.json").read_text())
        if manifest.get("harness") == "deepseek-harness":
            from .dsh import replay as replay_dsh

            score = replay_dsh(path)
            if score["complete"] and json.loads((path / "grade.json").read_text()) != score:
                raise ValueError("grade.json differs from terminal replay")
            usage = json.loads((path / "dsh/run.json").read_text())
            issues, compactions = [], []
            with (path / "trace/table.jsonl").open() as journal:
                for index, line in enumerate(journal, 1):
                    _, _, result = json.loads(line)
                    if "error" in result:
                        issues.append([index, result["error"]])
            with (path / "dsh/events.jsonl").open() as events:
                for line in events:
                    row = json.loads(line)
                    kind = row["payload"].get("event", {}).get("type", "")
                    if kind.startswith("compaction/"):
                        compactions.append([row["shift"], kind])
            return dict(status=manifest["status"], terminal_score=score["total"],
                        completed=score["completed"], mismatches={}, issues=issues,
                        usage=usage["usage"], compactions=compactions,
                        requests=usage["requests"])
        score = replay(path)
        report = audit(path)
        mismatches = {
            name: report[name]
            for name in (
                "api_calls_without_client",
                "client_without_api",
                "host_without_client",
                "client_without_host",
            )
            if report[name]
        }
        official = score["complete"] and manifest["status"] == "complete"
        if official:
            saved = json.loads((path / "grade.json").read_text())
            if fingerprint(saved) != fingerprint(score):
                raise ValueError("grade.json differs from terminal replay")
            if (
                type(manifest.get("completed")) is not int
                or manifest["completed"] != score["completed"]
            ):
                raise ValueError("manifest terminal count differs from replay")
        private_or_api = [x for x in report["issues"] if isinstance(x[0], str)]
        status = "complete" if official else "incomplete"
        if (
            mismatches
            or private_or_api
            or report["models"] != [manifest["model"]]
            or report["sessions"] != [manifest["session"]]
        ):
            status = "needs_trajectory_review"
        return dict(
            status=status,
            terminal_score=score["total"],
            completed=score["completed"],
            mismatches=mismatches,
            issues=report["issues"],
            usage=report["usage"],
            compactions=report["compactions"],
            requests=report["requests"],
        )
    except (
        ValueError,
        OSError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
    ) as exc:
        return dict(status="invalid_evidence", terminal_score=None, error=str(exc))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    args = p.parse_args()
    result = verify(args.path)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["status"] == "complete" else 1)
