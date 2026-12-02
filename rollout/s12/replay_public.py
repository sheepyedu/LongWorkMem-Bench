"""Replay the published S12 player decisions from the repository root."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile

from tasks.s12.game import Game
from tasks.s12.grade import grade


def verify(bundle):
    with tarfile.open(bundle, "r:gz") as archive:
        roots = {m.name.split("/", 1)[0] for m in archive if m.isfile()}
        if roots not in ({"s12-terra"}, {"s12-deepseek"}):
            raise ValueError("Unknown S12 rollout layout")
        root = roots.pop()

        def read(name):
            return archive.extractfile(root + "/" + name).read()

        for row in read("SHA256SUMS").decode().splitlines():
            expected, name = row.split("  ", 1)
            if sha256(read(name)).hexdigest() != expected:
                raise ValueError(f"Corrupt archive member: {name}")
        manifest = json.loads(read("manifest.json"))
        if manifest["status"] != "complete" or manifest["seed"] != 17217:
            raise ValueError("Expected the completed official instance")
        game = Game(manifest["seed"])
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
            or json.loads(json.dumps(result)) != json.loads(read("grade.json"))
        ):
            raise ValueError("Final grade or closing state differs")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    print(verify(parser.parse_args().bundle)["total"])
