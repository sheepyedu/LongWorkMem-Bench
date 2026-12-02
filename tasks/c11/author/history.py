"""Dated legal state used by the independent referee. The compiled participant never imports this."""

from hashlib import sha256
import json
from dataclasses import dataclass
from pathlib import Path


def label(prefix, value):
    h = sha256(f"ORBITCRAFT/ops-v2/{prefix}/{value}".encode()).hexdigest().upper()
    return f"{prefix}-{h[:5]}-{h[7:13]}"


def identifiers(s):
    n = s["id"]
    return dict(
        catalog=label("OC", n),
        payload=label(("CM", "XR", "ST", "LX")[s["shell"] - 1], n),
        serial=label("JTA", n),
        bus=label("BAT", n),
        wheel=label("WHL", n),
        thermal=label("TXH", n),
        nickname=f"{('North', 'Estuary', 'Copper', 'Amber', 'Silver', 'Tidal')[n % 6]} {('Willow', 'Sparrow', 'Heron', 'Ridge', 'Wren')[n // 6 % 5]} {n // 30 + 1}",
    )


@dataclass(frozen=True)
class Register:
    batch: tuple
    repaired: tuple
    rolled_back: tuple
    last: tuple
    wheels: tuple
    thermal: tuple
    adjacent: tuple

    @classmethod
    def from_fleet(cls, fleet):
        # Two certified even-slot instruments of plane 14 joined the last packet.
        final = [
            s["id"] for s in fleet[:180] if s["plane"] == 14 and s["slot"] % 2 == 0
        ][:2]
        if len(final) != 2:
            raise ValueError("third packet not represented at opening")
        candidates = sorted(
            (s["id"] for s in fleet[:160] if s["id"] not in final and s["plane"] != 14),
            key=lambda i: label("launch17", i),
        )
        batch = tuple(candidates[:16] + final)
        wheels = tuple(i for i in candidates[18:40] if i not in batch)[:6]
        radar = [
            s["id"] for s in fleet[:180] if s["shell"] == 2 and s["id"] not in wheels
        ]
        return cls(
            batch,
            batch[:6],
            batch[6:10],
            tuple(final),
            wheels,
            tuple(radar[3:7]),
            tuple(radar[7:11]),
        )

    def health(self, s, stage):
        limit = (
            28
            if s in self.batch
            and s not in self.repaired
            and not (stage >= 2 and s in self.last)
            else 12
        )
        return (
            limit,
            (4200 if s in self.wheels else 8400),
            (105 if stage >= 3 and s in self.thermal else 24),
        )


def client_rules(client, stage):
    """The policy tuple contains landing network, restricted custody, substitute sensor, release lock."""
    return (
        client % 5,
        stage >= 2 and client % 7 in (0, 2),
        stage >= 4 and client % 4 in (0, 1),
        client % 11 in (0, 1),
    )


def closure(station, stage):
    if stage < 2:
        return []
    start = 9_000 + 689 * (station % 17)
    # Emergency closures supersede a commercially purchased slot; some are removed by an operations clearance.
    return (
        [(start, start + 540 + (station % 4) * 95)]
        if station % 4 in (0, 1) and not (stage >= 4 and station % 8 == 1)
        else []
    )


def policy_packet(reg, stage, fleet):
    return dict(
        edition=stage,
        health={s["id"]: reg.health(s["id"], stage) for s in fleet},
        clients={i: client_rules(i, stage) for i in range(35)},
        closures={i: closure(i, stage) for i in range(42)},
    )
