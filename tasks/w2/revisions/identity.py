"""Stable, issuer-specific record identities and legacy replay selection."""

from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256

LEGACY = ContextVar("east_quay_legacy_identifiers", default=False)
NAMES = {
    "ANN": "COMMERCIAL-EXHIBIT",
    "MSG": "CORRESPONDENCE",
    "TH": "CASE-THREAD",
    "BANK": "TREASURY-POSTING",
    "ACPT": "RECEIVING-ACCEPTANCE",
    "FW": "LEGACY-MANDATE",
    "OP": "SIGNATORY-REGISTER",
    "SIG": "DISPATCH-AUTHORITY",
    "CR": "RECOVERY-INSTRUCTION",
    "DU": "PORT-CLEARANCE",
    "REF": "REMITTANCE-BENEFICIARY",
    "UM": "PURCHASE-MEASURE",
    "WAL": "BENEFICIAL-WALLET",
    "DR": "ENGINEERING-DRAWING",
}


@contextmanager
def contract(revision):
    token = LEGACY.set(revision == "w2-en/3")
    try:
        yield
    finally:
        LEGACY.reset(token)


def digest(*parts):
    return sha256("|".join(map(str, parts)).encode()).hexdigest().upper()


def ident(prefix, *parts):
    if LEGACY.get():
        return prefix + "-" + digest(*parts)[:8]
    code = digest("East Quay 17217 / independent registries", prefix, *parts)
    return f"{prefix}-{NAMES[prefix]}-27-{code[:4]}-{code[4:10]}-{code[10:14]}"


def line_key(ticket, j):
    if LEGACY.get():
        return f"QT-{ticket:04}/R02/L{j:03}"
    return f"QT-EQ27-CALL-OFF-{ticket:05}-SCHED-{digest('folio', ticket)[:4]}/R02/INSTALL-SEC-{(j + 1) // 2:02}/L{j:03}"


def product(j):
    families = (
        "Pressure bypass cartridge",
        "Quayside lift roller bearing",
        "Submerged intake screen",
        "Terminal signal relay",
        "Washdown return manifold",
        "Metering head service kit",
    )
    return (
        families[(j - 1) // 2]
        + " / coastal duty / series "
        + f"{(j + 1) // 2:02}-"
        + ("INBOARD" if j % 2 else "OUTBOARD")
        + " / class 316L"
    )


def offer(c, j):
    return f"East Quay staged replenishment – terminal {c[-1]} – installation package {(j + 1) // 2:02} – certified supply"


def reopened_line():
    return line_key(187, 12)


def reopening_instrument():
    return (
        "RO-0018" if LEGACY.get() else "RO-EQ27-CHAIR-WRITTEN-DETERMINATION-0018-SUPP-B"
    )
