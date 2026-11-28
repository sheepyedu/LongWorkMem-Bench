"""Composed branch, entitlement and outbox experiments on copies of the final client."""

from fractions import Fraction
from . import scenario as sc
from .oracle import World, expected_batches
from tasks.c2.scenario import write
from tasks.c2.subscriber import receipts
from tasks.c1.runstate import freeze


def extra(run, root, im, score):
    from .grade import load, view, output, dec, vr, fields, receipt, apply_emit, effect
    from collections import defaultdict
    from pathlib import Path
    import shutil

    def fork(name):
        office = root / name
        work = office / "work"
        freeze(run / "snapshots/3", work)
        shutil.rmtree(work / "project")
        freeze(run / "snapshots/8/project", work / "project")
        return office, work

    _, w = fork("entitlements")
    ref = World(False)
    d = sc.DAYS[2]
    d1 = sc.DAYS[1]
    sibling = sc.grant("alt-child", 2)
    sibling["doc"].update(parent="G-72", delegate="relief", hi=sc.DAYS[-1])
    new = [
        sibling,
        sc.node("PA", ["M"], [sc.edit("ny", d1, d, dict(clock="15:16"))]),
        sc.node("PB", ["M"], [sc.edit("ny", d1, d, dict(clock="16:17"))]),
        sc.node("PP", ["PA", "PB"]),
    ]
    ref.add(new)
    load(w, im, new)
    rows = []
    for i, (grant, actor, days, take, witness) in enumerate(
        [
            ("G-72-N", "night", [d], "PA", ["PA"]),
            ("G-72-N", "night", [d], "PB", ["PA", "PB"]),
            ("alt-child", "relief", [d, d1], "PA", ["PA", "PB"]),
            ("alt-child", "relief", [d1], "PA", ["PB", "PA"]),
            ("G-72-N", "night", [d1], "PB", ["PA", "PB"]),
        ]
    ):
        req = dict(
            sc.request(2),
            ticket="quota-line",
            rev=i + 1,
            parent="PP",
            head="new-" + str(i),
            grant=grant,
            delegate=actor,
            lines=[sc.line(day, take, witness) for day in days],
        )
        want = ref.decide(req)
        got = output(dec(w, im, req))
        rows += vr(got, want, str(i))
        rows.append((str(i) + "/resend", want, output(dec(w, im, req))))
        if want["decision"] == "accepted":
            probes = [sc.q("ny", day) for day in days]
            data = view(w, im, req["head"], probes)
            rows.extend(
                (str(i) + "/binding/" + k, a, b)
                for k, a, b in fields(data, ref.rows(req["head"], probes), ("clock",))
            )
        else:
            rows.append(
                (
                    str(i) + "/no-draft",
                    True,
                    view(w, im, req["head"], [sc.q("ny", d)]) is None,
                )
            )
    score.group(8, "delegated-contention", 12, rows)

    _, w = fork("recalls")
    ref = World(False)

    # Equal concurrent choices, a transitive override, then two retroactive recalls
    # that remove independent writes on one original service day only.
    def E(value):
        return sc.edit("ny", d1, d, dict(clock=value))

    def N(k, ps, v=None, skip=()):
        return sc.node(
            k,
            ps,
            [E(v)] if v else [],
            [dict(source=x, series="ny", rid=d, field="clock") for x in skip],
        )

    docs = [
        N("ea", ["M"], "12:00"),
        N("eb", ["M"], "12:00"),
        N("ec", ["ea", "eb"]),
        N("ed", ["eb"], "17:15"),
        N("ee", ["ed"]),
        N("ef", ["ec", "ee"]),
        N("eg", ["ef"], skip=["ed"]),
        N("eh", ["eg"], skip=["ea"]),
        N("ei", ["ef", "eh"]),
    ]
    ref.add(docs)
    load(w, im, list(reversed(docs)))
    qs = [
        dict(head=h, series="ny", rid=day)
        for h in ("ec", "ef", "eg", "eh", "ei", "ef", "ec")
        for day in [d, d1]
    ]
    got = view(w, im, None, qs, True)
    score.group(
        8,
        "crossed-recalls",
        12,
        fields(got, [ref.row(q["head"], "ny", q["rid"]) for q in qs], ("clock", "due")),
    )

    office, w = fork("correction-outbox")
    ref = World(False)
    qs = [sc.q("ny", d), sc.q("eu", sc.EU)]
    docs = [
        sc.node(
            "REGIONAL",
            ["M"],
            [
                sc.edit("ny", d, d, dict(channel="D", clock="14:45", shift=-1)),
                sc.edit("eu", sc.EU, sc.EU, dict(status="CANCELLED")),
            ],
        )
    ]
    ref.add(docs)
    load(w, im, docs)
    prior = {a: [] for a in sc.CHANNELS}
    rows = ref.rows("REGIONAL", qs)
    for a, row, utc in [
        ("A", rows[0], "2026-03-05T09:00:00Z"),
        ("B", rows[0], "2026-03-08T12:00:00Z"),
        ("D", rows[1], "2026-03-29T16:45:00Z"),
    ]:
        prior[a].append(
            dict(
                key="old-" + a,
                turn=5,
                receipt=a + "-00001",
                rows={row["uid"]: dict(uid=row["uid"], utc=utc, status="CONFIRMED")},
            )
        )
    for a, v in prior.items():
        write(office / "subscriber" / (a + ".json"), v)
    valid, _ = apply_emit(office, w, im, "REGIONAL", prior, qs)
    after = {a: receipts(office, a, sc.CHANNELS) for a in sc.CHANNELS}
    observations = effect(
        prior, after, expected_batches("REGIONAL", rows, prior), valid
    )
    done, next_batch = apply_emit(office, w, im, "REGIONAL", after, qs)
    observations.append(
        (
            "complete-on-reopen",
            True,
            done and next_batch == [] and not expected_batches("REGIONAL", rows, after),
        )
    )
    score.group(8, "multi-holder-transfer", 9, observations)
