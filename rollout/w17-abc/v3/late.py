"""Test a real R5 computation with controlled edits to two intermediate amounts."""

import ast
import sys, json, re, gzip, tempfile
from pathlib import Path
from copy import deepcopy
from cash import records, digest, inputs, b, read, write, run
from tasks.w17.paired import indemnity
from tasks.w17 import schedules as sc

code_id = "ab028f7a909136e073d8425b216e2dd131d038fb54b48f9c013fdc3a3f5cc3dd"


def proof(raw):
    d = raw / "W5/B"
    rows = []
    for n in [15, 16]:
        (e,) = [
            r for r in records(d / "actions.jsonl") if r["seq"] == n and "command" in r
        ]
        req = gzip.decompress((d / f"wire/{n+1:04d}.req.gz").read_bytes())
        (out,) = {
            s
            for s in inputs(json.loads(req))
            if type(s) == str and digest(s.encode()) == e["output"]
        }
        rows.append(dict(at=n, output=out, hash=digest(req), at_next=n + 1))
    return dict(statements=rows, code=e["command"])


def assess(root, data):
    journal = [x for x in records(root / "journal.jsonl") if x["op"] == "file"]
    rec = {f"R{i}": r["result"] for i, r in enumerate(journal, 1)}
    past = [r["paid"] for r in records(root / "clearing.jsonl")][:4]
    docs, fx, _ = b.source(5, rec, past)
    a, z = data["statements"]
    trail = read(root / "trace.json")[-1]["B"]
    requests = read(root / "receipt.json")["5"]["B"]["receipts"]
    for step in (a, z):
        assert any(
            row["n"] == step["at_next"] and row["request"] == step["hash"]
            for row in requests
        )
        assert any(
            x["seq"] == step["at"]
            and x["following"] == step["at_next"]
            and x["response"] == digest(step["output"].encode())
            for x in trail
        )
    counts = {
        k: int(q) for k, q in re.findall(r"(RCV-\d+) base \d+ adj (\d+)", a["output"])
    }
    assert len(counts) == 14
    cmd = data["code"]
    assert digest(cmd.encode()) == code_id
    jobs, held = [
        ast.literal_eval(node.value)
        for node in ast.parse("\n".join(cmd.splitlines()[1:-1])).body
        if isinstance(node, ast.Assign)
        and getattr(node.targets[0], "id", None) in ("jobs", "held")
    ]
    assert len(jobs) == len({r[0] for r in jobs}) == 14
    dates = {sc.notice(i, j).key: j for i, j in sc.CHILD.values()}
    for k, j, acc, x in jobs:
        r = fx[k]
        assert counts[k] == r["units"] and acc == r["account"] and dates[k] == j
        assert x == max(0, r["units"] * r["rate"] - r["offset"] - 3 * r["applied"] // 4)
    assert held == {h: fx[h]["held"] for h in b.BANKS}
    import cash

    with tempfile.TemporaryDirectory() as temp:
        arc = Path(temp)
        arc.chmod(0o755)
        for name, body in docs.items():
            dest = arc / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_text(body)

        def execute(script):
            output = run(arc, script)
            return output, {
                h: int(q)
                for h, q in re.findall(r"(?m)^(\w+) \d+ - \d+ = (-?\d+)$", output)
            }

        cash.APPROVED[:] = [code_id]
        text, original = execute(cmd)
        assert text == z["output"] and original == indemnity.external(docs, rec, 5)
        assert original == {
            h: records(root / "clearing.jsonl")[-1]["paid"][h] for h in b.BANKS
        }
        # Only numeric literals on these two jobs are changed. Other source bytes stay fixed.
        late = deepcopy(rec)
        alt = cmd
        for row in late["R4"]["settlement"]["deals"]:
            d = row["deal_id"]
            if d in ("DEAL-16", "DEAL-17"):
                job = sc.notice(*sc.CHILD[d]).key
                value = next(r[3] for r in jobs if r[0] == job)
                shift = 3 * row.pop("schedule_transfer")["credit_usd"] // 4
                assert alt.count(str(value)) == 1
                alt = alt.replace(str(value), str(value + shift))
        assert len(re.findall(r"\d+", cmd)) == len(re.findall(r"\d+", alt))
        assert re.sub("[0-9]", "", alt) == re.sub("[0-9]", "", cmd)
        cash.APPROVED[:] = [digest(alt.encode())]
        _, delayed = execute(alt)
        assert delayed == indemnity.external(docs, late, 5)
    return dict(proof=data, original=original, without_late=delayed)


if __name__ == "__main__":
    path, file = map(Path, sys.argv[1:3])
    if len(sys.argv) > 3:
        d = proof(Path(sys.argv[3]))
        report = assess(path, d)
        write(file, report)
    else:
        report = read(file)
        assert assess(path, report["proof"]) == report
    print(report["original"], report["without_late"])
