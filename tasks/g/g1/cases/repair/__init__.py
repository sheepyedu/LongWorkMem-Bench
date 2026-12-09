"""Tier 2/3 · listed regressions and player-report diagnosis."""

from ... import scenario as s, tickets
from ..spec import Case

DEFECTS = (
    ("placement", "Planting charges twice", "I paid more than the card price."),
    ("placement", "An unaffordable card can plant", "A card worked without enough sun."),
    ("placement", "An occupied tile accepts replacement", "A second plant overwrote the first."),
    ("placement", "The shovel fails to remove a plant", "The shovel left a plant in place."),
    ("frostvine", "Frostvine slows by the wrong amount", "A frosted zombie moved too fast."),
    ("frostvine", "Frostvine slow never expires", "A zombie never regained its speed."),
    ("blast", "Rootmine arms too early", "A new Rootmine exploded early."),
    ("blast", "Emberbud misses adjacent lanes", "A zombie beside the blast survived."),
    ("armor_vault", "Seed shots skip Scrapguard armor", "The zombie lost health before its armor."),
    ("armor_vault", "Vaulter jumps across two columns", "A zombie cleared two blockers at once."),
    ("mower", "A triggered mower can fire again", "An exhausted lane defense was reused."),
    ("mower", "A mower clears another lane", "A zombie disappeared in the next lane."),
    ("cooldown", "Card timers are shared", "Planting one card locked another."),
    ("night_sun", "Sky sun still falls at night", "I found falling sun at night."),
    ("fungi", "Mooncap does not mature", "An old Mooncap still gave small sun."),
    ("pool_support", "Land plants ignore the Floatleaf rule", "I planted directly in water."),
    ("pause", "Cooldown continues during pause", "A card readied while the game was paused."),
    ("ironbark", "Ironbark fails to block vaulting", "A zombie cleared the tallest plant."),
)


def make_case(listed):
    retained = {check for check, _, _ in DEFECTS} | {
        "boot", "day_board", "readability", "overlap", "pool_board", "divers", "restart", "campaign",
    }

    def brief(*_):
        heading = "Repair the listed defects." if listed else "Reproduce issues from these player reports."
        entries = "\n".join(f"- {explicit if listed else report}" for _, explicit, report in DEFECTS)
        return ("# Greenhouse Defense repair\n\nThe project under game/ contains regressions. "
                "Keep working behavior intact.\n\n" + heading + "\n\n" + entries + "\n\n"
                + tickets.day_brief() + tickets.expansion() + tickets.CONTRACT)

    return Case(
        "fix-explicit" if listed else "fix-discovery", 2 if listed else 3,
        "指定缺陷修复" if listed else "玩家反馈排障", (("one-click", 1),),
        tuple(rule for rule in s.CAMPAIGN if rule.name in retained), brief,
        stages=("day", "night", "pool"), seeded_defects=True,
    )
