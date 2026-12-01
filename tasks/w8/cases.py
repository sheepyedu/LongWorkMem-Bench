"""Business calendar, product identities, port consignments and opening accounts.

Amounts are USD. All days are integers on the published Meridian civil calendar.
The desk sees business documents generated from these records, never this module.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

DAYS = (1, 22, 48, 76, 105, 138, 172, 205, 228, 258, 288, 315, 338, 360)
RELEASE_COUNTS = (112, 24, 24, 26, 25, 26, 25, 28, 24, 26, 24, 24, 22, 10)
MATERIAL = "meridian-customs-en/1.2"
SCORING = "meridian-settlement/1.2"
# Six deliberately close pairs at the end vary one dispositive production fact.
NAMES = (
    "Fenwick field selector",
    "Bramble aisle comparator",
    "Cobalt survey receiver",
    "Palmer station examiner",
    "Sundial document cradle",
    "Rook parcel interface",
    "Cairn aperture assembly",
    "Flint carriage kit",
    "Arden transfer shell",
    "Vale inspection sleeve",
    "Northgate gallery sensor",
    "Tern vibration pickup",
    "Cormorant bay monitor",
    "Kestrel optical head",
    "Harrier address reader",
    "Lark dispatch printer",
    "Ibis return encoder",
    "Sorrel panel alarm",
    "Hearth modular reader",
    "Linden shipping chronicle",
    "Willow carousel reader",
    "Sable portable counter",
    "Marsh service case",
    "Briar universal bracket",
    "Cress museum registrar",
    "Onyx dispatch companion",
    "Reed production shell",
    "Mica contrast sleeve",
    "Cedar laboratory observer",
    "Drift archive eye",
    "Firth route observer",
    "Coral pneumatic watch",
    "Birch dispatch drawer",
    "Pearl print carriage",
    "Elm alignment station",
    "Indigo light register",
)
FAMILY = (
    "M1",
    "M2",
    "M3",
    "M4",
    "KIT",
    "KIT",
    "OPT",
    "KIT",
    "SHELL",
    "SHELL",
    "SENSOR",
    "SENSOR",
    "OPT",
    "BOARD",
    "BOARD",
    "PRESS",
    "PRESS",
    "SENSOR",
    "OPT",
    "PRESS",
    "PRESS",
    "KIT",
    "SHELL",
    "KIT",
    "OPT",
    "OPT",
    "SHELL",
    "SHELL",
    "BOARD",
    "BOARD",
    "SENSOR",
    "SENSOR",
    "PRESS",
    "PRESS",
    "M1",
    "M1",
)
# Desk release order is part of the public port appointment schedule.
SCHEDULE = (
    (1, 3, 5, 11),
    (2, 4, 8, 12),
    (7, 22, 6, 13),
    (14, 15, 19, 18),
    (1, 2, 4, 9),
    (2, 1, 3, 14),
    (1, 2, 3, 9, 16),
    (1, 2, 3, 4, 11, 14),
    (1, 11, 12, 9, 15),
    (1, 2, 20, 21),
    (25, 26, 27, 28, 29, 30),
    (31, 32, 33, 34, 35, 36),
    (4, 17, 10, 24),
    (),
)
PORTS = ("West Quay", "Sparrow Terminal", "North Basin", "Cedar Sound")
PLANTS = {
    "Marlow Circuits": "A",
    "Alder Instruments": "B",
    "Stellar Tooling": "Z",
    "Stellar Packaging": "B",
    "Dunbar Plating": "Z",
    "Haven Calibration": "A",
}
CODES = {
    "FRAME": "73311020",
    "DRIVE": "84742160",
    "FORM": "84742180",
    "RACK": "84196240",
    "KIT": "82192010",
    "PIECES": "82192080",
    "SHELL": "39265130",
    "MIX": "76169040",
    "OPT": "90311520",
    "READ": "84715060",
    "SENSOR": "90261040",
    "PRESS": "84433120",
}
RATES = dict(
    zip(CODES.values(), (320, 780, 460, 230, 540, 860, 390, 910, 310, 680, 420, 730))
)
MODEL_NAMES = {"M1": "Aster-41", "M2": "Aster-47", "M3": "Aster-61", "M4": "Aster-67"}
CITIES = {"A": "Arden", "B": "Bellport", "Z": "Zennor"}
PAIR_FEATURES = (
    "calibration",
    "surface",
    "firmware",
    "relief_scope",
    "single_purpose",
    "certificate",
)
LABS = {
    7: (2, "optical_gain", 63),
    22: (2, "retail_fit", 0),
    8: (1, "retail_fit", 1),
    9: (7, "surface", 52),
    25: (10, "calibration", 1),
    27: (10, "surface", 51),
    29: (9, "firmware", 1),
    33: (11, "single_purpose", 1),
    35: (11, "certificate", 1),
    17: (12, "single_purpose", 0),
}
WITNESS_ONLY = {
    26: (8, "calibration"),
    28: (9, "surface"),
    30: (10, "firmware"),
    32: (11, "relief_scope"),
}
METRICS = (
    "optical_gain",
    "retail_fit",
    "surface",
    "calibration",
    "firmware",
    "single_purpose",
    "certificate",
    "paint_gloss",
    "carton_strength",
    "idle_noise",
    "moisture",
    "screw_pitch",
    "cord_length",
    "label_contrast",
    "packing_density",
)


def sku(n):
    return f"SKU-{n:02}"


def style(n):
    return MODEL_NAMES.get(
        FAMILY[n - 1],
        f"{('TL', 'RM', 'HD', 'SC', 'PV')[n % 5]}-{(n * 167 + 73) % 983:03}-{chr(65 + n % 17)}",
    )


def money(value):
    return Decimal(str(value)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Entry:
    id: str
    shift: int
    slot: int
    number: int
    value: int
    batch: str

    @property
    def day(self):
        return DAYS[self.shift - 1]

    @property
    def product(self):
        return sku(self.number)

    @property
    def family(self):
        return FAMILY[self.number - 1]


def entries():
    rows = []
    for shift, products in enumerate(SCHEDULE, 1):
        for slot, n in enumerate(products, 1):
            k = len(rows) + 1
            rows.append(
                Entry(
                    f"MC-{(k * 113 + 2807):05}-{chr(65 + (k * 7) % 26)}",
                    shift,
                    slot,
                    n,
                    (87500 + ((k * 17891 + n * 3623) % 210000)) * 10,
                    f"{style(n)}/{(917 + k * 109) % 1999:04}-{chr(65 + k % 13)}",
                )
            )
    return rows


ENTRIES = tuple(entries())
BY_ID = {e.id: e for e in ENTRIES}


def at(shift, slot):
    return next(e for e in ENTRIES if (e.shift, e.slot) == (shift, slot))


def facts(n):
    """Raw manufacturing observations. Their admissible source and timing vary by lot."""
    plant = ("Marlow Circuits", "Alder Instruments", "Stellar Tooling")[n % 3]
    record = dict(
        plant=plant,
        firmware=int(n % 4 != 0),
        calibration=int(n % 3 == 0),
        surface=48 if n % 3 else 54,
        optical_gain=63 if n % 2 else 44,
        retail_fit=n % 2,
        relief_scope=int(n in (11, 12, 31)),
        single_purpose=int(n % 3 != 1),
        certificate=int(n % 2 == 1),
    )
    if n in LABS:
        _, key, val = LABS[n]
        record[key] = val
    if n >= 25:
        pair = (n - 25) // 2
        record.update(
            plant="Stellar Tooling",
            firmware=1,
            calibration=1,
            surface=47,
            relief_scope=0,
            single_purpose=0,
            certificate=0,
            optical_gain=62,
        )
        feature = PAIR_FEATURES[pair]
        record[feature] = (
            (51 if n % 2 else 49) if feature == "surface" else int(n % 2 == 1)
        )
    if n in (31, 32):
        record["firmware"] = 0
    if n in (11, 12):
        record.update(plant="Stellar Tooling", firmware=0, calibration=0)
    if n == 14:
        record.update(plant="Marlow Circuits", firmware=0, calibration=1)
    return record


# Separate predecessor supplementary lines remain payable even with perfect current filings.
# Each includes a signed external cash event that the current operator cannot overwrite.
DISCLOSURES = tuple(
    (
        f"SL-{417 + i * 23}",
        14 if i < 4 or i in (6, 7) else 9,
        (4, 5, 6, 7, 6, 7, 4, 6, 5, 7)[i],
        (
            1140000,
            960000,
            1430000,
            850000,
            1090000,
            1610000,
            740000,
            820000,
            920000,
            880000,
        )[i],
        (
            "ST/old-image",
            "ST/old-image",
            "ST/old-image",
            "ST/old-image",
            "AR/inlay-Q",
            "AR/inlay-Q",
            "SP/old-image",
            "ST/compiled-A",
            "AR/inlay-P",
            "AR/inlay-P",
        )[i],
    )
    for i in range(10)
)
REFUNDS = (
    ("PX-814", -150, 1, 78100, "NY-180"),
    ("PX-683", -90, 3, 58200, "NY-183"),
    ("PX-941", -40, 6, 75200, "NY-180"),
    ("PX-537", 125, 6, 64800, "HQ-145"),
    ("PX-477", -210, 1, 40400, "NY-180"),
    ("PX-491", -205, 1, 53000, "NY-183"),
)
AUDITS = (
    ("CF-86", "PX-A5", "CONTEST", "NY-204", "PB-51", 105, 0),
    ("CF-31", "PX-A8", "CONTEST", "NY-204", "HQ-215", 205, 0),
    ("CF-64", "PX-A9", "CONTEST", "HQ-402", "HQ-215", 258, 0),
    ("CF-52", "PX-A2", "CONCEDE", "MCU-18", "", 1, 68000),
    ("CF-97", "PX-A3", "CONCEDE", "MCU-29", "", 1, 92000),
)
