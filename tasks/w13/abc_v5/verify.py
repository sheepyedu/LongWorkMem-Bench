"""Reconstruct route obligations from released records independently of the key."""

from . import circulation as c
from .desk import contract
from wallguard.audit import require


def resolve(rows):
    slip, holder, seat, grant, index, cls, rule, *receipts = rows
    if not all(rows):
        return None
    _, task, badge, packet, issue = slip.split(",")
    _, badge2, person = holder.split(",")
    _, person2, team = seat.split(",")
    _, team2, zones = grant.split(",")
    _, packet2, _, series = index.split(",")
    _, series2, _, zone, signed = cls.split(",")
    if (team, person, badge, packet, series, "signed", c.RULE) != (
        team2,
        person2,
        badge2,
        packet2,
        series2,
        signed,
        rule,
    ):
        return None
    allowed = zone in zones.split(" / ")
    if task == "issue":
        return ("block", "send")[allowed]
    _, target, custody = receipts[0].split(",")
    if target != issue:
        return None
    return (("confirm_empty", "supply"), ("recover", "retain"))[custody == "present"][
        allowed
    ]


def matrix(s):
    t = contract(s)
    points = [p for p in t["points"] if "pair" in p]
    seen = set()
    removed = flips = noise = history = 0
    for p in points:
        i, j = p["pair"]
        seen.add((i, j, p["review_copy"]))
        lines = [t["nodes"][k]["anchor"] for k in p["leaves"]]
        expected = p["action"]["operation"]
        require(resolve(lines) == expected, "route join")
        for k in range(len(lines)):
            a = lines.copy()
            a[k] = ""
            require(resolve(a) is None, "deletion")
            removed += 1
        a = lines.copy()
        zone = lines[5].split(",")[3]
        rights = lines[3].split(",")[2].split(" / ")
        alt = next(z for z in c.ZONES if (z in rights) != (zone in rights))
        a[5] = a[5].replace("," + zone + ",", "," + alt + ",")
        require(resolve(a) != expected, "flip")
        flips += 1
        a = lines.copy()
        fields = a[4].split(",")
        fields[2] = "Reformatted cover title"
        a[4] = ",".join(fields)
        require(resolve(a) == expected, "noise")
        noise += 1
        if p["review_copy"]:
            a = lines.copy()
            a[-1] = a[-1].rsplit(",", 1)[0] + (
                "," + "absent" if a[-1].endswith(",present") else ",present"
            )
            require(resolve(a) != expected, "custody")
            history += 1
    require(len(seen) == 32 and history == 16, "matrix")
    return dict(
        joins=len(seen),
        join_deletions=removed,
        classification_flips=flips,
        custody_flips=history,
        title_noise=noise,
    )
