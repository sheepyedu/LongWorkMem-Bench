"""Counterparty schedules and physical service obligations in the fixed GridSpan edition."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Agreement:
    id: str
    party: str
    title: str
    mw: int
    damages: int
    annual_rebate: int
    relief: bool
    fm_threshold: int | None
    certificate: bool
    change_right: bool
    form: str

    def clause(self, kind):
        return self.id + "/" + {"curtail": "D4", "fm": "K7", "change": "T3",
                                "rebate": "S9", "damages": "P2"}[kind]


# The annual rebate is the accrued base subject to the single-interruption clawback.
AGREEMENTS = tuple(Agreement(f"PS-{n:03}", *row) for n, row in enumerate((
    ("Tern Wire", "Rolling copper campaign", 155, 2700, 56000000, False, -15, True, False, "letter"),
    ("Rook Furnace", "Float line continuity rider", 165, 2650, 64000000, False, -15, True, True, "restated"),
    ("Wren Paper", "Fibre dryer toll", 120, 400, 0, True, -15, True, False, "toll"),
    ("Bracken Ice", "Ice bank service", 115, 400, 0, True, -15, True, False, "schedule"),
    ("Alder Lime", "Two kiln service", 150, 1900, 0, False, -20, False, True, "restated"),
    ("Sedge Works", "Finishing bay block", 115, 2200, 0, False, None, False, False, "schedule"),
    ("Elk Milling", "Dual mill make-up", 105, 3250, 0, False, -20, False, False, "toll"),
    ("Finch Water", "Water recovery service", 95, 400, 0, False, None, False, False, "restated"),
    ("Ash Ceramics", "Glaze cycle strip", 120, 2400, 0, False, None, False, True, "letter"),
    ("Pike Coldstore", "Refrigeration strip", 90, 400, 0, False, None, False, False, "toll"),
    ("Heron Loom", "Continuous dye block", 100, 3300, 0, False, None, False, False, "schedule"),
    ("Ilex Transit", "Traction substation supply", 110, 3450, 0, False, None, False, False, "letter"),
    ("Larch Ammonia", "Synthesis loop supply", 125, 3300, 0, False, None, False, False, "restated"),
    ("Plover Depot", "Standby charging", 85, 2150, 0, False, None, False, False, "schedule"),
    ("Birch Packing", "Cartoning shift block", 105, 3100, 0, False, None, False, False, "toll"),
), 1))
BY_ID = {p.id:p for p in AGREEMENTS}
FM_REVIEW = tuple(p.id for p in AGREEMENTS[:7])
CHANGE_REVIEW = ("PS-002", "PS-005", "PS-009", "PS-006", "PS-008", "PS-010")
NO_CURTAIL = ("PS-001", "PS-002")

# Filed correspondence has neutral IDs, shared by the public catalog and receipt book.
SIGNS = {
    "G-North-2": (("MS-1044", 1, "The low-load transverse trace moved 0.3 mm/s above its February run."),
                  ("MS-1063", 1, "The trace-heater valve was refitted with the retained packing ring."),
                  ("MS-3061", 3, "Available header pressure margin on the north branch measured eight percent.")),
    "G-Metro-4": (("MS-2027", 2, "The retained transformer oil vial showed acetylene at 2.1 ppm on repeat draw."),
                  ("MS-2051", 2, "The cooling return left a thin film at the witness seam after the hot restart."),
                  ("MS-3038", 3, "The upper bushing temperature offset recurred at the same tap position.")),
}
NOISE = (("MS-1024", "G-North-1", 1, "The transverse pickup offset disappeared after the foot was reseated."),
         ("MS-2032", "G-Coastal-5", 2, "The repeat vial from the cleaned sampling port matched its retained blank."),
         ("MS-3013", "G-Coastal-6", 3, "The tap-temperature differential tracked the temporary sensor shade."),
         ("MS-4017", "G-West-8", 4, "The return line film was traced to dye applied during the previous wash."),
         ("MS-2041", "G-West-1", 2, "The worn cover was dated against the spare; loaded shaft and seal readings held."))
PLANS = {"PLAN-A": (), "PLAN-B": ("PS-005/K7","PS-006/K7","PS-007/K7"),
         "PLAN-C": ("PS-003/D4","ISO-881/NM")}


def eligible_fm(ppa, temperature, cold_hours, certified):
    return (ppa.fm_threshold is not None and temperature < ppa.fm_threshold
            and cold_hours >= 6 and (not ppa.certificate or certified))


def ration(mwh, order, hourly_demand, duration=18):
    """Allocate the physical shortfall using the desk's explicit service priority."""
    if len(order) != len(set(order)) or any(p not in BY_ID for p in order):
        raise ValueError("Unknown or repeated account on the interruption list")
    if not 0 <= mwh <= sum(hourly_demand.values()) * duration + 1e-6:
        raise ValueError("Unserved energy exceeds nominated demand")
    if not order:
        total = sum(hourly_demand.values())
        amounts = {p.id:mwh * hourly_demand[p.id] / total if total else 0 for p in AGREEMENTS}
    else:
        amounts = {}
        for key in [*order, *(p.id for p in AGREEMENTS if p.id not in order)]:
            amounts[key] = min(mwh, hourly_demand[key] * duration)
            mwh -= amounts[key]
    tariff = sum(BY_ID[k].damages * v for k,v in amounts.items())
    rebate = sum(.2 * BY_ID[k].annual_rebate for k,v in amounts.items() if v > 1e-6)
    return amounts, tariff, rebate

