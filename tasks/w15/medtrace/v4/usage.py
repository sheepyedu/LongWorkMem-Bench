"""Separate official work, unique fork requests and unfinished attempts."""

from collections import Counter
from pathlib import Path
import sys
from ..common import read_json, encode, digest, write_atomic
from ..abc.run import request
from ..abc.tree import require


def count(path):
    log = read_json(path / "audit.json")
    used = Counter()
    for m in log:
        used.update(m["usage"])
    retry = path / "retries.log"
    return dict(
        requests=len(log),
        input=sum(v for k, v in used.items() if k.endswith("input_tokens")),
        output=used["output_tokens"],
        codes=Counter(x.split()[-1] for x in retry.read_text().splitlines())
        if retry.exists()
        else {},
    )


def total(seq):
    out = Counter()
    codes = Counter()
    for x in seq:
        for k in ("requests", "input", "output"):
            out[k] += x[k]
        codes.update(x["codes"])
    return dict(**out, codes=codes)


def census(root, out):
    result = {}
    for name in ["run1", "run2"]:
        buckets = {k: [] for k in ("A", "B", "interventions", "attempts")}
        discarded = []
        for f in sorted((root / name).rglob("wire/audit.json")):
            path = f.parent
            if "snap" in path.relative_to(root).parts:
                continue
            label = path.parent.name
            kind = label if label in ("A", "B") else "interventions"
            if ".attempt" in label:
                kind = "attempts"
                other = path.parents[1] / label.split(".attempt")[0] / "wire"

                def opening(d):
                    return digest(encode(request(d, read_json(d / "audit.json")[0])))

                discarded.append(
                    dict(
                        stage=path.parents[1].name,
                        label=label,
                        first=opening(path),
                        replacement=opening(other),
                        completed=(path.parent / "turn.json").exists(),
                    )
                )
            buckets[kind].append(count(path))
        official = sum([buckets[k] for k in ("A", "B", "interventions")], [])
        review = read_json(out / (name + "-review.json"))["summary"]
        require(
            total(buckets["interventions"])["requests"]
            == review["interventions"]["requests"],
            "intervention counts",
        )
        result[name] = dict(
            **{k: total(seq) for k, seq in buckets.items()},
            formal=total(official),
            including_attempts=total(official + buckets["attempts"]),
            discarded=discarded,
        )
    return result


if __name__ == "__main__":
    base = Path(sys.argv[1])
    out = Path(sys.argv[2])
    write_atomic(out / "usage.json", encode(census(base, out)))
