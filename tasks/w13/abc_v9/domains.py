"""Offline sensitivity only. No additional model calls."""

from .worlds import OUT, read, alter, solve, execute, require, witness, write


def enumerate_states(cases):
    evidence = []
    for case in cases:
        jobs = case["jobs"]
        results = []
        for mask in range(16):
            rows = case["rows"]
            for bit in range(4):
                if mask & (1 << bit):
                    rows = alter(rows, bit)
            results.append(solve(jobs, rows)["operations"])
        checks = [witness(case, bit) for bit in range(4)]
        for mask, actual in enumerate(results):
            for bit, pair in enumerate(checks):
                target = results[mask ^ (1 << bit)]
                stale = execute(jobs, target, actual)
                changed = [k for k, v in stale.items() if not v["ok"]]
                require(changed == [pair["flips"]], "unexpected interaction")
                require(
                    stale[changed[0]]["exposed"] + stale[changed[0]]["denied"] == 1,
                    "no physical difference",
                )
        evidence.append(
            dict(
                key=case["key"],
                refs=[p["ref"] for p in checks],
                depends=[p["flips"] for p in checks],
                stable=[p["same"] for p in checks],
                outcomes=results,
            )
        )
    return evidence


if __name__ == "__main__":
    write(OUT / "domains.json", enumerate_states(read(OUT / "cases.json")))
