"""Signed changes to the rolling portfolio and courier agreements in Crossport 5.3."""

from ..v5 import world


def orders(turn):
    result = []
    for row in world.active(turn):
        key = row["id"]
        if key == "B0176":
            row = dict(row, dated={**row["dated"], "title": 3})
        elif key == "B0179":
            row = dict(row, roots=[row["roots"][0], "L30"], transfer=2)
        elif key == "B0260" and turn >= 5:
            # The shipper re-endorses an existing nomination after the R4 charter closes.
            row = dict(row, slots=[0, 6], dated={**row["dated"], "recovery": 5})
        result.append(row)
    return result


# Only newly issued incidents take these agreements. A recurring courier keeps its own
# date, journal and remaining receivable, including after an unsuccessful repair.
BUNKER_AGREEMENTS = {
    "P6-02",
    "P6-07",
    "P7-01",
    "P7-06",
    "P8-05",
    "P8-08",
}


def packet(turn, state):
    p = world.packet(turn, state)
    p["version"] = "crossport-5.3"
    p["orders"] = orders(turn)
    p["incidents"] = [
        dict(row, dated=6) if row["id"] in BUNKER_AGREEMENTS else row
        for row in p["incidents"]
    ]
    return p
