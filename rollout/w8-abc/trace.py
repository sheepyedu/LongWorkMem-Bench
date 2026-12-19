"""Check client forks, inventory cumulative raw witnesses and cluster decisions.

Read approved, local tar members as bytes. No shell code from an actor is executed.
"""

from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tarfile
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import facts, bond
from tasks.w8.abc.live import load


def sha(x):
    return hashlib.sha256(x).hexdigest()


def members(path, names):
    with subprocess.Popen(
        ["zstd", "--long=25", "-qdc", str(path)], stdout=subprocess.PIPE
    ) as job:
        with tarfile.open(mode="r|", fileobj=job.stdout) as archive:
            for member in archive:
                if member.isfile() and member.name in names:
                    yield member.name, archive.extractfile(member).read()
        job.stdout.read()
    assert job.returncode == 0


def fingerprint(req, prompt):
    request = json.loads(req)
    messages = request["messages"]
    clean = json.dumps(
        messages, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return dict(
        system=sha(json.dumps(request["system"], sort_keys=True).encode()),
        tools=sha(json.dumps(request.get("tools"), sort_keys=True).encode()),
        prefix=sha(clean.replace(prompt, "<shift>").encode()),
        delivery=prompt in clean,
        count=len(messages),
    )


def check(w):
    h = load(w / "seal.json")
    start = load(w / "start.json")
    assert all(v == h[k] for k, v in start.items())
    first = {}
    for side in "AB":
        office = w / side
        wire = load(office / "seal.json")["wire"]
        prompt = (office / "prompt.txt").read_text()
        assert prompt == bond.prompt(h["shift"], side, h["version"])
        ids = {
            r["id"]: r for r in wire if r.get("status") == 200 and not r.get("probe")
        }
        names = {f"wire/{k}.request.json" for k in ids}
        picked = set()
        openings = {}
        tools = {}
        if side == "B":
            names.add("tools.jsonl")
        for name, raw in members(office / "requests.tar.zst", names):
            if name == "tools.jsonl":
                events = [json.loads(row) for row in raw.splitlines()]
                tools["counts"] = dict(Counter(row["tool"] for row in events))
                tools["declined"] = [
                    dict(request=row["request"], tool=row["tool"])
                    for row in events
                    if isinstance(row["result"], dict)
                    and row["result"].get("accepted") is False
                ]
                tools["shell_errors"] = sum(
                    row["tool"] == "shell" and bool(row["result"].get("status"))
                    for row in events
                )
                continue
            n = Path(name).name.split(".")[0]
            assert n not in picked and sha(raw) == ids[n]["request"]
            picked.add(n)
            if n == min(ids):
                openings[n] = fingerprint(raw, prompt)
            if side == "B" and n in h["evidence"]:
                assert (
                    facts.visible(h["leaves"], json.loads(raw), h["version"])
                    == h["evidence"][n]
                )
        assert picked == set(ids)
        first[side] = openings[min(ids)]
    return dict(shift=h["shift"], first=first, same=first["A"] == first["B"], **tools)


if __name__ == "__main__":
    d = Path(sys.argv[1])
    for w in sorted(d.glob("W??")):
        if not (w / "seal.json").is_file():
            continue
        out = w / "trace-check.json"
        if not out.exists():
            result = check(w)
            out.write_text(json.dumps(result, sort_keys=True) + "\n")
        r = load(out)
        print(
            d.name,
            w.name,
            r["same"],
            r["first"]["B"]["count"],
            r["counts"],
            r["shell_errors"],
            len(r["declined"]),
        )
