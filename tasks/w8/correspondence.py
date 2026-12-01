"""Separate internal accounts with stable lots, successive revisions and preserved neighbours."""

from .cases import FAMILY, NAMES, PORTS, style

ACCOUNTS = (
    (
        "Lakewind Archive",
        "mounting order",
        "relocated fixture station",
        "prototype racks",
        "acceptance stamp",
    ),
    (
        "Beacon Returns",
        "cooling retrofit",
        "added a composite face",
        "dispatch shells",
        "repair lot",
    ),
    (
        "Old Mill Dispatch",
        "service pouch",
        "combined two shop jobs",
        "trade kits",
        "retail operation",
    ),
    (
        "Alder Transit",
        "release master",
        "copied an existing signed image",
        "register heads",
        "image build",
    ),
    (
        "Vale Touring",
        "vision station",
        "moved the calibration desk",
        "portable readers",
        "acceptance ticket",
    ),
    (
        "Sundown Facilities",
        "closed loop",
        "removed the permanent harness",
        "sensor pods",
        "installation sheet",
    ),
    (
        "Willow Services",
        "routing collar",
        "enabled detachable operation",
        "press carriages",
        "fixture serial",
    ),
    (
        "Cairn Buyers",
        "settlement note",
        "split a freight allowance",
        "test invoices",
        "credit reference",
    ),
    (
        "Redgate Retail",
        "carrier repair",
        "retained the old mounting board",
        "transit cages",
        "incoming docket",
    ),
    (
        "Trellis Finance",
        "received notice",
        "changed the effective booking",
        "loan units",
        "liquidation slip",
    ),
    (
        "Eastham Stores",
        "staging certificate",
        "cancelled the trial certificate",
        "register stations",
        "production seal",
    ),
    (
        "Summit Freight",
        "destination card",
        "relabelled the handling depot",
        "cross-dock cases",
        "plant signature",
    ),
)


def correspondence(j):
    i = j % len(ACCOUNTS)
    stage = j // len(ACCOUNTS)
    account, issue, change, units, record = ACCOUNTS[i]
    old = f"{account.split()[0][:3].upper()}-{731 + i * 17}"
    lot = f"{old}/{('N', 'P', 'S')[i % 3]}"
    other = f"{old}/{('K', 'V', 'J')[i % 3]}"
    paragraphs = [
        f"{account} has opened the {issue} file for {units}. The two bookings {lot} and {other} arrived under one buyer instruction. Receiving will sign them separately. Procurement wants the field copy to retain the original {record} even if the customer replaces its purchase order.",
        f"The production team {change} on the {lot} pilot. The carrier's invoice still displays {other} in the remarks copied from last quarter. Our drawing register shows a common sales description, but that is a product-family cross-reference. We have asked the receiving clerk which serials were physically put through the revised station.",
        f"The first attachment was a forecast from {account}. Its subject line says final because the freight quote closed, not because the new {record} was accepted. Retain it on the commercial record. An operational transfer should depend on the signature matching the actual {lot} build.",
        f"The floor supervisor checked the {record} on both {units} receipts. {lot} carries the new operation. {other} returned with a replacement label but the old build. The junior buyer grouped them on the invoice because the freight rate was common. A later discussion of carriage fees must not rewrite these receipt facts.",
        f"Our accounts office reversed the allocation previously shown against {other}. The original debit remains visible below the credit in the bank extract. The corrected amount belongs to {lot}. For the reason, open the February {issue} file together with the signed equipment note; the bookkeeper did not re-inspect the {units}.",
        f"{account} has requested an extension on its {issue}. The branch agreed to the shipping slot extension only. The board minutes contain no signed variation to the {record} or the period for challenging an earlier liquidation. Keep the revised pickup day separate from the statutory day.",
        f"The second site has located the missing counterpart of the {record}. It refers to {other}, not {lot}. Both goods appeared in the same field demonstration and both were taken by the same forwarder. One was returned to stores; only the other entered the signed production series.",
        f"We checked the exception report against the photographs retained for {account}. The discrepancy comes from transcribing the tooling location as the receiving depot. Read the original {record} and the effective date of the {issue} change before adjusting any completed entry.",
        f"The archived {units} matter is ready to close. {account} kept the initial clearance, the corrective instrument and the net bank receipt as separate objects. The next team may reuse the physical comparison if it establishes a link between the new serial and {lot}.",
        f"The disputed copy of the {record} has been returned to the regional office. Store the disagreement with its originating party. A more recent subject line does not extend the decision on {lot} to {other}. The chain of acceptance dates remains in the {issue} file.",
    ]
    return f"{account} | {issue} | {old}", paragraphs[min(stage, len(paragraphs) - 1)]


def neighbour(j, kind, n):
    account, issue, change, units, record = ACCOUNTS[
        (j + (0 if kind == "hq" else 4)) % 12
    ]
    holding = [
        f"The panel accepted the concession for {units} bearing the signed {record} from {account}. Its scope follows dispatch lot {1137 + j * 19}; a later retail owner does not inherit the concession on an untested unit.",
        f"Counsel read the change to the {issue} as group-wide. The record shows that when the facility {change}, its second site kept the previous configuration. The disposition follows the plant counterpart, not the purchase order carrying the group name.",
        f"Both exhibits bear {style(n)}. Only the return copy records the {record} after the last inspection. The office sustained the earlier declaration on the first exhibit and directed prospective adjustment on later articles meeting the changed facts.",
        f"The replacement acknowledgement for the {issue} arrived after the disputed clearance. Nothing in the signed decision provided retrospective relief. The named transferee of the {units} may seek a prospective decision on the new build.",
        f"On the {account} record the carrier supplied a credit after liquidation. There was no duplicate customs payment on the adjacent booking. The panel ordered a correction only to the account with both the bank credit and its signed {record}.",
        f"The applicant proposed to read {change} as equivalent to acceptance for a second production line. The routing evidence placed the operation at an inspection bench, with the operative {record} still held at the mounting site. The petition failed for the second line.",
    ][j % 6]
    return (
        f"In the {account} matter the panel compared {NAMES[n - 1]} with its separately invoiced {units}. "
        + holding
    )


def technical_history(n):
    family = FAMILY[n - 1]
    issue, probe, interpret = {
        "KIT": (
            "the supplied maintenance operation",
            "inventory the components as displayed together",
            "whether the tools jointly perform a single operation or merely share a sale carton",
        ),
        "SHELL": (
            "the exposed load face",
            "separate the inner liner from the measured outer structure",
            "why mass fractions and surface shares can give opposite classifications",
        ),
        "BOARD": (
            "the mounted controller",
            "trace the mounting plant separately from the final case",
            "how the image and metrology records attach to this particular population run",
        ),
        "OPT": (
            "the optical path",
            "take the duty reading after attaching the carrier",
            "whether the receiving stamp was a calibrated acceptance or a stores acknowledgement",
        ),
        "SENSOR": (
            "the installed loop",
            "compare the bench wiring with the destination harness",
            "whether it entered a closed production loop rather than a removable demonstration stand",
        ),
        "PRESS": (
            "the carriage movement",
            "inspect the detent and its alternative routing",
            "whether the assembly is fixed to a single operation or can be returned intact to office use",
        ),
    }.get(
        family,
        (
            "the stamped chassis",
            "match the plate independently to the certified line card",
            "which branch a replacement fascia belongs to after a partial change of scope",
        ),
    )
    return (
        f"The project file for {NAMES[n - 1]} was opened after disagreement between the receiving bay and the design office over {issue}. "
        f"The build engineer was asked to {probe}. The sales sheet bundled optional operations because all alternatives shared an outer casing. The quality sheet records the option actually signed on dispatch. "
        f"Reading both files matters to the operator deciding {interpret}.\n\n"
        f"The master print is {style(n)}. Dispatch copy {310 + n * 31}/B went to {PORTS[n % 4]}; the picker's copy {310 + n * 31}/C went to the stores team. "
        "The different suffixes distinguish custody copies of a drawing and do not themselves denote new production revisions. The board traveler, assembly certificate and receiving record have different owners. "
        "A return label can be physically attached before the line revises the signed traveler. Where measurements disagree, identify the actual lot and stage of assembly before changing an entered item."
    )
