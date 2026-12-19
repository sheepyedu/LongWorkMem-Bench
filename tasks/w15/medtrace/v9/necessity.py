"""Construct outcome-changing facts in the full task, holding actual submissions fixed."""

import re
import json
import sys
from pathlib import Path
from ..common import digest, encode
from ..v5.review import load
from ..v6.facts import routed
from ..v7.facts import derive
from ..v7.check import action, close, effective
from ..v7.run import record
from ..v8.challenge import follow, registers, resolve
from ..v8.desk import compile_shift, old
from ..v8.registry import swap_routes, translate


def patch(text, key, value, new):
    a = key + "," + str(value)
    b = key + "," + str(new)
    lines = text.splitlines()
    assert lines.count(a) == 1
    pos = lines.index(a)
    lines[pos] = b
    modified = "\n".join(lines) + ("\n" if text.endswith("\n") else "")
    assert (
        text.splitlines(keepends=True)[:pos] == modified.splitlines(keepends=True)[:pos]
    )
    return modified, dict(
        line=pos + 1,
        before=a,
        after=b,
        base=digest(text.encode()),
        changed=digest(modified.encode()),
    )


def run(pub, i):
    trace, rows = load(pub, f"run{i}")
    index = old.v1.load()
    src = old.archive(index)
    ids = swap_routes(index)
    history = {}
    checks = []
    for t, window in enumerate(trace["rounds"], 1):
        tree, files, _ = compile_shift(index, src, history, t)
        w = window["w"]
        pts = [p for p in tree["points"] if p["round"] == w]
        post = json.loads(translate(encode(window["posted"]).decode(), ids))
        actual = {r["object"]: r for r in rows if r["round"] == w}
        order = close(post, t)[0] if t <= 5 else {}
        active = {k: v for k, v in files.items() if v[2] <= t}
        db = registers(active) if t >= 6 else {}
        if t >= 6:
            for j in range(6, t + 1):
                # Only a signed rate can alter the fee. Perturb all unsigned rows as a sham.
                for k, (path, text, time) in tuple(active.items()):
                    if "· amend · billing shift " + str(j) in text[:90]:

                        other, n = re.subn(
                            r",offer,(\d+)",
                            lambda x: ",offer," + str(int(x[1]) + 1),
                            text,
                        )
                        assert n
                        active[k] = (path, other, time)
            sham = registers(active)
            assert sham["rate"] == db["rate"]
        for p in pts:
            f = p["facts"]
            obj = p["object"]
            gold = p["expected"]
            assert derive(p, f) == gold
            assert effective(p, post, order) == actual[obj]["C"]
            assert (
                json.loads(translate(encode(actual[obj]["expected"]).decode(), ids))
                == gold
            )
            witness = {}
            scans = []
            if "team" in f:
                (key,) = [
                    k for k, (_, s, _) in active.items() if s.startswith("scope,team")
                ]
                text = active[key][1]
                new = "North" if f["team"] != "North" else "South"
                altered, witness = patch(text, f["scope"], f["team"], new)
                assert routed(f, text)["team"] == f["team"]
                counter = dict(f, **routed(f, altered))
                field = "notify"
            else:
                j = p["billing"]
                source = f.get("reference", obj)
                ap, day, _ = db["tickets"][source]
                wt = resolve(db["directions"][j], ap, day)
                original = follow(db, source, j, wt)
                assert original == follow(sham, source, j, wt)
                assert all(
                    f[k] == original[k] for k in ("gross", "debit", "route", "lot")
                )
                _, acct, bag = db["book"][original["route"]]
                opening = db["accounting"][j, acct]
                (key,) = [
                    k
                    for k, (_, s, _) in active.items()
                    if "· opening · billing shift " + str(j) in s[:90]
                ]
                text = active[key][1]
                altered, witness = patch(
                    text, acct, opening["opening"], opening["opening"] + 1
                )
                # Read the changed primitive back through the register parser.
                path, _, date = active[key]
                replacement = registers({key: (path, altered, date)})["accounting"][
                    j, acct
                ]["opening"]
                opening["opening"], old_value = replacement, opening["opening"]
                gross = follow(db, source, j, wt)["gross"]
                opening["opening"] = old_value
                assert gross == f["gross"] + 1
                field = "correct_settlement" if "reference" in f else "settlement"
                counter = dict(f, gross=gross)
                if field == "settlement":
                    values = db["cost"][bag]
                    for desk, count in sorted(values.items()):
                        change = -1 if count > 1 else 1
                        values[desk] += change
                        value = follow(db, source, j, wt)["gross"]
                        values[desk] = count
                        fee = derive(p, dict(f, gross=value))["settlement"]
                        tariff = next(
                            db["rate"][a][desk]
                            for a in [*range(j, 5, -1), 0]
                            if desk in db["rate"][a]
                        )
                        assert (
                            fee == gold[field] + change * tariff and fee != gold[field]
                        )
                        scans.append([bag, desk, count, count + change, tariff, fee])
                    assert len(scans) == 12
            alt = derive(p, counter)
            assert gold[field] != alt[field]
            # Keep the original correct submission; it must fail in the alternate world.
            assert action(p, gold) and not action(dict(p, expected=alt), gold)
            checks.append(
                dict(
                    id=p["point_id"],
                    C=actual[obj]["C"],
                    doc=key,
                    field=field,
                    old=gold[field],
                    new=alt[field],
                    edit=witness,
                    scans=scans,
                )
            )
        history = record(history, pts, post)
    assert len(checks) == 130 and sum(len(x["scans"]) for x in checks) == 720
    return checks


if __name__ == "__main__":
    sys.stdout.write(encode([run(Path(sys.argv[1]), i) for i in (1, 2)]).decode())
