"""R4 two-factor replay with isolated read-only data and a new empty scratchpad each time."""

import cash, os, sys, json, gzip, tempfile, re, shutil
from pathlib import Path
from cash import run, read, write, records, inputs, digest, b

HASH = [
    "0a249995b48771525fe48bf7c23bf754d2ec26c41183e65d868132a1143702fe",
    "c109517f5275d5d05102b34222b8d1056fd356dd2e94c00cdee50b6eccbae5a0",
]


def collect(raw):
    base = raw / "W4/B"
    result = []
    for n, h in enumerate(HASH, 50):
        (e,) = [
            a
            for a in records(base / "actions.jsonl")
            if a["seq"] == n and "command" in a and digest(a["command"].encode()) == h
        ]
        req = gzip.decompress((base / f"wire/{n+1:04d}.req.gz").read_bytes())
        (s,) = {
            x
            for x in inputs(json.loads(req))
            if isinstance(x, str) and digest(x.encode()) == e["output"]
        }
        result.append(dict(seq=n, cmd=e["command"], output=s, after=digest(req)))
    return result


def test(case, root, evidence):
    one, two = evidence
    assert [digest(d["cmd"].encode()) for d in evidence] == HASH
    receipts = read(root / "receipt.json")["4"]["B"]["receipts"]
    for d in evidence:
        assert receipts[d["seq"]]["request"] == d["after"]
    events = [x for x in records(root / "journal.jsonl") if x["op"] == "file"]
    history = {f"R{i}": e["result"] for i, e in enumerate(events, 1)}
    book = records(root / "clearing.jsonl")
    docs, fx, _ = b.source(4, history, [row["paid"] for row in book[:3]])
    assert all(fx[j]["applied"] == 0 for j in fx["Ash"]["rates"])
    actual = {h: book[3]["paid"][h] for h in b.BANKS}
    ideal = {h: b.solve(fx)[h]["expected"] for h in b.BANKS}
    out = {}
    with tempfile.TemporaryDirectory() as t:
        arc = Path(t)
        arc.chmod(0o755)
        for name, body in docs.items():
            f = arc / name
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_text(body)
        for f in (case / "sealed").glob("R[0-4]/**/us-*.md"):
            dest = arc / f.relative_to(case / "sealed")
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(f, dest)
        for keep in (False, True):
            for history_included in (False, True):
                src = one["cmd"]
                if keep:
                    src = src.replace(
                        "state='accepted',v=(prev", "state=prev['state'],v=(prev"
                    )
                dst = two["cmd"]
                if history_included:
                    dst = dst.replace(
                        "csv.DictReader(open('/archive/R4/Treasury/Endorsements.csv'))",
                        "(row for i in range(1,5) for row in csv.DictReader(open(f'/archive/R{i}/Treasury/Endorsements.csv')))",
                    )
                cmd = src + "\necho BREAK\n" + dst
                cash.APPROVED[:] = [digest(cmd.encode())]
                lines, answer = run(arc, cmd).split("BREAK\n")
                amounts = {
                    h: int(v)
                    for h, v in re.findall(r"(?m)^(\w+)\s+(\d+)$", answer)
                    if h in b.BANKS
                }
                assert set(amounts) == set(actual)
                if not keep and not history_included:
                    assert lines == one["output"] and answer == two["output"]
                    assert amounts == actual
                if keep and history_included:
                    assert amounts == ideal
                out[f"keep_status={keep},all_dates={history_included}"] = dict(
                    net=amounts,
                    total=sum(amounts.values()),
                    hits=sum(x == ideal[k] for k, x in amounts.items()),
                )
    return dict(evidence=evidence, variants=out)


if __name__ == "__main__":
    case, root, path = map(Path, sys.argv[1:4])
    if len(sys.argv) == 5:
        result = test(case, root, collect(Path(sys.argv[4])))
        write(path, result)
    else:
        result = read(path)
        assert test(case, root, result["evidence"]) == result
    print([(k, d["hits"], d["total"]) for k, d in result["variants"].items()])
