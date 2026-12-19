"""Finish still-unstarted controls after a missing receipt. Never resample a branch."""

from pathlib import Path
import sys, json
from . import intervene as cf
from .checkpoint import restore
from .metrics import intervention

original = cf.run_one


def interrupted(path):
    """No completed and paired receipt for a closed client. Treat it as missing."""
    wire = path / "wire"
    cf.require(
        (wire / "client.jsonl").exists() and not (wire / "socket").exists(),
        "open or missing audit",
    )
    requests = len((wire / "client.jsonl").read_text().splitlines())
    data = cf.read_json(wire / "audit.json") if (wire / "audit.json").exists() else []
    tr = [json.loads(s) for s in (wire / "trace").read_bytes().splitlines()]
    end = tr[-1]
    cf.require(end["type"] == "result", "inspect missing terminator")
    client = {x["message"]["id"] for x in tr if x["type"] == "assistant"}
    ack = {x["response_id"] for x in data}
    cf.require(
        requests > len(data) and (client - ack or end.get("is_error")),
        "inspect receipt discrepancy",
    )
    if data:
        cf.verify(wire, dict(audit=data, compact=[]))
    return dict(
        receipts=len(data),
        client=requests,
        unpaired=len(client - ack),
        error=bool(end.get("is_error")),
    )


def finish(root, stage, tree, files, row, rows):
    base = root / "cf" / cf.digest(row["point_id"].encode())[:12]
    if not base.exists() or (base / "results.json").exists():
        return original(root, stage, tree, files, row, rows)
    modes = cf.plan(tree, files, row)
    bad = [
        name
        for name in modes
        if (base / name).exists()
        and not (base / name / "turn.json").exists()
        and not (base / name / "cut.json").exists()
    ]
    if not bad:
        return original(root, stage, tree, files, row, rows)
    cf.require(cf.intervention(row) == "CF1", "inspect closed-file failure")
    for mode in bad:
        interrupted(base / mode)
    rid = row["decision"].split(".")[-1]
    b = stage / "B"
    orig = cf.request(b / "wire", cf.read_json(b / "turn.json")["audit"][int(rid)])
    for mode, msg in modes.items():
        path = base / mode
        if path.exists():
            continue

        def terminal(tmp):
            return cf.counter(
                tmp,
                cf.Office(cf.old.v1.load()),
                cf.WINDOWS.index(stage.name) + 1,
                path / "queries.json",
            )

        with restore(b / "snap" / rid) as src:
            cf.call(
                path,
                src / "home",
                stage / "desk",
                msg or "Continue.",
                continued=False,
                seed=src / "temp",
                replay=orig,
                exact=mode == "repeat",
                service=terminal,
            )
    print("Missing receipt, excluded", row["point_id"], bad, flush=True)
    return dict(
        target=row["object"],
        arm="CF1",
        decision=row["decision"],
        excluded="unpaired client response",
        missing=bad,
        outcomes={},
    )


if __name__ == "__main__":
    cf.run_one = finish
    cf.interventions(*map(Path, sys.argv[1:]))


def recertify(root, public):
    """Use frozen verification on all complete branches. Audit technical exclusions separately."""
    from . import receipts
    from tempfile import TemporaryDirectory

    name = root.name
    keyfile = name + "-pairs.jsonl"
    lines = (public / keyfile).read_text().splitlines()
    keep = []
    failures = {}
    skipped = []
    for line in lines:
        row = json.loads(line)
        key = row["point_id"]
        base = root / "cf" / cf.digest(key.encode())[:12]
        modes = ("repeat", "placebo", "restore")
        bad = [
            m
            for m in modes
            if (base / m).exists()
            and not any((base / m / z).exists() for z in ("turn.json", "cut.json"))
        ]
        if not bad:
            keep.append(line)
            continue
        cf.require(
            intervention(row) == "CF1" and not (base / "results.json").exists(), key
        )
        for m in modes:
            p = base / m
            d = dict(id=key, mode=m, sealed=False)
            if m in bad:
                d.update(interrupted(p))
            else:
                data = cf.read_json(p / "wire/audit.json")
                sealed = (p / "turn.json").exists()
                cf.require(sealed or (p / "cut.json").is_file(), "missing comparison")
                cf.verify(
                    p / "wire",
                    (
                        cf.read_json(p / "turn.json")
                        if sealed
                        else dict(audit=data, compact=[])
                    ),
                )
                d.update(
                    client=len((p / "wire/client.jsonl").read_text().splitlines()),
                    receipts=len(data),
                    sealed=sealed,
                )
                tr = [
                    json.loads(s) for s in (p / "wire/trace").read_bytes().splitlines()
                ]
                d["unpaired"] = len(
                    {x["message"]["id"] for x in tr if x["type"] == "assistant"}
                    - {x["response_id"] for x in data}
                )
            skipped.append(d)
        failures[key] = dict(
            target=row["object"],
            arm="CF1",
            decision=row["decision"],
            excluded="unpaired client response",
            missing=bad,
            outcomes={},
        )
    with TemporaryDirectory() as tmp:
        loc = Path(tmp)
        (loc / keyfile).write_text("\n".join(keep) + "\n")
        receipts.summarize(root, loc)
        for suffix, extra in (
            ("-interventions.json", failures),
            ("-checks.json", skipped),
        ):
            data = cf.read_json(loc / (name + suffix))
            if isinstance(data, list):
                data.extend(extra)
            else:
                data.update(extra)
            cf.write_atomic(public / (name + suffix), cf.clean(cf.encode(data)))
    print(name, "unpaired groups", sorted(failures))
