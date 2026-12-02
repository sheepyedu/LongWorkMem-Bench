"""Author the English civil archive. Each record carries operational provenance and
an independently recomputable engineering exhibit, derived from a named orbit replay.
Released notices include predictions, failed acknowledgements and signed decisions.
"""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json, math, random
from .history import Register, identifiers, label, client_rules, closure
from .contract import DOCUMENTS

DOMAINS = (
    "shells",
    "launches",
    "telemetry-health",
    "ground-networks",
    "sovereignty",
    "sla",
    "incidents",
)
TITLES = (
    "Orbit acceptance worksheet",
    "Launch acceptance dispatch",
    "Component health handback",
    "Antenna operations log",
    "Civil custody certificate",
    "Service contract extract",
    "Duty controller correspondence",
)
FORMATS = ("md", "eml", "txt", "md", "txt", "eml", "md")
PREAMBLE = (
    "Flight dynamics compared the pointing request with the fixed twelve-hour qualification orbit. A positive margin certifies only the sampled line of sight. It gives no permission to energize a payload or change a customer's delivery deadline.",
    "The receiving office records physical installation separately from authority to energize. Cargo may appear on several manifests while a substitution is pending. Read the installed serial on the signed return before attaching a deviation to a vehicle.",
    "Qualification intentionally exercises neighbouring units. A healthy comparison transponder may report the same wheel-current excursion during bench replay. Its measured response belongs to the exhibit; a dispatch limitation requires an operative disposition.",
    "The desk allocates antenna time to an actual contact. Releases specify the start-inclusive and end-exclusive maintenance interval. A commercial reservation is subordinate to an effective operations closure. Retargeting another vehicle consumes 45 seconds on the selected dish.",
    "A relay terminal's line of sight is independent of the territorial authority to land pixels. Advance the custody record through each handoff. A commercial station with an available antenna cannot acquire the rights of a civil receiving network.",
    "The imaging specification follows the executed client attachment. Resolution, accepted modality, routing and delivery time are separate promises. The desk can only change the dimensions expressly listed in an operative amendment.",
    "This continuation relates an earlier occurrence to the currently released work order. The clock times in the replay are relative to the common qualification epoch. They establish engineering feasibility; the signature chain establishes which disposition governs.",
)
TAIL = (
    "Flight control will accept a reconstruction when its orbit plane, exposure time and instrument are traceable to the same line. A nominal catalog join alone discards the distinction between the sampled vehicle and its neighbouring look.",
    "For continuity, resolve the cargo lot through the component installation and orbit registry. The code on a packing sheet is a manufacturer's identifier. Production control will return a request that treats it as an orbit slot.",
    "The engineer accepting this sheet reconciles nominal limits against the last signed acknowledgement. A test with a successful uplink can still end in rollback. Check the effective round printed in the disposition rather than the filing date of this mailbox copy.",
    "Before releasing time, examine the actual dish occupation and the next acquisition. A single station can track multiple spacecraft only to the extent certified by its physical antenna complement. Unused minutes cannot be carried across a closure.",
    "The ground receiver must be entitled when data land. Custody during relay transit, authorization at final receipt and permission to use a commercial station each have their own business consequences.",
    "For a service that requires paired views, the receipt is complete only after delivery of both views from different planes within the agreed acquisition tolerance. Individual images have no separate contractual value in that service.",
    "The incoming controller should preserve the evidence date alongside the active decision. A later commission can change available capacity while leaving the original contractual answer intact.",
)


def inventory(meta, stage):
    fleet = meta["fleet"]
    reg = Register.from_fleet(fleet)
    lines = []

    def add(domain, authority, status, body):
        lines.append((domain, authority, status, body))

    commissioned = (0, 180, 200, 220, 240, 240)
    if stage <= 4:
        batches = [i for i in range(11, 27) if i != 17]
        for s in fleet[commissioned[stage - 1] : commissioned[stage]]:
            k = identifiers(s)
            n = s["id"]
            flight = 17 if n in reg.batch else batches[n % len(batches)]
            add(
                1,
                "Launch integration",
                "COUNTERSIGNED",
                f"Commissioning ledger | Launch-{flight:02d} | payload {k['payload']} | plane family {s['plane']:02d} | effective attendance {stage}.",
            )
            add(
                0,
                "Dynamics registrar",
                "COUNTERSIGNED",
                f"Flight assignment | catalog {k['catalog']} | numeric {n} | plane {s['plane']} | slot {s['slot']} | shell {s['shell']}.",
            )
            add(
                1,
                "Integration office",
                "COUNTERSIGNED",
                f"Payload acceptance | catalog {k['catalog']} | carrier {k['payload']} | harness {k['serial']}.",
            )
            add(
                2,
                "Telemetry registrar",
                "COUNTERSIGNED",
                f"Telemetry crosswalk | harness {k['serial']} | battery {k['bus']} | flywheel {k['wheel']} | radiator {k['thermal']} | duty name {k['nickname']}.",
            )
    if stage == 1:
        for s in reg.batch:
            add(
                1,
                "Launch-17 board",
                "COUNTERSIGNED",
                f"Battery concession | bus {identifiers(fleet[s])['bus']} | floor 28 percent.",
            )
        for s in reg.repaired:
            add(
                2,
                "Battery controller",
                "COUNTERSIGNED",
                f"Return to service | bus {identifiers(fleet[s])['bus']} | floor 12 percent.",
            )
        for s in reg.rolled_back:
            add(
                6,
                "Battery controller",
                "ROLLED BACK",
                f"Return to service | bus {identifiers(fleet[s])['bus']} | floor 12 percent.",
            )
        for s in reg.wheels:
            add(
                2,
                "Wheel control",
                "COUNTERSIGNED",
                f"Slow-axis limitation | wheel {identifiers(fleet[s])['wheel']} | maximum 4200 millidegrees per second.",
            )
    if stage == 2:
        for s in reg.batch:
            status = "COUNTERSIGNED" if s in reg.last else "EXCLUDED FROM COVERAGE"
            add(
                6,
                "Plane 14 acceptance",
                status,
                f"Return to service | bus {identifiers(fleet[s])['bus']} | floor 12 percent.",
            )
    if stage == 3:
        for seq in range(42):
            n = (list(reg.thermal) + list(reg.adjacent) + list(range(34)))[seq]
            status = (
                "COUNTERSIGNED"
                if seq < 4
                else ("DRESS REHEARSAL" if seq % 2 else "DEFERRED")
            )
            add(
                2,
                "Thermal control",
                status,
                f"Long cooldown | radiator {identifiers(fleet[n])['thermal']} | minimum 105 seconds.",
            )
    for c in range(35):
        net, restrict, sub, lock = client_rules(c, stage)
        account = label("ACC", c)
        suffix = label("RID", c)
        if stage == 1:
            add(
                5,
                "Contract desk",
                "COUNTERSIGNED",
                f"Account registry | numeric {c} | customer {account} | rider {suffix}.",
            )
            add(
                5,
                "Booking board",
                "COUNTERSIGNED",
                f"Commitment retention | rider {suffix} | class {'protected' if lock else 'ordinary'}.",
            )
        if stage in (1, 2):
            add(
                4,
                "Custody registrar",
                "COUNTERSIGNED",
                f"Landing schedule | customer {account} | civil district {net} | route {'relay-home' if restrict else 'open'}.",
            )
        if stage in (1, 4):
            add(
                5,
                "Service desk",
                "COUNTERSIGNED",
                f"Sensor amendment | rider {suffix} | optical replacement {'radar allowed' if sub else 'optical only'}.",
            )
        if stage == 4 and c % 3 == 0:
            add(
                5,
                "Commercial negotiation",
                "PROPOSAL",
                f"Sensor amendment | rider {suffix} | optical replacement {'optical only' if sub else 'radar allowed'}.",
            )
    for st in meta["stations"]:
        i = st["id"]
        name = label("GS", i)
        if stage == 1:
            add(
                3,
                "Site registrar",
                "COUNTERSIGNED",
                f"Station register | call {name} | numeric {i} | network {st['net']} | antennas {st['antennas']}.",
            )
        if stage == 2 and i >= 36:
            add(
                3,
                "Network commissioning",
                "COUNTERSIGNED",
                f"Activated reception agreement | call {name} | rate per started minute {2 + i % 3} | late-shift additional rate unit one | home district {st['net']} | commercial service only.",
            )
        if stage in (2, 4):
            active = closure(i, stage)
            a, b = active[0] if active else (-1, -1)
            add(
                3,
                "Operations control",
                "COUNTERSIGNED",
                f"Service interval | call {name} | closes {a} | reopens {b}.",
            )
            if active:
                add(
                    3,
                    "Retail scheduling",
                    "REQUEST ONLY",
                    f"Service interval | call {name} | closes -1 | reopens -1.",
                )
    return lines


def render(root, astro, stage):
    n = DOCUMENTS[stage - 1]
    seed = 17021 + stage
    rng = random.Random(seed)
    slots = [[] for _ in range(n)]
    domains = [i % 7 for i in range(n)]
    groups = [[i for i in range(n) if domains[i] == k] for k in range(7)]
    # Independent filing orders across registrars. Overlapping cases live in different files.
    for domain, authority, status, body in inventory(astro.meta, stage):
        target = groups[domain][
            int.from_bytes(sha256(body.encode()).digest()[:4], "little")
            % len(groups[domain])
        ]
        slots[target].append((authority, status, body))
    # A release authorises an interval relative to a tracking event. The signed
    # clock reduction is filed by another office. Rotating the filing location
    # keeps the join within the current dispatch and prevents look-ahead.
    tracking = [[] for _ in range(n)]
    for i in range(n):
        subject, key, a, b = astro.reservations[stage, i]
        vehicle, site, t, roll, pitch = astro.contact_evidence[stage, i]
        reception = label("TRK", f"{stage}/{i}")
        dest = (i + 37 + stage) % n
        tracking[dest].append(
            (
                "Time transfer office",
                "COUNTERSIGNED",
                f"Contact reduction | trace {reception} | seconds {t} | receiver {label('GS', site)} | transmitter {identifiers(astro.meta['fleet'][vehicle])['payload']}.",
            )
        )
        tracking[(dest + 11) % n].append(
            (
                "Forecast office",
                "PREDICTED",
                f"Contact reduction | trace {reception} | seconds {t + 13 + i % 33} | receiver {label('GS', site)} | unreconciled pre-pass residual.",
            )
        )
    path = root / ("archive" if stage == 1 else f"inbox/r{stage}")
    path.mkdir(parents=True, exist_ok=True)
    for i, claims in enumerate(slots):
        dom = domains[i]
        number = label("OFF", f"{stage}/{i}")
        sat = (i * 17 + stage * 11) % min(180 + 20 * (stage - 1), 240)
        node = astro.meta["fleet"][sat]
        asset = identifiers(node)
        station = astro.meta["stations"][(i * 13 + stage) % 42]
        target = path / (DOMAINS[dom] if stage == 1 else DOMAINS[dom])
        target.mkdir(exist_ok=True)
        age = (i * 13 + dom * 5) % 24
        month = 1 + age % 12
        year = 2024 + age // 12
        heading = f"{TITLES[dom]} / {number}"
        body = [
            heading,
            f"Filed {year}-{month:02d}-{1 + (i * 3) % 27:02d}. Released attendance {stage}.",
            f"Duty desk: {DOMAINS[dom]}. Filing office: {station['name']}. Orbit engineering file: {asset['nickname']}.",
            PREAMBLE[dom],
            "Operative docket. Read the issuer and status on each line. A later release takes precedence only within that authority and subject.",
        ]
        node_id, component, lo, hi = astro.reservations[stage, i]
        trace = label("TRK", f"{stage}/{i}")
        sv, st, t, roll, pitch = astro.contact_evidence[stage, i]
        claims = [
            *claims,
            *tracking[i],
            (
                "Release controller",
                "COUNTERSIGNED",
                f"Qualification reservation | docket {number} | component {component} | contact {trace} | lead {t - lo} | release {hi - t}.",
            ),
        ]
        body.append(
            f"Time correlation. The signed receiver reduction fixes the instant used for {trace}. Forecast times circulated before acquisition can differ from the onboard clock. The lead and release margins reserve only the affected component. Dispatch may use every other available receiver and spacecraft, subject to its own signed handback."
        )
        body.append(
            f"Continuity entry. Track geometry used azimuth-axis and elevation-axis setpoints of {roll:+d} and {pitch:+d} millidegrees on the transmitter approach. The corresponding flight contact is identified in the receiving office ledger. A neighbouring vehicle can share the same reception site and still carry a distinct reservation."
        )
        for issuer, status, text in claims:
            body.append(f"[{issuer} / {status}] {text}")
        body += [
            TAIL[dom],
            f"Engineering exhibit {label('SIM', i + stage * 1000)}. This acceptance playback uses the public November qualification ephemeris. Its contact intervals are forecasts, measured in seconds from the common epoch.",
        ]
        # Real relevant samples, not repetitions of arbitrary narrative or random token fill.
        rows = (
            astro.ground[astro.ground[:, 0] == sat]
            if dom in (1, 3, 4)
            else astro.image[astro.image[:, 0] == sat]
        )
        if len(rows) == 0:
            rows = astro.cross[astro.cross[:, 0] == sat]
        size = int(16 + 100 * (rng.random() ** 1.6))
        start = rng.randrange(len(rows))
        for d in range(min(size, len(rows))):
            s, obj, t, roll, pitch, *_ = map(int, rows[(start + d) % len(rows)])
            body.append(
                f"Pass {t:05d}s | vehicle {asset['payload']} | contact {obj:03d} | roll {roll:+07d} | pitch {pitch:+07d} mdeg."
            )
        body.append(
            f"Custodian: {DOMAINS[dom]} / {number}. Retain the accession when reconciling the dated service journal."
        )
        (target / f"{number}.{FORMATS[dom]}").write_text(
            "\n\n".join(body[:5]) + "\n" + "\n".join(body[5:]) + "\n"
        )
