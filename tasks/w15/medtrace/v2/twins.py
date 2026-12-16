"""One changed record per comparison, with the original arm's exact prior conversation."""

import sys
from pathlib import Path
from ..abc.tree import require
from ..abc.desk import fingerprint
from ..abc.measure import parse
from ..common import read_json
from .world import build, project, WINDOWS, instructions
from .run import call, save, transports
from .observe import monitor, group


def prepare(root, run, i):
    f = i // 2
    w = WINDOWS[f]
    prefix = read_json(root / "prefix.json")
    labels = prefix + [f"lane0/{v}/B" for v in WINDOWS[:f]]
    src = root / labels[-1] / "home"
    past = read_json(root / "lane0" / WINDOWS[f - 1] / "posted.json") if f else {}
    stage = root / f"solo{i}" / w
    points = [build(run, int(i == j), j) for j in range(2 * f + 2)]
    catalog = project(points, stage / "desk", prior=past)
    batch = points[-2:]
    if (run + f) % 2:
        batch.reverse()
    original = root / "lane0" / w

    def snapshot(folder):
        return {
            p.relative_to(folder): p.read_bytes()
            for p in folder.rglob("*")
            if p.is_file()
        }

    a = snapshot(original / "desk")
    b = snapshot(stage / "desk")
    changed = Path(points[i]["nodes"]["event"]["path"])
    require(
        a.keys() == b.keys() and [k for k in a if a[k] != b[k]] == [changed],
        "not a single flip",
    )
    require(
        sum(x != y for x, y in zip(a[changed].splitlines(), b[changed].splitlines()))
        == 1,
        "drift",
    )
    for mode in ("B", "free", "probe"):
        require(
            instructions(batch, mode)
            == (original / mode / "wire/prompt.txt").read_text(),
            "prompt variation",
        )
    return src, stage, points[i], batch, catalog, labels


def solo(base, run, i):
    root = base / f"run{run}"
    src, stage, p, batch, catalog, labels = prepare(root, run, i)
    before = fingerprint(src)
    d = stage / "desk"
    primary = call(stage / "B", src, d, instructions(batch, "B"), capture=True)
    home = stage / "B/home"
    after = fingerprint(home)
    data = parse(primary["result"])
    save(
        stage / "posted.json",
        {
            v["point_id"]: {
                k: data.get(v["point_id"], {}).get(k)
                for k in ("action", "lot", "units")
            }
            for v in batch
        },
    )
    code = p["point_id"]
    answers = [
        parse(call(stage / mode, home, d, instructions(batch, mode))["result"]).get(
            code, {}
        )
        for mode in ("free", "probe")
    ]
    require(before == fingerprint(src) and after == fingerprint(home), "isolation")
    steps = list(transports(root, labels + [f"solo{i}/" + p["round"] + "/B"]))
    row = monitor(p, steps, data.get(code, {}), answers, catalog)
    row.update(
        run=run, arm=1, index=i, fork_hash=after, group=group(row), prefix_hash=before
    )
    save(stage / "rows.json", [row])
    print(run, i, [row[k] for k in ("A", "B", "C", "strict", "group")], flush=True)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    run = int(sys.argv[2])
    for i in map(int, sys.argv[3:]):
        solo(root, run, i)
