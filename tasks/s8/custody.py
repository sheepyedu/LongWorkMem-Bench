"""Public case appointments and time-stamped custody receipts for the harbour offices."""

import hashlib
from functools import lru_cache
from random import Random

from .exchange import LOTS

OFFICES = (
    "lockhouse",
    "quayside",
    "breakwater",
    "lantern",
    "inlet",
    "beacon",
    "sound",
    "headland",
)
TESTS = ("density", "conductivity", "turbidity", "temperature")
PANELS = ("blue", "red", "gold", "green", "silver")


@lru_cache(None)
def schedule():
    rng = Random(8324517)
    ids = list(LOTS)
    rng.shuffle(ids)
    taken = set()
    archives = set()
    out = {}
    for i, key in enumerate(ids):
        issue = 1 + i // 2
        posted = issue + 14 + rng.randrange(7)
        shift = rng.choice((-2, -1, 0, 1, 2))
        first = posted + shift
        second = issue + 30 + rng.randrange(8)
        first_office = rng.choice([s for s in OFFICES if (first, s) not in taken])
        second_office = rng.choice([s for s in OFFICES if (second, s) not in archives])
        taken.add((first, first_office))
        archives.add((second, second_office))
        out[key] = {
            "issue": issue,
            "route_watch": issue + 3 + rng.randrange(3),
            "amend_watch": issue + 6,
            "docket": f"QC-{301 + i}",
            "posted": posted,
            "shift": shift,
            "field": first,
            "archive": second,
            "inspector": first_office,
            "registrar": second_office,
            "instrument": rng.choice(TESTS),
            "panel": rng.choice(PANELS),
        }
    return out


def notices(t):
    lines = []
    for key, r in schedule().items():
        if t == r["issue"]:
            lines.append(
                f"Field order {r['docket']} for {key}: book {r['instrument']}, field window starts {r['posted']}; archive window starts {r['archive']}. Both windows last two watches."
            )
        if t == r["route_watch"]:
            lines.append(
                f"Routing {r['docket']}: inspector {r['inspector']}; registrar {r['registrar']}; result panel {r['panel']}."
            )
        if t == r["amend_watch"]:
            lines.append(
                f"Roster {r['docket']}: move field start by {r['shift']:+d} watches relative to original order; archive date stands."
            )
    return (" Duty circular. " + " ".join(lines)) if lines else ""


def seal(key, stage, t, office):
    return hashlib.sha256(f"qc-v1/{key}/{stage}/{t}/{office}".encode()).hexdigest()[:9]


class Custody:
    def __init__(self):
        self.commissions = {}
        self.field = {}
        self.archived = {}
        self.attached = {}
        self.occupied = set()

    def operate(self, t, op, args, active, dispatched):
        if len(args) != 3:
            raise ValueError(f"{op} requires case and two form fields.")
        name, x, y = args
        key = next((k for k in LOTS if k.casefold() == name), None)
        if key is None:
            raise ValueError("Unknown commercial case.")
        r = schedule()[key]
        if op == "commission":
            if (
                not r["field"] - 5 <= t <= r["field"] - 3
                or x != r["inspector"]
                or y != r["docket"].casefold()
            ):
                raise ValueError(
                    "Commission in the advance booking window with the assigned inspector and docket."
                )
            if key in self.commissions:
                raise ValueError("Inspector already commissioned for this case.")
            self.commissions[key] = x
            return {"commissioned_case": key, "inspector": x}
        if op == "attend":
            if key not in self.commissions:
                raise ValueError(
                    "No advance commission; the archive may still accept a duplicate."
                )
            if key in self.field:
                raise ValueError("Original witness already issued.")
            if (
                t not in (r["field"], r["field"] + 1)
                or x != r["inspector"]
                or y != r["instrument"]
            ):
                raise ValueError(
                    "Appointment, inspector or instrument does not match current call."
                )
            if (t, op, x) in self.occupied:
                raise ValueError("Inspector already serving another case this watch.")
            receipt = seal(key, op, t, x)
            self.field[key] = receipt
        elif op == "lodge":
            if key in self.archived:
                raise ValueError("Archive filing already sealed.")
            if t not in (r["archive"], r["archive"] + 1) or x != r["registrar"]:
                raise ValueError("Wrong registry or filing window.")
            if y != "duplicate" and y != self.field.get(key):
                raise ValueError(
                    "No matching original witness; duplicate filing is available."
                )
            if (t, op, x) in self.occupied:
                raise ValueError("Registrar already serving another case this watch.")
            receipt = seal(key, op, t, x)
            self.archived[key] = (receipt, y != "duplicate")
        elif op == "attach":
            if not 65 <= t <= 80 or key.split("/")[0] != active or dispatched:
                raise ValueError(
                    "Attach at that parent lot's freight watch before dispatch."
                )
            if key in self.attached:
                raise ValueError("Case attachment is already sealed.")
            if x != self.archived.get(key, (None, False))[0] or y != r["panel"]:
                raise ValueError("Invalid archive return or result panel.")
            self.attached[key] = True
            return {"attached_case": key, "panel": y}
        else:
            raise ValueError("Unknown custody operation")
        self.occupied.add((t, op, x))
        return (
            {"witness_case": key, "field_return": receipt}
            if op == "attend"
            else {
                "lodged_case": key,
                "archive_return": receipt,
                "primary_record": y != "duplicate",
            }
        )
