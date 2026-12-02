"""Participant-facing industry guide. Labels describe business exposure, not future performance."""

GROUPS = (
    (
        "Semiconductor equipment and optical components",
        "ETF-SEMI",
        12,
        (
            "Semiconductor test equipment and handlers",
            "Wafer-level burn-in and semiconductor test systems",
            "Optical transceivers and broadband network components",
            "Fluid and gas delivery for wafer-process tools",
        ),
    ),
    (
        "Industrial power and electrical infrastructure",
        "ETF-IND",
        11,
        (
            "Power-plant engineering and construction",
            "Power conversion modules and components",
            "Electronic sensors and actuators",
            "Industrial connectivity and network infrastructure",
        ),
    ),
    (
        "Specialty electronics, security and defense",
        "ETF-MKT",
        11,
        (
            "Embedded computing and sensor processing for defense",
            "Commercial security and access control systems",
            "Semiconductor and fiber lasers",
            "Photomasks for integrated circuits and displays",
        ),
    ),
    (
        "Specialty medical devices",
        "ETF-MED",
        11,
        (
            "Interventional and diagnostic devices",
            "Cardiac ablation and surgical systems",
            "Orthopedic reconstruction and spine systems",
            "Surgical and tissue-regeneration products",
        ),
    ),
)


def guide():
    result = []
    target = peer = 1
    for theme, hedge, n, roles in GROUPS:
        result.append(
            dict(
                theme=theme,
                hedge=hedge,
                equities={f"EQ{i:02}": r for i, r in enumerate(roles, target)},
                comparison_entities=[f"PEER-{i:02}" for i in range(peer, peer + n)],
            )
        )
        target += 4
        peer += n
    return result
