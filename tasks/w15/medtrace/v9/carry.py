"""Change actual previous accepted bookings, replay the next board, keep other actions fixed."""

import sys
import json
from pathlib import Path
from ..common import encode
from ..v7.network import schedules, allocate, dispatch
from ..v7.run import record
from ..v8.registry import swap_routes, translate
from ..v8.controls import generate
from ..v8.desk import compile_shift, old
from ..v5.review import load
from ..v6.mutual import rows


def certificates(refs, outcomes):
    # Any subset with different output must intersect a sufficient set of confirmed facts.
    # Enumerate all minimal hitting sets, including the empty set when nothing can change.
    def decode(mask):
        return [ref for i, ref in enumerate(refs) if (1 << i) & mask]

    rows = []
    for target, value in outcomes[0].items():
        flips = [bits for bits, r in enumerate(outcomes) if r[target] != value]
        singles = [bits for bits in flips if bits.bit_count() == 1]
        minimal = []
        for bits in range(len(outcomes)):
            if any((bits & earlier) == earlier for earlier in minimal):
                continue
            if all(bits & alt for alt in flips):
                minimal.append(bits)
        assert minimal
        for proof in minimal:
            assert all(
                r[target] == value
                for bits, r in enumerate(outcomes)
                if not (bits & proof)
            )
            assert all(
                any(not (bits & (proof ^ (1 << j))) for bits in flips)
                for j in range(len(refs))
                if proof & (1 << j)
            )
        rows.append(
            dict(
                id=target,
                old=value,
                single=decode(sum(singles)),
                minimal=[decode(x) for x in minimal],
                witness=decode(min(flips, key=int.bit_count)) if flips else [],
                changed=len(flips),
            )
        )
    return rows


def replay(pub, run, subsets=False):
    index = old.v1.load()
    src = old.archive(index)
    mapping = swap_routes(index)
    desk = generate(index)
    trace, prior = load(pub, f"run{run}")
    h = {}
    before, previous, submitted = {}, [], {}
    result = []
    for t, win in enumerate(trace["rounds"], 1):
        if t > 10:
            break
        tree, _, _ = compile_shift(index, src, h, t)
        pts = [p for p in tree["points"] if p["round"] == win["w"]]
        post = json.loads(translate(encode(win["posted"]).decode(), mapping))
        if t >= 7:
            full = [p for p in tree["points"] if "board" in p]
            docs = schedules(full, desk)
            board = allocate(full, desk, docs, h, t)
            oldboard = previous[0]["queue"]
            expected = {p["object"]: p["expected"]["crew"] for p in pts}
            assert {k: v["crew"] for k, v in board.items()} == expected
            booked = dispatch(oldboard, submitted)
            checks = {v["team"]: v["checkout"] for v in rows(docs["road" + str(t)][1])}
            if subsets:
                refs = sorted(
                    ref for ref, team in booked.items() if checks[team] == "pending"
                )
                outcomes = []
                for mask in range(1 << len(refs)):
                    cancelled = {ref for i, ref in enumerate(refs) if mask & (1 << i)}
                    edits = {
                        k: dict(v, crew="wait") if k in cancelled else v
                        for k, v in submitted.items()
                    }
                    new = record(before, previous, edits)
                    assert {k for k in h if h[k] != new[k]} == cancelled
                    outcomes.append(
                        {
                            k: v["crew"]
                            for k, v in allocate(full, desk, docs, new, t).items()
                        }
                    )
                assert outcomes[0] == expected
                result.append(
                    dict(
                        w=t,
                        refs=refs,
                        outcomes=outcomes,
                        points=certificates(refs, outcomes),
                    )
                )
            for ref, team in ([] if subsets else booked.items()):
                changed = {**submitted, ref: dict(submitted[ref], crew="wait")}
                new = record(before, previous, changed)
                assert set(h) == set(new)
                assert {k for k in h if h[k] != new[k]} == {ref}
                assert all(
                    {k: x for k, x in v.items() if k not in ("crew", "booked")}
                    == {k: x for k, x in new[r].items() if k not in ("crew", "booked")}
                    for r, v in h.items()
                )
                alt = allocate(full, desk, docs, new, t)
                diff = {
                    k: [x["crew"], alt[k]["crew"]]
                    for k, x in board.items()
                    if alt[k]["crew"] != x["crew"]
                }
                if checks[team] == "signed":
                    assert not diff
                result.append(
                    dict(
                        w=t,
                        previous=ref,
                        team=team,
                        checkout=checks[team],
                        reassigned=team in dispatch(oldboard, changed).values(),
                        diff=diff,
                    )
                )
        before, previous, submitted = h, pts, post
        h = record(h, pts, post)
    return result


if __name__ == "__main__":
    sys.stdout.write(
        encode(
            [replay(Path(sys.argv[1]), run, "--subsets" in sys.argv) for run in (1, 2)]
        ).decode()
    )
