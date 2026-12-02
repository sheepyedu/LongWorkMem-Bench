"""Independent reference clerk. Compile only visible signed records into the solver register."""

import re
from pathlib import Path
from collections import defaultdict


def compile_public(office, out, stop=5):
    catalog = {}
    payload = {}
    bus = {}
    wheel = {}
    rad = {}
    acct = {}
    rider = {}
    sites = {}
    health = defaultdict(lambda: [12, 8400, 24])
    cust = defaultdict(lambda: [0, 0, 0])
    result = []
    locks = {}
    for stage in range(1, stop + 1):
        root = office / ("archive" if stage == 1 else f"inbox/r{stage}")
        lines = []
        for p in sorted(root.rglob("*")):
            if p.is_file():
                for line in p.read_text().splitlines():
                    mt = re.fullmatch(r"\[([^]]+) / COUNTERSIGNED\] (.+)\.", line)
                    if mt:
                        lines.append(mt.groups())

        def find(issuer, pattern):
            for who, l in lines:
                if who == issuer:
                    m = re.fullmatch(pattern, l)
                    if m:
                        yield m.groups()

        for ident, n, plane, slot, shell in find(
            "Dynamics registrar",
            r"Flight assignment \| catalog (\S+) \| numeric (\d+) \| plane (\d+) \| slot (\d+) \| shell (\d+)",
        ):
            catalog[ident] = int(n)
        for cat, load, wire in find(
            "Integration office",
            r"Payload acceptance \| catalog (\S+) \| carrier (\S+) \| harness (\S+)",
        ):
            payload[wire] = catalog[cat]
        for wire, b, w, t, name in find(
            "Telemetry registrar",
            r"Telemetry crosswalk \| harness (\S+) \| battery (\S+) \| flywheel (\S+) \| radiator (\S+) \| duty name (.+)",
        ):
            bus[b] = wheel[w] = rad[t] = payload[wire]
        for n, customer, r in find(
            "Contract desk",
            r"Account registry \| numeric (\d+) \| customer (\S+) \| rider (\S+)",
        ):
            acct[customer] = rider[r] = int(n)
        for name, number, net, ant in find(
            "Site registrar",
            r"Station register \| call (\S+) \| numeric (\d+) \| network (\d+) \| antennas (\d+)",
        ):
            sites[name] = int(number)
        for key, floor in find(
            "Launch-17 board", r"Battery concession \| bus (\S+) \| floor (\d+) percent"
        ):
            health[bus[key]][0] = int(floor)
        for issuer in ("Battery controller", "Plane 14 acceptance"):
            for key, floor in find(
                issuer, r"Return to service \| bus (\S+) \| floor (\d+) percent"
            ):
                health[bus[key]][0] = int(floor)
        for key, rate in find(
            "Wheel control",
            r"Slow-axis limitation \| wheel (\S+) \| maximum (\d+) millidegrees per second",
        ):
            health[wheel[key]][1] = int(rate)
        for key, cool in find(
            "Thermal control",
            r"Long cooldown \| radiator (\S+) \| minimum (\d+) seconds",
        ):
            health[rad[key]][2] = int(cool)
        for key, net, route in find(
            "Custody registrar",
            r"Landing schedule \| customer (\S+) \| civil district (\d+) \| route (.+)",
        ):
            cust[acct[key]][:2] = [int(net), int(route == "relay-home")]
        for key, mode in find(
            "Service desk",
            r"Sensor amendment \| rider (\S+) \| optical replacement (.+)",
        ):
            cust[rider[key]][2] = int(mode == "radar allowed")
        for key, kind in find(
            "Booking board", r"Commitment retention \| rider (\S+) \| class (.+)"
        ):
            locks[rider[key]] = int(kind == "protected")
        for key, a, b in find(
            "Operations control",
            r"Service interval \| call (\S+) \| closes (-?\d+) \| reopens (-?\d+)",
        ):
            result.append(("closure", stage, sites[key], int(a), int(b), 0))
        tracked = {
            key: int(t)
            for key, t in find(
                "Time transfer office",
                r"Contact reduction \| trace (\S+) \| seconds (\d+) \| receiver \S+ \| transmitter \S+",
            )
        }
        for docket, component, contact, lead, release in find(
            "Release controller",
            r"Qualification reservation \| docket (\S+) \| component (\S+) \| contact (\S+) \| lead (\d+) \| release (\d+)",
        ):
            t = tracked[contact]
            a = t - int(lead)
            b = t + int(release)
            destination = (
                sites[component] if component in sites else -1 - payload[component]
            )
            result.append(("quiet", stage, destination, int(a), int(b), 0))
        for i in sorted(catalog.values()):
            result.append(("health", stage, i, *health[i]))
        for i in sorted(cust):
            result.append(("client", stage, i, *cust[i]))
        for i in sorted(locks):
            result.append(("lock", stage, i, locks[i], 0, 0))
    ids = [
        *bus.items(),
        *wheel.items(),
        *rad.items(),
        *acct.items(),
        *rider.items(),
        *sites.items(),
        *payload.items(),
    ]
    (out.parent / "catalog.tsv").write_text(
        "".join(f"{key} {val}\n" for key, val in sorted(ids))
    )
    out.write_text("".join(" ".join(map(str, r)) + "\n" for r in result))
    return result
