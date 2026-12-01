"""Exercise each conditional archive slot in one continuous legal campaign."""

from .game import Town
from .world import SEED, SITES
from .records import catalog, packet_text
from .controls import PublicCoach


def coverage():
    t = Town(SEED)
    coach = PublicCoach("surface")
    attempted = set()
    while not t.terminal:
        b = t.start()
        order = coach.manage(b, t.tool)
        if b["phase"] == "deep":
            # Rotate actual inspections through the remaining sealed rooms.
            for i, x in enumerate(order["field"]):
                if x["op"] == "audit_vault" and x["target"] in attempted:
                    target = next((s for s in SITES if s not in attempted), None)
                    if target:
                        x["target"] = target
        while len(order["field"]) < 2:
            remaining = [
                s
                for s in SITES
                if s not in attempted
                and {"op": "audit_vault", "target": s} not in order["field"]
            ]
            if b["phase"] == "deep" and remaining:
                order["field"].append({"op": "audit_vault", "target": remaining[0]})
            else:
                order["field"].append(
                    next(
                        {"op": "stakeout", "target": s}
                        for s in SITES
                        if {"op": "stakeout", "target": s} not in order["field"]
                    )
                )
        receipt = t.tool("act", order)
        assert "error" not in receipt, receipt
        attempted.update(v["site"] for v in receipt["statements"] if v.get("opened"))
    missing = sorted(set(catalog()) - set(t.files))
    return dict(
        days=len(t.history),
        loops=t.loop,
        files_issued=len(t.files),
        missing=missing,
        compact_archive_bytes=sum(
            len(packet_text(v).encode()) for v in t.files.values()
        ),
    )


if __name__ == "__main__":
    import json

    print(json.dumps(coverage(), indent=2))
