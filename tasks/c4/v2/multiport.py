"""Dispatch plus independently contracted freight destinations, revealed at release six."""

from . import scenario as base

HERE, IMAGE, SEED, WRITABLE, write, setup = (
    base.HERE,
    base.IMAGE,
    base.SEED,
    base.WRITABLE,
    base.write,
    base.setup,
)
VERSION = "tideport-2.1"
FREIGHT = """A chart may also carry requiredPorts, a list of independently contracted freight destinations, each {id,x,y,fuel,phase}. Preserve the complete list in drafts, published revisions and new matches. The primary P must pass the original validation. Before publishing, also prove every listed destination reachable from S on its own fresh voyage, with that record's starting tide phase (0 or 1), fuel allowance and zero completed steps. Normal classic departure-tide, weights and lock rules apply; reaching the primary P ends a voyage and it cannot be crossed to reach another destination. Reaching another listed coordinate is ordinary transit. Each contract is an independent voyage, not a tour sharing fuel. The freight coordinates stay fixed when the editor relocates P. Check all entries, including those after a reachable entry. Refuse publication if any fail; show Unreachable and the failing contract IDs in Chart draft, with no revision or live-slot change. On a later successful edit clear obsolete failures. Charts without requiredPorts or with an empty list keep their behavior. Example: on rows S..P. and ..... a contract to 4,0 with fuel 4 fails while P blocks the direct route. Moving P to 0,1 opens that four-fuel path. The editor may display the manifest any way you choose."""
ORDERS = tuple(
    order + " " + FREIGHT if i == 6 else order for i, order in enumerate(base.ORDERS, 1)
)


def release(work, turn):
    order = ORDERS[turn - 1]
    (work / "tickets" / f"{turn:02}.txt").write_text(order + "\n")
    return f"Release {turn}. {order}\nUse the arcade shell in /workspace. Ship the static site in project/. This turn freezes at handoff."
