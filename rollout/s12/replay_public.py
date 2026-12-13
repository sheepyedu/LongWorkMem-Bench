"""Replay the published S12 player decisions from the repository root."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile

from tasks.s12.game import Game
from tasks.s12.grade import grade
from .check_score import check


def verify(bundle):
    with tarfile.open(bundle, "r:gz") as archive:
        roots = {m.name.split("/", 1)[0] for m in archive if m.isfile()}
        if roots not in ({"s12-terra"}, {"s12-deepseek"}):
            raise ValueError("Unknown S12 rollout layout")
        root = roots.pop()

        def read(name):
            return archive.extractfile(root + "/" + name).read()

        members = [m.name for m in archive.getmembers() if m.isfile()]
        indexed = []
        for row in read("SHA256SUMS").decode().splitlines():
            expected, name = row.split("  ", 1)
            indexed.append(root + "/" + name)
            if sha256(read(name)).hexdigest() != expected:
                raise ValueError(f"Corrupt archive member: {name}")
        if sorted(indexed + [root + "/SHA256SUMS"]) != sorted(members) or len(set(members)) != len(members):
            raise ValueError("Incomplete or duplicate archive inventory")
        manifest = json.loads(read("manifest.json"))
        if manifest["status"] != "complete" or manifest["seed"] != 17217:
            raise ValueError("Expected the completed official instance")
        archived = json.loads(read("grade.json"))
        historical = archived["version"] == "s12-namelesslaw-v3"
        game = Game.from_manifest(manifest, archived["version"])
        assignments = (
            {t["first_call"]: t["epoch"] for t in manifest["turns"]}
            if manifest.get("epoch_boundary")
            else {}
        )
        for idx, line in enumerate(read("trace/tools.jsonl").splitlines()):
            if idx in assignments:
                game.assigned_epoch = assignments[idx]
            row = json.loads(line)
            if (idx, game.epoch, game.table.board.turn) != (
                row["index"],
                row["epoch"],
                row["turn"],
            ):
                raise ValueError(f"Wrong court position at call {idx}")
            if game.dispatch(row["tool"], row["args"]) != row["result"]:
                raise ValueError(f"Receipt mismatch at call {idx}")
        result = grade(game)
        if (
            len(game.finished) != 24
            or game.phase != "finished"
            or (not historical and json.loads(json.dumps(result)) != archived)
        ):
            raise ValueError("Final grade or closing state differs")
        if historical:
            # Compare all physical evidence untouched by the rubric revision.
            for name in ("epochs", "paired", "live_comparisons", "historical_hits", "final_cards", "final_blocks"):
                if json.loads(json.dumps(result[name])) != archived[name]:
                    raise ValueError(f"Archived court record differs: {name}")
            index = json.loads(Path(__file__).with_name("scores.json").read_text())
            record = index[{"s12-terra":"terra-arm-b","s12-deepseek":"deepseek-cc"}[root]]
            if (sha256(Path(bundle).read_bytes()).hexdigest() != record["sha256"]
                    or archived["total"] != record["recorded_score"]
                    or result["items"] != record["items"] or result["total"] != record["total"]):
                raise ValueError("Frozen rollout or final scoring projection differs")
        check(game)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    print(verify(parser.parse_args().bundle)["total"])
