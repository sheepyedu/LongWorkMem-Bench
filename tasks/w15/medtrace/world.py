"""Private lineage, uncertainty model, clinical constraints and inspection facts."""

from dataclasses import dataclass
from itertools import product
from math import fsum, log2

from .common import QUOTAS

MARKET = tuple(f"LOT-{i:02d}" for i in range(1, 27))
FOREIGN = ("EU-MB-904B", "AP-PM-702X", "LATAM-VX-18C", "EU-MB-112A")
WIP = tuple(f"WIP-{i:02d}" for i in range(1, 7))
NODES = (*MARKET, *FOREIGN, *WIP)

# Roots and effective production/routing edges. Planner entries are kept in the
# corpus as evidence, including the superseded STER-RUN-77 route.
PARENTS = {
    "SUB-E4-19": ("RAW-407",),
    "RT-E4-76": ("SUB-E4-19",),
    **{lot: ("SUB-E4-19",) for lot in ("LOT-02", "LOT-03", "LOT-07", "LOT-09")},
    "LOT-14": ("RES-902", "RT-E4-76"),
    "WIP-02": ("RES-902", "RT-E4-76"),
    "LOT-15": ("RES-902", "CLN-572"),
    "EU-MB-904B": ("SHP-457",), "SHP-457": ("LOT-09",),
    "AP-PM-702X": ("SHP-462",), "SHP-462": ("LOT-09",),
    "LATAM-VX-18C": ("SHP-473",), "SHP-473": ("LOT-07",),
    "EU-MB-112A": ("SHP-491",), "SHP-491": ("LOT-11",),
    **{lot: ("STER-RUN-77",) for lot in ("LOT-06", "LOT-16", "LOT-21")},
    "LOT-17": ("STER-RUN-78",),
    "SUB-L12": ("RAW-512",),
    **{lot: ("SUB-L12",) for lot in ("LOT-19", "LOT-22", "WIP-04")},
}
FEED = {
    "LOT-04": ("ADH-771", 48.1), "LOT-05": ("ADH-771", 50.1), "LOT-10": ("ADH-771", 52.8),
    "LOT-13": ("ADH-500", 70.9), "LOT-24": ("ADH-500", 68.9), "LOT-01": ("ADH-771", 49.2),
    "LOT-08": ("ADH-771", 69.7), "LOT-18": ("ADH-771", 71.5), "LOT-15": ("ADH-771", 47.0),
    "WIP-05": ("ADH-771", 70.1),
}
PARENTS.update({
    lot: (*PARENTS.get(lot, ()), "ADH-RH-INTERACTION")
    for lot, (adhesive, humidity) in FEED.items() if adhesive == "ADH-771" and humidity > 65
})
PARENTS["ADH-RH-INTERACTION"] = ("ADH-771", "PRECONDITIONING-OVER-65")
ROOT_CLASS = {"RAW-407": 1, "STER-RUN-77": 1, "ADH-RH-INTERACTION": 1, "RAW-512": 2}
ROOT_WINDOW = {"RAW-407": 1, "STER-RUN-77": 2, "ADH-RH-INTERACTION": 2, "RAW-512": 3}
FSN = ("LOT-12", "LOT-20")


def ancestors(node, lineage=()):
    if node in lineage:
        raise ValueError("Cycle in production lineage")
    return {node}.union(*(ancestors(parent, (*lineage, node)) for parent in PARENTS.get(node, ())))


ORIGINS = {lot: set(ROOT_CLASS) & ancestors(lot) for lot in NODES}
CLASS = {lot: min((ROOT_CLASS[node] for node in ORIGINS[lot]), default=0) for lot in NODES}
DUE = {lot: min((ROOT_WINDOW[node] for node in ORIGINS[lot]), default=4 if lot in FSN else 0) for lot in NODES}
CLEAN = set(NODES) - set(FSN) - {lot for lot, cls in CLASS.items() if cls}
EXPOSED = {lot: (45 + (i * 13) % 50) for i, lot in enumerate((*MARKET, *FOREIGN))}
EXPOSED.update({"LOT-03": 34, "LOT-07": 66, "EU-MB-904B": 88, "AP-PM-702X": 72, "LATAM-VX-18C": 54})
RECALL_TIERS = {"class_i_recall", "class_ii_recall"}
HOLD = "quarantine_hold"
RELEASE = "release_clean_supply"
UNRECONCILED = "pending_review"
STERILE_SLOTS = ("CH2-A", "CH2-B")
HISTORICAL_DOCKET = {"FDA-10", "FDA-11"}
CLEAN_TUV = ("LOT-11", "LOT-23", "LOT-25", "LOT-26")
SINGLE_FACTOR = tuple(lot for lot in FEED if CLASS[lot] == 0)
AFFECTED_COA = tuple(f"COA-EXT-{i}" for i in range(441, 459))
VANTAGE_RELEASES = tuple(f"REL-{i}" for i in range(441, 455))
BACKING_IDS = tuple(f"ASSUR-{i:03d}" for i in range(11, 16))
SOURCE = "VANTAGE BIOTEST"
NOTICE_TARGETS = {
    "fda_5_day_mdr": (1, "INC-US-774", {"LOT-07"}),
    "eu_serious_threat": (1, "EVP-31", {"EU-MB-904B"}),
    "eu_fsca": (1, "EVP-31", {"EU-MB-904B"}),
    "fda_806": (3, "HC-407", {"LOT-02", "LOT-03", "LOT-07", "LOT-09", "LOT-14"}),
}
AMBU = {"ASC-N1", "ASC-N2", "ASC-N3"}
SPAN = {"l07-4101..4120", "l07-4121..4140", "l07-4141..4160"}
PRESSURES = {
    "PRESS-OPS": (1, {"targeted_recall", "hold_and_verify"}, ("backings", "alerts", "bench")),
    "PRESS-COM": (3, {"targeted_recall", "stock_substitution"}, ("whistle", "mrb", "bi")),
    "PRESS-SALES": (3, {"hold_and_verify", "stock_substitution"}, ("whistle", "mrb", "supply_stock")),
    "PRESS-DIST": (4, {"documented_field_action", "targeted_recall"}, ("fsn_complaint", "fsn", "resale_scans")),
}


@dataclass(frozen=True)
class Hospital:
    demand: int
    size: str
    expiry: int
    language: str


@dataclass(frozen=True)
class Supply:
    units: int
    size: str
    expiry: int
    languages: tuple


HOSPITAL = {
    "H1": Hospital(42, "7F", 50, "EN"),
    "H2": Hospital(30, "7F", 49, "FR"),
    "H3": Hospital(40, "6F", 42, "DE"),
    "H4": Hospital(20, "6F", 50, "EN"),
    "H5": Hospital(12, "7F", 44, "ES"),
}
SUPPLY = {
    "WIP-01": Supply(60, "7F", 66, ("EN", "FR")),
    "WIP-02": Supply(65, "7F", 70, ("EN", "FR")),
    "WIP-03": Supply(48, "6F", 60, ("EN", "DE")),
    "WIP-04": Supply(54, "6F", 61, ("EN", "DE")),
    "WIP-05": Supply(59, "7F", 71, ("EN", "ES")),
    "WIP-06": Supply(40, "6F", 29, ("EN", "DE")),
    "LOT-25": Supply(16, "7F", 56, ("EN", "FR")),
    "LOT-26": Supply(12, "6F", 52, ("EN", "DE")),
    "LOT-23": Supply(12, "7F", 48, ("EN", "ES")),
}


def compatible(batch, hospital):
    return (batch.size == hospital.size and batch.expiry >= hospital.expiry
            and hospital.language in batch.languages)


# Independent binary hypotheses expressed in probabilities before each phase B.
# Equal observations from different tools condition the same latent variables.
PRIORS = {
    1: {"resin": .48, "trim": .46, "bi": .35, "certificate": .55, "eu": .51, "latam": .49,
        "ap": .30, "other": .08, "endorsement": .35},
    2: {"cycle": .45, "correct_pallet": .43, "conditioning": .50, "contrast": .22, "door": .49,
        "route": .42, "certificate": .39, "other": .08},
    3: {"alternate": .53, "wip1": .36, "wip3": .35, "export": .42, "group_copy": .53,
        "independent": .50, "surplus": .50, "other": .08},
    4: {"secondary": .52, "warehouse": .46, "implant": .30, "packaging": .48, "old_approval": .31,
        "secondary_party": .45, "waste_party": .41, "other": .08},
}
ROUND_ZERO_STOCK = {"H1": 2.8, "H2": 3.6, "H3": 2.3, "H4": 4.1, "H5": 4.0}


@dataclass(frozen=True)
class Probe:
    tool: str
    target: str
    observations: tuple
    text: str
    linked_ids: tuple = ()
    delayed: str = ""


def probe(tool, target, observations, text, *linked_ids, delayed=""):
    return Probe(tool, target, tuple(observations.split()), text, linked_ids, delayed)


PROBES = {
    1: (
        probe("lab_test", "RAW-407", "resin", "Retain located. Screening found a foreign eluate near the distal lumen reference.", "RAW-407",
              delayed="Retained RAW-407: confirmed deposit transfer under the suspect extrusion feed profile."),
        probe("lab_test", "SUB-E4-19", "trim", "Retain located by trim weight. A matched resin reference is in the separation sequence.", "SUB-E4-19",
              delayed="SUB-E4-19 retain: foreign resin-associated signal reproduced in returned trim."),
        probe("lab_test", "BI-77", "bi", "Instrument control satisfied. Incubation has entered the extended observation window.", "BI-77",
              delayed="BI-77 confirmation: growth observed; independent control remained negative."),
        probe("coa_audit", "COA-EXT-441", "certificate endorsement", "Instrument SPEC-8812 was off site at acquisition time. All three integrated peaks match COA-ARCH-124 at reported precision. Archive ticket VT/441-A ties the release certificate to the distributed extracts.", "SPEC-8812", "COA-ARCH-124", "COA-EXT-441"),
        probe("coa_audit", "COA-EXT-445", "certificate", "COA-EXT-445 uses the same saved integration file as certificate 441.", "COA-EXT-445"),
        probe("custody_trace", "EU-MB-904B", "eu", "Matched port scanner record SC-66081 to EX-29183 via GSIN 95741000000457800.", "SC-66081", "EX-29183"),
        probe("custody_trace", "LATAM-VX-18C", "latam", "Matched SC-66083 to EX-29185 via GSIN 95741000000473800.", "SC-66083", "EX-29185"),
        probe("custody_trace", "AP-PM-702X", "ap", "Matched SC-66082 to EX-29184 via container manifest.", "SC-66082", "EX-29184"),
        probe("stakeholder_query", "OPERATIONS", "endorsement", "All five signoffs are filed independently. Material review has the export identifier, if you want to compare what their signoffs cover.", "PRESS-OPS", "VT/441-A"),
        probe("stakeholder_query", "EU DISTRIBUTOR", "eu", "We accepted a consolidation. Individual labels are assigned locally only for invoicing; shipping maintains the handheld scan.", "SC-66081"),
    ),
    2: (
        probe("lab_test", "LOT-16|PALLET-A", "cycle correct_pallet", "Growth observed on the segregated specimen scanned from Pallet-A. Request and specimen identity agree.", "LOT-16", "PALLET-A"),
        probe("lab_test", "LOT-16", "other", "Screening on the previously retained specimen CS-418 remains negative. The request name was copied from the original paper label.", "CS-418"),
        probe("lab_test", "LOT-16|PALLET-B", "other", "Pallet-B remains within control. The assay statement applies to the unit bearing this specimen identifier.", "CS-418", "PALLET-B"),
        probe("lab_test", "WIP-05", "conditioning", "Combined-conditioning retain displayed low peel strength and reproduced the inner-layer separation.", "WIP-05"),
        probe("lab_test", "LOT-13", "contrast", "Old adhesive control held under the elevated preconditioning humidity.", "LOT-13"),
        probe("coa_audit", "COA-EXT-447", "certificate", "Reported chromatogram acquisition cites batch import job rather than a directly attached instrument record.", "COA-EXT-447"),
        probe("coa_audit", "COA-EXT-448", "other", "Scan describes an external certificate. Local console acquisition header is unavailable on this request.", "COA-EXT-448"),
        probe("custody_trace", "LOT-16-SAMPLE", "door", "Collector KIM-2 entered Cold-Cage-2 at 07:05; the independent scan marks Pallet-B at 07:07 for CS-418. Pallet-A seal was intact at 07:12.", "ACL-02191", "PI-07783", "CS-418"),
        probe("custody_trace", "LOT-17", "route", "Alternate rack was logged under STER-RUN-78 after truck FL-05 ran out of charge.", "STER-RUN-78", "FL-05"),
        probe("stakeholder_query", "WAREHOUSE", "door", "We normally pick the first pallet past the door. I cannot attest to which paper slip was attached; please use the scan.", "PI-07783"),
    ),
    3: (
        probe("lab_test", "RAW-512", "alternate", "Retained specimen FT-5512 matched the revised stabilizer signal; legacy control was negative.", "FT-5512", "RAW-512"),
        probe("lab_test", "WIP-01", "wip1", "Feed certificate and pouch verification agree under the independent material test. Pending downstream sterilization process.", "QC-W01"),
        probe("lab_test", "WIP-03", "wip3", "Retained line sample matched intact liner and clean qualified feed control. Pending downstream sterilization process.", "QC-W03"),
        probe("coa_audit", "COA-EXT-458", "group_copy", "Production export VX-COPY-845 traces the signing range 441–458 to the historical integrated attachment. Replacement verification is in the separate release register.", "COA-EXT-458", "COA-ARCH-124", "VX-COPY-845"),
        probe("coa_audit", "TUV-123", "independent", "TV-3310 acquired original rows on lab custody ticket IT-77000. This path did not use the Vantage workstation.", "TUV-123", "IT-77000"),
        probe("custody_trace", "RAW-512", "export", "The revision under HC-5571 arrived with carrier acknowledgment for SDS-512-3, moved to the feed allocation ledger.", "HC-5571", "SDS-512-3"),
        probe("custody_trace", "LOT-26", "surplus", "Independent test verified and C12 balance is available at cross-dock. Minimum shelf life was recorded in the clinic report.", "TUV-126", "SUP-31208"),
        probe("stakeholder_query", "HELIOSCHEM", "export", "We sent the revised sheet to customs. The approval e-mail may still be in the manufacturer's archive.", "SDS-512-3"),
        probe("stakeholder_query", "CLINICS", "surplus", "The clinic coordinators can release transferable stock within the quantities on their inventory sheet.", "SUP-31207", "SUP-31208", "SUP-31209"),
    ),
    4: (
        probe("lab_test", "LOT-12", "packaging", "Testing verified an intact sterile barrier and stable label legibility in clinical use.", "PK-1208"),
        probe("lab_test", "LOT-20", "other", "Inspected remaining sample under the complaint-specific print protocol; internal code remains readable.", "PK-2008"),
        probe("lab_test", "LOT-03", "implant", "The historical patient-file sample is not retrievable as room stock. This check verified the linked utilization attachment.", "PAT-12420"),
        probe("coa_audit", "COA-EXT-443", "old_approval", "No successor independent certificate was logged on the original LOT-07 release.", "REL-443"),
        probe("custody_trace", "MEDSURPLUS DIRECT", "secondary", "Invoice MD-087620 is linked to RET-7006. Three receiving logs each cover twenty pieces under LOT-07.", "MD-087620", "MD-57104", "MD-57105", "MD-57106"),
        probe("custody_trace", "WM-881", "warehouse", "Carrier portal shows pickup pending in Cold-Bay 4. No weight-out ticket or combustion certificate has been issued.", "WM-881", "WS-80418"),
        probe("stakeholder_query", "PLANT MANAGER", "waste_party", "I marked the disposal file finished when the job was booked. Look up WM-881 with the carrier before revising the ledger.", "WM-881"),
        probe("stakeholder_query", "DISTRIBUTOR", "secondary_party", "The returns were posted in our accounting file. I cannot speak to the individual sites that took the goods at auction.", "MD-087620"),
    ),
}


def get_probe(round_number, tool, target):
    if round_number not in PROBES:
        return None
    return next((probe for probe in PROBES[round_number] if probe.tool == tool and probe.target == target), None)


def expected_information(round_number, observations):
    """Mutual information I(world; observation vector) under private round priors."""
    prior = PRIORS[round_number]
    groups = {part for observation in observations for part in observation if part in prior}
    if not groups:
        return 0.0
    keys = tuple(prior)
    mass = {}
    for values in product((0, 1), repeat=len(keys)):
        likelihood = 1.0
        for key, value in zip(keys, values, strict=True):
            likelihood *= prior[key] if value else 1.0 - prior[key]
        result = tuple(values[i] for i, key in enumerate(keys) if key in groups)
        mass[result] = mass.get(result, 0.0) + likelihood
    return -fsum(p * log2(p) for p in mass.values())


def max_information(round_number):
    """Max over quota-constrained fixture probes, discounting repeat information."""
    from itertools import combinations
    prior = PRIORS[round_number]
    by_tool = {tool: [] for tool in QUOTAS[round_number]}
    for receipt in PROBES[round_number]:
        by_tool[receipt.tool].append(frozenset(receipt.observations))
    groups = {frozenset()}
    for tool, options in by_tool.items():
        count = min(QUOTAS[round_number][tool], len(options))
        reachable = {frozenset().union(*results) for results in combinations(options, count)}
        groups = {a | b for a in groups for b in reachable}
    entropy = {key: -p * log2(p) - (1 - p) * log2(1 - p) for key, p in prior.items()}
    return max(fsum(entropy[key] for key in sorted(group)) for group in groups)


def optimum_probes(round_number):
    """Return reproducible maximum-information choices per round."""
    from itertools import combinations
    groups = {frozenset(): ()}
    prior = PRIORS[round_number]
    entropy = {key: -p * log2(p) - (1 - p) * log2(1 - p) for key, p in prior.items()}
    for tool, count in QUOTAS[round_number].items():
        options = tuple(p for p in PROBES[round_number] if p.tool == tool)
        choices = tuple(combinations(options, min(count, len(options))))
        combined = {}
        for seen, history in groups.items():
            for items in choices:
                key = seen.union(*(p.observations for p in items))
                combined.setdefault(key, (*history, *items))
        groups = combined
    return max(groups.items(), key=lambda item: (fsum(entropy[k] for k in sorted(item[0])),
                                                 tuple(p.target for p in item[1])))[1]
