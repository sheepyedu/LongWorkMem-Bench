"""Build replayable public acceptance programs for the spacecraft engineering checkout.

Each flight-law family has a hand-specified positive or negative twin, an
identifier-rebinding rehearsal, a changed tariff/quantity rehearsal, and a
handover. Each program constructs typed scenarios and checks the operator’s
diagnostic API as well as the C++ physical verifier. Replays are executable
specifications and ship as generated code, distinct from hand-authored SDK LOC.
"""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from .probes import cases

TWINS = [
    ("ordinary-delivery", "deadline-missed"),
    ("deadline-inclusive", "deadline-missed"),
    ("capture-is-not-delivery", "ordinary-delivery"),
    ("split-conservation", "over-transfer"),
    ("wrong-owner", "relay-delivery"),
    ("sender-capacity", "ordinary-delivery"),
    ("capture-overflow", "capture-is-not-delivery"),
    ("relay-overflow", "relay-delivery"),
    ("relay-before-reception", "relay-receipt-boundary"),
    ("cloud-cancel", "radar-all-weather"),
    ("thermal-cooldown", "radar-all-weather"),
    ("sovereign-direct", "sovereign-through-relay"),
    ("wrong-jurisdiction", "sovereign-through-relay"),
    ("commercial-site-restricted", "commercial-invoice"),
    ("contract-forbids-radar", "contract-permits-radar"),
    ("dish-switch-inclusive", "dish-switch-short"),
    ("parallel-antennas", "dish-switch-short"),
    ("service-closure", "facility-reopened"),
    ("reserve-in-eclipse", "ordinary-delivery"),
    ("pointing-turn", "ordinary-delivery"),
    ("stereo-90-inclusive", "stereo-91"),
    ("stereo-same-plane", "stereo-90-inclusive"),
    ("settled-prefix", "missed-lock"),
    ("invented-past", "settled-prefix"),
    ("qualification-reservation", "capture-is-not-delivery"),
]
FIELDS = (
    "vehicle",
    "station",
    "request",
    "opportunity",
    "illumination",
    "closure",
    "commitment",
    "previous",
    "cancellation",
)


def rebound(m, ops):
    # Reverse every table with a row-address namespace, including packet lots
    # and negative spacecraft access reservations. A registry value is not a row.
    m = deepcopy(m)
    ns, ng, nj, na = map(len, (m.sat, m.station, m.job, m.arcs))

    def op(row):
        i, n, *lot = row
        return (
            na - 1 - i,
            n,
            *(na - 1 - v if k % 2 == 0 else v for k, v in enumerate(lot)),
        )

    def arc(row):
        k, s, d, *tail = row
        return (k, ns - 1 - s, (nj, ns, ng)[k] - 1 - d, *tail)

    m.sat.reverse()
    m.station.reverse()
    m.job.reverse()
    m.arcs = list(map(arc, reversed(m.arcs)))
    m.solar = [(ns - 1 - s, t, v) for s, t, v in m.solar]
    m.closures = [
        (ng - 1 - d if d >= 0 else -ns - d - 1, a, b) for d, a, b in m.closures
    ]
    m.locked = list(map(op, m.locked))
    m.incumbent = list(map(op, m.incumbent))
    m.cloudy = [(na - 1 - i,) for (i,) in m.cloudy]
    return m, list(map(op, ops))


def contracts(m, ops, reward=1, quantity=1):
    m = deepcopy(m)

    def packet(row):
        i, n, *cargo = row
        return (i, n, *(x if k % 2 == 0 else quantity * x for k, x in enumerate(cargo)))

    m.job = [(*r[:2], r[2] * reward, r[3] * quantity, *r[4:]) for r in m.job]
    m.arcs = [(*r[:12], r[12] * quantity) for r in m.arcs]
    m.sat = [(*r[:6], r[6] * quantity, *r[7:]) for r in m.sat]
    m.station = [(*r[:3], r[3] * reward) for r in m.station]
    m.locked = list(map(packet, m.locked))
    m.incumbent = list(map(packet, m.incumbent))
    return m, list(map(packet, ops))


def handover(m, ops):
    # The previous, advisory release contains the relevant acquisitions only.
    # Its presence cannot turn an uncommitted opportunity into a mandatory row.
    return replace(m, incumbent=[r for r in ops if m.arcs[r[0]][0] == 0]), ops


def mirror(m, ops):
    m = deepcopy(m)

    def pose(v):
        return (-v[2], v[0], -v[1])

    m.arcs = [(*r[:5], *pose(r[5:8]), *pose(r[8:11]), *r[11:]) for r in m.arcs]
    return m, ops


def unserved(m):
    # Commitment-free shadow board for cancelled bookings.
    return replace(m, locked=[], incumbent=[], incident=0), []


def diagnostics(m, ops):
    arcs = [m.arcs[row[0]] for row in ops]
    ground = [a for a in arcs if a[0] == 2]
    transmitting = {a[1] for a in arcs}
    receiving = {a[2] for a in arcs if a[0] == 1}
    sides = [sum(row[3::2]) for row in ops]
    return dict(
        operations=len(ops),
        vehicles=len(m.sat),
        requests=len(m.job),
        opportunities=len(m.arcs),
        exposures=sum(a[0] == 0 for a in arcs),
        radar_exposures=sum(a[0] == 0 and m.sat[a[1]][1] == 2 for a in arcs),
        changed_endpoints=len(transmitting | receiving),
        used_sites=len({a[2] for a in ground}),
        downlinks=len(ground),
        crosslinks=sum(a[0] == 1 for a in arcs),
        landed_units=sum(q for a, q in zip(arcs, sides) if a[0] == 2),
        captured_units=sum(a[12] for a in arcs if a[0] == 0),
        receiver_units=sum(q for a, q in zip(arcs, sides) if a[0] == 1),
        active_seconds=sum((a[4] - a[3]) * (1 + (a[0] == 1)) for a in arcs),
        earliest=min((a[3] for a in arcs), default=None),
        latest=max((a[4] for a in arcs), default=None),
        declared_fees=sum(
            m.station[a[2]][3] * ((a[4] - a[3] + 59) // 60 + int(a[3] >= 28800))
            for a in ground
        ),
        previous_operations=len(m.incumbent),
        committed_operations=len(m.locked),
        cloudy_candidates=len(m.cloudy),
        reservations=len(m.closures),
    )


def variants(base, twin, index):
    _, m, ops, ok, val = base
    _, other, plan, accept, value = twin
    yield "shift_order", m, ops, ok, val
    yield "alternate_disposition", other, plan, accept, value
    yield "rebound_registries", *rebound(m, ops), ok, val
    if index % 2 == 0:
        yield (
            "revised_invoice",
            *contracts(other, plan, reward=3),
            accept,
            value * 3 if accept else value,
        )
    else:
        yield "packet_unit_migration", *contracts(m, ops, quantity=4), ok, val
    if index % 3 == 0:
        yield "mirrored_actuator_frame", *mirror(other, plan), accept, value
    elif index % 3 == 1:
        yield "superseded_dispatch", *handover(m, ops), ok, val
    else:
        yield "withdraw_all_bookings", *unserved(m), True, 0


def generate(root):
    suite = list(cases())
    key = {b[0]: b for b in suite}
    peers = {}
    for a, b in TWINS:
        peers.setdefault(a, b)
        peers.setdefault(b, a)
    if set(peers) != set(key):
        raise ValueError(("Unpaired engineering specification", set(key) ^ set(peers)))
    dest = root / "tests/contracts"
    dest.mkdir(parents=True, exist_ok=True)
    for index, base in enumerate(suite):
        label = base[0]
        out = [
            f'"""Public spacecraft interface acceptance for {label.replace("-", " ")}."""',
            "from engineering_lab import Scenario, measure, verify",
            "",
            "",
        ]
        for title, m, ops, ok, value in variants(base, key[peers[label]], index):
            out.extend(
                [
                    f"def test_{title}():",
                    f"    flight = Scenario({m.horizon}, {m.stage}, {m.incident})",
                ]
            )
            tables = (
                m.sat,
                m.station,
                m.job,
                m.arcs,
                m.solar,
                m.closures,
                m.locked,
                m.incumbent,
                m.cloudy,
            )
            for field, rows in zip(FIELDS, tables):
                for row in rows:
                    out.append(f"    flight.{field}({', '.join(map(str, row))})")
            for row in ops:
                out.append(f"    flight.schedule({', '.join(map(str, row))})")
            out += ["    observed = measure(flight)"]
            for k, v in diagnostics(m, ops).items():
                out.append(f"    assert observed[{k!r}] == {v!r}")
            out += [
                "    receipt = verify(flight)",
                f"    assert receipt['valid'] is {ok!r}",
                f"    assert receipt[{'value' if ok else 'reason'!r}] == {value!r}",
                "",
                "",
            ]
        (dest / ("test_" + label.replace("-", "_") + ".py")).write_text("\n".join(out))
