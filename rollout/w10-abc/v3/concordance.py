"""Frozen alternatives on explicit witnesses. Never rewrite the underlying scores."""

import json
from pathlib import Path

for n in [1, 2]:
    folder = Path(f"run{n}")
    p = json.loads((folder / "paired.json").read_bytes())
    scope = next(
        x["scope"]
        for x in json.loads(Path("excerpts.json").read_bytes())
        if x["run"] == n and x.get("scope")
    )
    stage = p["stages"]["2"]
    absent = stage["facts"].keys() - set(stage["A"])
    assert absent == {f"scope/{k}/1" for k in scope} and len(absent) == 6
    for k, v in scope.items():
        assert (
            set(v) == {"2"}
            and sorted(v["2"]) == stage["facts"][f"scope/{k}/1"]["value"]
        )
    assert sum(i["A"] == 0 for i in p["pairs"] if i["window"] == 2) == 24
    print(
        folder,
        "A allowing only the single unambiguous period remap",
        p["combined"]["A"][0] + 24,
    )
    if n != 2:
        continue
    stage = p["stages"]["1"]
    first = stage["seen"]["31"]
    pieces = json.loads(Path("titles.json").read_bytes())["parts"]
    docs = [
        json.loads(l.split(" | ", 2)[-1])
        for l in pieces["69"].splitlines()
        if " | {" in l
    ]
    missing = set(stage["facts"]) - set(first)
    for k in missing:
        paths = stage["facts"][k]["paths"]
        assert len(paths) == len(paths[0]) == 1
        path, text = paths[0][0]
        assert path.endswith(".json") and docs.count(json.loads(text)) == 1
    assert (
        sum(i["first"] == 31 and i["B"] == 0 for i in p["pairs"] if i["window"] == 1)
        == 48
    )
    print(
        "Verified complete JSON under key permutation",
        len(missing),
        "additional B cases",
        48,
    )
