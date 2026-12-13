"""Case correspondence is composed from the dated operational register and its actual exceptions."""

import random
from .catalogue import code
from .world import CUT, date

SITES = (
    "Warden Bay",
    "Ashford",
    "Cedar Quay",
    "Eastmere",
    "South Fork",
    "Rockwell",
    "Tern Hill",
    "North Loop",
    "Willow Creek",
    "Port Orley",
    "Calder Mill",
    "Beacon Park",
)
CLIENTS = (
    "Larkspur Works",
    "Grey Finch",
    "Solway Electric",
    "High Ridge",
    "Amity Fabrication",
    "Reed & Pike",
    "Westvale",
    "Parnell Group",
    "Glasswater",
    "Stanton Labs",
    "Carrick",
    "Hawthorn Products",
)
TEAMS = (
    "dispatch",
    "engineering",
    "commercial",
    "services",
    "procurement",
    "inventory",
    "collections",
    "quality",
)
PEOPLE = (
    "Morgan Vale",
    "Leah Kerr",
    "Oliver West",
    "Priya Shah",
    "Jamie Tan",
    "Ruth Bell",
    "Dylan Reid",
    "Avery Lin",
    "Casey Brooks",
    "Elliot Page",
    "Dana Cruz",
    "Marin Wells",
)
# A receiving unit, physical event, opposing document, custody decision and close-out test per workflow.
WORK = {
    "dispatch": (
        "pallet",
        "routing slot",
        "arrival scan",
        "carrier manifest",
        "reschedule the remaining dock slot",
        "settle the carrier charge",
        "dispatch bay",
        "arrival",
    ),
    "engineering": (
        "module",
        "commissioning window",
        "bench sign-off",
        "site acceptance pack",
        "carry the untested modules to the next bench",
        "release the integration hold",
        "test station",
        "commissioning",
    ),
    "commercial": (
        "unit",
        "quote tranche",
        "customer call-off",
        "signed quote",
        "hold the balance against the quoted tranche",
        "confirm the remaining price protection",
        "account desk",
        "call-off",
    ),
    "services": (
        "device",
        "repair visit",
        "field return",
        "service job card",
        "keep the unmatched devices on the visit list",
        "return the borrowed stock to stores",
        "field depot",
        "repair",
    ),
    "procurement": (
        "kit",
        "supplier release",
        "source inspection",
        "purchase schedule",
        "call for a split release from the supplier",
        "approve the matched invoice lines",
        "buying desk",
        "receipt",
    ),
    "inventory": (
        "carton",
        "transfer slot",
        "bin scan",
        "interplant transfer",
        "leave the difference in the transfer cage",
        "reopen the pick face for replenishment",
        "west stores",
        "transfer",
    ),
    "collections": (
        "instalment",
        "settlement batch",
        "bank match",
        "payer statement",
        "chase the remaining payer references",
        "clear the remittance suspense entry",
        "cash desk",
        "settlement",
    ),
    "quality": (
        "sample",
        "inspection run",
        "second reading",
        "inspection traveller",
        "retain the samples for an independent reading",
        "sign the lot disposition sheet",
        "quality room",
        "inspection",
    ),
}


def record(turn, index):
    rng = random.Random(f"dispatch/{turn}/{index}")
    team = rng.choice(TEAMS)
    due = rng.randrange(40, 601)
    arrived = due - rng.choice([0, 0, 0, 2, 3, 4, 7, 11, 15])
    price = rng.randrange(15, 980)
    return dict(
        record=code(f"row/{turn}/{index}", "OP"),
        month=rng.randint(CUT[turn - 1] + 1, CUT[turn]),
        site=rng.choice(SITES),
        customer=rng.choice(CLIENTS),
        desk=team,
        owner=rng.choice(PEOPLE),
        requested=due,
        received=arrived,
        price_usd=price,
        invoiced_usd=arrived * price,
        batch=code(f"batch/{turn}/{index // 3}", "BT"),
        shift=rng.choice(("early", "split", "late", "weekend")),
        day=rng.randint(2, 27),
    )


def passage(r, style=0):
    unit, slot, scan, form, hold, clear, location, act = WORK[r["desk"]]
    n = r["requested"]
    a = r["received"]
    diff = n - a
    who = r["owner"]
    client = r["customer"]
    site = r["site"]
    price = r["price_usd"]
    when = f"{date(r['month'])}-{r['day']:02d}"
    origin = f"{r['record']} / {r['batch']}"
    lead = [
        f"{who} took the {site} {slot} on {when} for {client}.",
        f"At {site}, the {when} {scan} reached {who} after the {r['shift']} shift.",
        f"{client} asked {who} to reconcile its {site} {slot} dated {when}.",
        f"The {site} {location} forwarded {who} the {client} packet dated {when}.",
        f"During the {r['shift']} shift on {when}, {who} reopened {client}'s {site} file.",
        f"For {client}, {who} matched the {when} {form} to the {site} {scan}.",
    ][style % 6]
    detail = [
        f"The original {form} calls for {n} {unit}s. The {scan} covers {a} at USD {price} each.",
        f"The {slot} carried {n} {unit}s at USD {price}; {a} appear in the signed {scan}.",
        f"At USD {price} per {unit}, the {form} reserved {n}; the {location} acknowledged {a}.",
        f"{a} of {n} requested {unit}s reached the {act} stage at the agreed USD {price} rate.",
    ][(style // 3) % 4]
    if diff:
        end = [
            f"Keep USD {diff * price:,} open against {client} until the {location} can {hold}.",
            f"The remaining {diff} {unit}s explain the USD {diff * price:,} balance. {who} will {hold}.",
            f"{site} approved USD {a * price:,} and held USD {diff * price:,}. The next shift should {hold}.",
        ][style % 3]
    else:
        end = [
            f"On {who}'s signature the {location} may {clear} for USD {a * price:,}.",
            f"{client}'s USD {a * price:,} total matches the {scan}; {who} can now {clear}.",
            f"No quantity remains at {site}. The {form} supports USD {a * price:,}.",
        ][style % 3]
    return f"{origin}. {lead} {detail} {end}"


def notes(turn, rows, seed, words, style):
    rng = random.Random(str(seed))
    # The narrative is a filtered, ordered reading of actual entries in this release's registers.
    focus = rng.choice(TEAMS)
    site = rng.choice(SITES)
    selected = sorted(
        rows, key=lambda r: (r["desk"] != focus and r["site"] != site, rng.random())
    )
    out = []
    count = 0
    for i, r in enumerate(selected):
        note = passage(r, rng.randrange(72))
        if style == "hearing":
            note = f"{r['owner']} ({r['desk']}): " + note
        if style == "minutes" and i % 4 == 0:
            note = f"\nDecision record {i // 4 + 1}. " + note
        out.append(note)
        count += len(note.split())
        if count >= words:
            break
    return out
