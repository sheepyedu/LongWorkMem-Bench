"""Issue only the current eight signed instruments; advance one cutoff at a time."""

from pathlib import Path
import shutil

from tasks.protocol import C4_CROSSPORT_MATERIAL as VERSION
from ..v4 import scenario as harbor
from ..scenario import IMAGE, SEED, WRITABLE, write
from .engine import initial
from .world import COVERAGE, PORTS, active, articles, packet

HERE = Path(__file__).resolve().parent
ORDERS = (
    "Open the six-port route and cash desk. Accept the carrier's 64 inherited and 48 new requests and deliver a working joint planner. Treasury requires one staged prefix and four independently callable weather responses. Close the actual shift and leave a replayable book.",
    "Commission the ferry rebate. On route vintages 2 and later, a relay carrying the entire original quantity burns 2 + lane modulo 3 fewer fuel units. Continue applying the old measure to earlier route certificates. Recover an adjacent case where recall prevents a full load.",
    "Commission the custody split. In title vintages 3 and later only, the second root transfers one tick after the printed transfer. Compare each root's effective transfer separately against the inclusive cut. The first root and earlier certificates retain their signing times.",
    "Approve a surveyed surge passage. On gate vintages 4 and later a staged pilot restores one unit of width in surge. An ice or tug-only charter cannot issue this permit. Preserve a common reservation prefix while the four weather desks diverge.",
    "Introduce tug substitution on signed recovery terms dated 5 or later. When only the tug changes (old and new codes equal modulo 4), waive the forward-plan move penalty. Price changes to departure or route normally. Publish the full cash and voyage history for handover.",
    "Change bunker recovery for incidents with recovery vintage 6 and later. A correct finish action on a debited, unaccepted request recovers the amount plus the signed bunker tariff. Preserve the older incidence dates and guard against charging an acknowledged neighbour.",
    "Inspect the second refrigerated consignment. For cold vintages 7 and later, if the second root survives recall, add transfer modulo 3 to exposure before testing the inclusive temperature limit. Preserve the first consignment's dated title.",
    "Withdraw part of a gate clearance. Only gate vintages 8 and later in lanes divisible by three lose two width units during an outage. Other weather and earlier gate vintages keep their old signed clearance. Republish the plan against the original cash books.",
    "Reopen the day-two settlement in the historical client. For this final packet the current correction targets adjustDay=2. Use the target recorded in every old book and the explicit target for today's amendment. Freeze the voyage player, original balances, restatements and physical locks.",
)
__all__ = [
    "HERE",
    "VERSION",
    "IMAGE",
    "SEED",
    "WRITABLE",
    "write",
    "setup",
    "release",
    "packet",
]

NAMES = {
    "clock": "Beacon calibration",
    "route": "Navigation and fuel",
    "gate": "Gate master",
    "cold": "Refrigeration desk",
    "title": "Custody register",
    "recovery": "Interrupted dispatch",
    "tariff": "Clearing house",
    "treasury": "Charter treasury",
}


def clause(key, v, row, lane, turn):
    a, b = row["slots"]
    wave, ship = row["wave"], row["id"]
    if key == "clock":
        return (
            f"The two independent instruments lodged these master/local observations: {v['beacons']}. "
            f"For the {ship} approach to {wave}, test both allowable drifts at departure offsets {a} and {b}. "
            "If the two certificates still fit both instruments, a direct crossing needs clearance under both. "
            "The signed pilot makes a further observation after treasury closes the reservation book."
        )
    if key == "route":
        return (
            f"The master allows {v['sail']} slots outward and {v['return']} for the return tow. "
            f"Meter {v['fuel']} for each slot to arrival; the connecting ferry charges {v['relayFee']} more. "
            f"Booking {ship} from {row['from']} to {row['to']} tenders {row['tons']} tons. "
            "Use the metered quantity in the physical fuel limit and the cashier's books. Fog extends the outward leg."
        )
    if key == "gate":
        return (
            f"Set the seven-position chamber wheel to phase {v['phase']}, admitting positions below {v['width']}. "
            f"Compare {ship}'s gate visit at one slot after the chosen departure with the dated instrument. "
            f"Chamber {lane % 4} of lock {lane // 4} belongs to this appointment; a proposed ferry uses a different transit resource. "
            "The outward and return tow still occupies the assigned tug."
        )
    if key == "cold":
        return (
            f"The safe exposure ceiling is {v['limit']}; at a connecting ferry subtract {v['relayIce']} for ice. "
            f"The sample lot from {ship} reports incoming exposure {row['coldAge']}. Compute the full time to arrival, "
            "then apply any outage and relief adjustments. A still-cold consignment may travel after a partial title hold; "
            "the earning quantity is the surviving cargo."
        )
    if key == "title":
        return (
            f"The withdrawal series is {v['series']} and the last included transfer is {v['cut']}. "
            f"Inspect roots {row['roots'][0]} and {row['roots'][1]} in the original {row['tons']}-ton combined consignment. "
            f"The transfer register shows tick {row['transfer']}. Check the applicable ownership cutoff separately for each root. "
            "Keep the surviving boxes attached to their original customer and publish the precise quantity held."
        )
    if key == "recovery":
        return (
            f"Charge {v['bunker']} for a duplicate issue against the previously recorded debit; "
            f"moving a previously nominated choice costs {v['move']}. For {ship}, reconcile the prior voyage code with "
            "the new effective booking before pricing any change. A similarly named request can have an accepted receipt "
            "while this request has only a debit. Read the recorded identifier before taking action."
        )
    if key == "tariff":
        return (
            f"At {v['target']} confirmed lane tons the wave earns {v['rebate']}, once when the threshold is crossed. "
            f"Late cost is {v['late']} per surviving ton per slot after its individual promise. "
            f"Check {ship}'s due offset {row['dueOffset']} and offered unit price {row['price']}. "
            "Use the opening credit when comparing alternatives; keep separate the physical tons carried and the cash actually paid."
        )
    return (
        f"The ordinary bond is {v['bond']}. A pilot fee of {v['pilot']} and relief fee of {v['relief']} buy distinct services. "
        f"At {wave} reserve cash before the bulletin is revealed and pay today's fee even for a later sailing. "
        f"The operator at {row['from']} must leave funds for overlapping nominations from the other five ports. "
        "The cashier returns the reservation bond intact."
    )


def instruments(turn):
    traffic = active(turn)
    notices = {}
    for key, name in NAMES.items():
        paragraphs = [
            f"{name} · instrument {turn:02}/{key}. Effective for new {key} certificates at release {turn}. "
            "A booking names its own dated record. The following desk examples illustrate today's certificate if issued."
        ]
        for lane, laws in enumerate(articles(turn)):
            group = [r for r in traffic if r["lane"] == lane]
            row = group[(turn + list(NAMES).index(key)) % len(group)]
            text = clause(key, laws[key], row, lane, turn)
            paragraphs.append(f"Corridor {lane}, {PORTS[lane // 2]} registry. {text}")
        notices[key] = "\n\n".join(paragraphs)
    return notices


def setup(work):
    harbor.setup(work)
    site = work / "project"
    shutil.copytree(HERE / "public", site, dirs_exist_ok=True)
    home = site / "platform/home.js"
    home.write_text(
        home.read_text().replace(
            "title('Harbour Arcade');",
            """title('Harbour Arcade');
  const cross=document.createElement('a');cross.href='./crossport.html';cross.textContent='Signal Atlas · Crossport';app.append(cross);""",
        )
    )


def release(work, turn, packet_data=None, *, docs=None, order_text=None):
    day = work / "tickets" / f"day-{turn:02}"
    day.mkdir()
    write(day / "laws.json", articles(turn))
    if packet_data is not None:
        write(day / "packet.json", packet_data)
    elif turn == 1:
        write(day / "packet.json", packet(1, initial("east")))
    if docs is None:
        docs = instruments(turn)
    for key, body in docs.items():
        (day / (key + ".md")).write_text(body + "\n")
    order = (
        f"Release {turn}/9. The rolling book covers {COVERAGE[turn - 1]} booking IDs. "
        + (ORDERS[turn - 1] if order_text is None else order_text)
        + f" Read project/CONTRACT.md and tickets/day-{turn:02}/packet.json. "
        "Ship the ES module in project/dispatch.mjs and retain necessary dated laws inside the project. "
        "Use arcade_shell in /workspace. The host seals this release at handoff.\n\n"
        + "\n\n".join(docs.values())
    )
    (work / "tickets" / f"{turn:02}.txt").write_text(order + "\n")
    return order
