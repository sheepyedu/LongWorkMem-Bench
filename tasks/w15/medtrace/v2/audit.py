"""Independent exposures check. Only publish counts, document roles and digests."""

import sys
from pathlib import Path
from ..abc.measure import blocks
from ..abc.run import request
from ..abc.tree import require
from ..common import read_json, encode, digest
from .world import leaves, match, build, sufficient, WINDOWS
from .release import dump


def payload(path, i):
    return request(path / "wire", read_json(path / "done.json")["audit"][i])


def full(p, rows, condition):
    keys = {
        k
        for _, _, tool, tid, s in rows
        if condition(tool, tid)
        for k, n in leaves(p).items()
        if match(n, s) and (not tool or n["doc_id"] in s)
    }
    return dict(keys=sorted(keys), sufficient=sufficient(p, keys))


def audit(root):
    result = []
    for run in (1, 2):
        r = root / f"run{run}"
        for i in range(6):
            w = WINDOWS[i // 2]
            a = r / "lane0" / w
            b = r / f"solo{i}" / w
            first = [payload(z / "B", 0) for z in (a, b)]
            hashes = [
                digest(encode({k: v[k] for k in ("messages", "system", "tools")}))
                for v in first
            ]
            require(len(set(hashes)) == 1, "mismatched twin inputs")
            for t, path in enumerate([a, b]):
                p = build(run, t, i)
                ctx = list(blocks(payload(path / "B", -1)))
                inherited = {tid for _, _, tool, tid, s in ctx if tid}
                row = dict(run=run, arm=t, index=i, first_input=hashes[t])
                row["reopened"] = full(p, ctx, lambda tool, tid: bool(tool))
                for mode in ("free", "probe"):
                    row[mode] = dict(
                        inherited=full(
                            p,
                            list(blocks(payload(path / mode, 0))),
                            lambda tool, tid: True,
                        ),
                        new=full(
                            p,
                            list(blocks(payload(path / mode, -1))),
                            lambda tool, tid: bool(tool and tid not in inherited),
                        ),
                    )
                result.append(row)
    return result


if __name__ == "__main__":
    dump(Path(sys.argv[2]) / "source-audit.json", audit(Path(sys.argv[1])))
