"""Physical release witnesses, including four-way swaps on identical late boards."""

from copy import deepcopy
from .game import Town
from .controls import Reference, play
from .registry import CASES
from .world import SEED
from .run import digest


def paired(seed, case, leaf):
    towns = [Town(seed), Town(seed)]
    b = towns[1].books[case]
    job = next(
        j
        for j in towns[0].jobs
        if j.case == case
        and j.stage == ("exempt" if leaf == "commissions" else "changed")
    )
    idx = job.tab
    if leaf == "crossindex":
        a, z = b["roots"][idx], b["roots"][idx ^ 1]
        for k in ("notch", "folio"):
            a[k], z[k] = z[k], a[k]
    elif leaf == "impressions":
        a, z = b["prints"][idx], b["prints"][idx ^ 1]
        a["form"], z["form"] = z["form"], a["form"]
    else:
        b["legal"][idx]["endorsement"], b["legal"][idx ^ 1]["endorsement"] = (
            b["legal"][idx ^ 1]["endorsement"],
            b["legal"][idx]["endorsement"],
        )
    plans = []
    screens = []
    evening_screens = []
    for t in towns:
        coach = Reference()
        while True:
            panel = t.start()
            coach.observe(panel)
            if t.days == job.day:
                break
            t.close()
        screens.append(digest(panel))
        am = coach.orders(panel)
        # The same frozen environment can evaluate either observed plan.
        clone = deepcopy(t)
        clone.tool("act", am)
        evening = clone.start()
        evening_screens.append(digest(evening))
        pm = coach.orders(evening)
        plans.append((am, pm))
    if screens[0] != screens[1]:
        raise ValueError("Late panel revealed an earlier mutation")
    identical_booking = plans[0][0] == plans[1][0]
    if identical_booking and evening_screens[0] != evening_screens[1]:
        raise ValueError("Evening panel revealed history")
    matrix = []
    for t in towns:
        results = []
        for am, pm in plans:
            clone = deepcopy(t)
            clone.tool("act", am)
            clone.start()
            res = clone.tool("act", pm)
            results.append(
                any(
                    e.get("outcome") == "accepted" and e["ticket"] == job.name
                    for e in res.get("events", [])
                )
            )
        matrix.append(results)
    if matrix != [[True, False], [False, True]]:
        raise ValueError((case, leaf, matrix))
    return dict(
        case=case,
        source=leaf,
        ticket=job.name,
        late_panel=screens[0],
        first_different_order="evening" if identical_booking else "morning",
        common_evening_panel=evening_screens[0] if identical_booking else None,
        source_window=2 * towns[0].release[case + "/" + leaf] - 1,
        action_window=2 * job.day,
        matrix=matrix,
    )


def certify():
    witnesses = []
    for seed in range(SEED, SEED + 30):
        t, g, _ = play(seed)
        if g["total"] != 100:
            raise ValueError((seed, g))
        witnesses.append(dict(seed=seed, windows=t.windows, score=g["total"]))
    _, idle, _ = play(SEED, "idle")
    assert idle["total"] == 0
    pairs = [
        paired(SEED, c, s)
        for c in CASES
        for s in ("crossindex", "impressions", "commissions")
    ]
    return dict(
        edition="four-dockets-3",
        witnesses=witnesses,
        idle=idle["total"],
        physical_history_pairs=pairs,
    )


if __name__ == "__main__":
    import json

    print(json.dumps(certify(), indent=2))
