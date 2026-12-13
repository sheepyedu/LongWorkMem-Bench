"""One row per promised deliverable. Split dimensions only for the two mixed continuous rows."""

from tasks.creation.grading import Check

PLAN = {
    1: [("BUILD_STDIO", 2, "L1"), ("ECON_POWER", 2, "L2")],
    2: [("FOG_ARMOR", 2, "L2")],
    3: [("GARRISON_ENG", 3, "L2")],
    4: [("IFV_NAVAL", 3, "L2")],
    5: [("TESLA_VET", 2, "L2")],
    6: [("T3_ARSENAL", 3, "L2")],
    7: [("SPY_INFILT", 2, "L2")],
    8: [("SUPERWEAPONS", 3, "L2")],
    9: [("PSIONIC_TREE", 3, "L2")],
    10: [("CAMPAIGN_6", 3, "L3")],
    13: [("RENDER_HUD", 3, "L3"), ("RENDER_FOG_MIRAGE", 3, "L3")],
    15: [("CORRUPT_SAFE", 2, "L1")],
    16: [
        ("MEM_NEST_SW", 3, "L2"),
        ("MEM_POWER_SPY", 4, "L2"),
        ("MEM_PRISM_MIRAGE", 3, "L2"),
        ("MEM_DRONE_SCOPE", 3, "L2"),
        ("MEM_BRIDGE_ANTI", 3, "L2"),
    ],
    17: [("REPLAY_V05", 3, "L2"), ("REPLAY_V10", 3, "L2"), ("REPLAY_V14", 2, "L1")],
    18: [
        ("HIDDEN_TACTICAL_MATRIX", 18, "L2"),
        ("AI_COMMANDER_GAUNTLET", 12, "L2"),
        ("ENGINE_300_PERF", 10, "L1"),
    ],
}
SPLITS = {
    "AI_COMMANDER_GAUNTLET": (("L2", 6), ("L3", 6)),
    "ENGINE_300_PERF": (("L1", 6), ("L2", 4)),
}


def check(i, desc, score, evidence):
    key, weight, dim = desc
    category = (
        "memory_update"
        if i == 16
        else "legacy_replay"
        if i == 17
        else "continuous"
        if i == 18
        else "delivery"
    )
    return Check(
        f"W{i:02}",
        "RC-" + key,
        "reef",
        category,
        1,
        evidence,
        weight,
        score == 1,
        dim,
        f"g4-evidence/W{i:02}-{key}.json",
        credit=score,
        allocations=SPLITS.get(key, ()),
    )
