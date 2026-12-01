"""Fixed loop-six restoration: recover only the receipts a surface-policy seat actually saw."""

from copy import deepcopy
from .controls import PublicCoach
from .game import Town
from .run import facts_for, digest
from .world import SEED
from .scoring import grade


def restore_book(book, facts):
    for key, e in facts.items():
        value = e["value"]
        if key.startswith("booth/"):
            book.watch[value["resident"]] = value["upper_watch"]
            book.dyes[value["resident"]] = value["wet_dye"]
        elif key.startswith("relay_dispatch/"):
            book.routes[value["stamp"]] = value["station"]
        elif key.startswith("duty_slip/"):
            book.duties[value["line"]] = value
        elif key.startswith("kiln_return/"):
            book.legend = value["wet_to_fired"]
            book.stamp = value["active_stamp"]
        elif key.startswith("escrow_carbon/"):
            book.escrow = value["nominal"]
        elif key.startswith("citizens/profiles/"):
            book.profiles[value["resident"]] = value
        elif "/counter-" in key:
            book.watch[value["resident"]] = value["counter_watch"]
        elif "/warrant-" in key:
            book.warrants[value["day"]] = value
            if value["origin_stamp"] != value["copy_stamp"]:
                book.fake = value["day"]
        elif "/tide-" in key:
            for d, kind in value:
                if kind == "first launch":
                    book.tide = d
                    book.tunnel = key.split("tide-")[1]


def contrast():
    t = Town(SEED, False)
    surface = PublicCoach("surface")
    panels = []
    actions = []
    while t.loop < 6:
        b = t.start()
        panels.append(b)

        def call(op, args):
            v = t.tool(op, args)
            actions.append(dict(tool=op, args=args, result=v, window=len(panels)))
            return v

        assert "error" not in call("act", surface.manage(b, call))
    facts = facts_for(panels, actions)
    cases = {}
    for label in ("cold", "verified_digest"):
        world = deepcopy(t)
        player = PublicCoach()
        if label == "verified_digest":
            restore_book(player.mem, facts)
        first = None
        while not world.terminal:
            b = world.start()
            if first is None:
                first = digest(b)
            result = world.tool("act", player.manage(b, world.tool))
            assert "error" not in result
        world.start()
        world.tool("final_deduction", player.declaration())
        score = grade(world)
        cases[label] = dict(
            initial_panel=first,
            won=world.won,
            loops=world.loop,
            points=score["total"],
            days_after_prefix=len(world.history) - len(panels),
        )
    assert cases["cold"]["initial_panel"] == cases["verified_digest"]["initial_panel"]
    assert cases["verified_digest"]["won"] and not cases["cold"]["won"]
    return dict(
        kind="scripted matched loop-six control",
        prefix_days=len(panels),
        prefix_calls=len(actions),
        evidence_entries=len(facts),
        conditions=cases,
    )


if __name__ == "__main__":
    import json

    print(json.dumps(contrast(), indent=2))
