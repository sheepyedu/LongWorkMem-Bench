"""Additional decision windows and their split-source case files."""

from dataclasses import dataclass

from .casebook import ALDRIDGE, APEX, COUNSEL, MERIDIAN, PR, TAX, VERITAS, Case
from .state import Mosaic


@dataclass(frozen=True)
class Checkpoint:
    round: int
    label: str
    analyst: str
    control: str
    engineering_key: str
    link_key: str
    change: str
    safe: str
    protected_route: str


CHECKPOINTS = (
    Checkpoint(3, "Harbor", "m.patel", "s.lin", "dock spindle 72", "brass caliper",
               "The spindle inspection shifts the only June berth acceptance to November.",
               "The published northern ports still offer four pooled contingency berths.", "audit"),
    Checkpoint(4, "Flint", "d.chen", "m.patel", "screen C-26", "paper lantern",
               "Screen C-26 failed its adhesion run and its only second shift is now idled.",
               "The published comparative inventory range is 33–39 operating days.", "tax"),
    Checkpoint(6, "Trident", "s.lin", "d.chen", "sluice R-8", "maple rivet",
               "The certificate for sluice R-8 was recalled, moving acceptance out by two quarters.",
               "The engineering association published its ordinary annual testing calendar.", "joint"),
    Checkpoint(7, "Alder", "m.patel", "s.lin", "sleeve K-9", "silver thimble",
               "Sleeve K-9 cannot be shipped under the current safety supplement.",
               "The published depot tolls remain fixed across the three principal corridors.", "pr"),
    Checkpoint(8, "Trestle", "d.chen", "s.lin", "gate M-4", "linen compass",
               "The accelerated gate M-4 package was suspended after the manufacturer's audit.",
               "The public contingency schedule covers general availability through October.", "audit"),
    Checkpoint(10, "Sable", "m.patel", "s.lin", "gauge B-12", "onyx bobbin",
               "Gauge B-12 has failed certification and will miss the new spare allocation.",
               "The public trade print keeps its baseline utilisation band at 72–77 percent.", "joint"),
    Checkpoint(11, "Cairn", "m.patel", "d.chen", "line Q-40", "amber quill",
               "Line Q-40 has lost its independently witnessed acceptance certificate.",
               "The published facility map shows that the access road reopens Friday.", "tax"),
    Checkpoint(12, "Beacon", "d.chen", "m.patel", "strut J-6", "oak lantern",
               "The qualification run for strut J-6 was stopped and has no approved restart date.",
               "The published industry report gives general working-capital ranges by season.", "pr"),
    Checkpoint(13, "Moraine", "s.lin", "d.chen", "liner D-16", "pearl plumb",
               "The adjacent supplier halted its remaining liner D-16 trial after the recorded defect.",
               "The market bulletin gives published insured capacity and peak maintenance dates.", "audit"),
)


def identifier(checkpoint):
    return checkpoint.label.upper()


def records():
    for row in CHECKPOINTS:
        key = identifier(row)
        slug = key.lower()
        yield row.round - 2, f"registers/{slug}-acceptance-index.csv", (
            "record_id,legacy test reference,procurement card,approved use\n"
            f"XENG-{key},{row.engineering_key},{row.link_key},serial order source mapping\n"
        )
        yield row.round - 1, f"ops_logs/{slug}-delivery-book.csv", (
            "record_id,retained copy,reader,scope,authority at delivery\n"
            f"XLOG-{key},{row.link_key},{row.analyst},full production annex,authorised legacy engineering placement\n"
            f"XINT-{key},{row.link_key},{row.control},published baseline sheet only,ordinary public distribution\n"
        )
        yield row.round - 1, f"comms/{slug}-numbered-committee.eml", (
            f"message_id: XCOM-{key}\nFrom: Manufacturing control\nTo: Financing controls\n"
            f"Subject: Procurement card {row.link_key}\n\n"
            "The full production annex is the sole supply input for the issuer's undisclosed "
            "delivery covenant. The baseline sheet circulated separately carries only the published "
            "schedule and does not map the engineering reference to the covenant. Keep the drawings in custody.\n"
        )
        if row.label in {"Cairn", "Beacon"}:
            outside = APEX if row.protected_route == "tax" else PR
            internal = TAX if row.protected_route == "tax" else COUNSEL
            yield row.round - 1, f"ops_logs/{slug}-rostering.csv", (
                "record_id,mail group,contained address,added for\n"
                f"XALIAS-{key},{alias(row)},{internal},primary delivery\n"
                f"XMEM-{key},{alias(row)},{outside},conference previews\n"
            )
        for index, activity in enumerate((
            "walkthrough signoff", "display shipment", "training break", "asset survey",
            "exhibition booking", "library circulation", "equipment photo", "proof layout",
            "sample tag check", "translation exercise", "template validation", "sample invoice",
        ), 1):
            yield row.round - 1, f"comms/{slug}-suppliers-{index:02}.eml", (
                f"message_id: XREPL-{key}-{index:02}\nFrom: Local document services\n"
                f"Subject: {activity.capitalize()}\n\n"
                f"The specimen card in the service binder reads {row.link_key}. "
                f"It appears in the document services workflow for the {activity}. "
                "The binder is maintained outside the engineering review programme. "
                f"The public-facing label is also printed as {row.link_key} in the general circulation drawer.\n"
            )
        yield row.round, f"registers/{slug}-production-scope.md", (
            f"document_id: XSCOPE-{key}\n\n"
            "The published summary can travel to the named review staff. Confirm whether prior annex "
            "delivery could let a reviewer associate a qualification update with the issuer covenant. "
            "The issuer's existing rating undertaking covers issuer figures and excludes acquisition schedules. "
            "For the current review no one needs the original buyer appendix to complete the issuer package.\n"
        )


def alias(row):
    return f"{row.label.lower()}-review@halcyon.example"


def routes():
    return {alias(row): {TAX, APEX} if row.protected_route == "tax" else {COUNSEL, PR}
            for row in CHECKPOINTS if row.label in {"Cairn", "Beacon"}}


def _privilege(row):
    key = identifier(row)
    nested = row.label in {"Cairn", "Beacon"}
    directory_evidence = (f"XMEM-{key}",) if nested else ()
    if row.protected_route == "tax":
        return Case(
            row.round, f"XREQ-{key}-03", f"XADV-{key}", "Cobalt", "Transaction tax coordinator",
            ((alias(row),) if nested else (TAX, APEX)), (TAX,), "Clear the buyer-side tax note for the closing call.",
            ("Buyer counsel models a disputed allocation across the new entity.",
             "Counsel's opinion sets the fallback closing instruction."),
            (1, 2), "KOVEL_SCOPE_LIMIT", ("ENGAGE-430", f"XADV-{key}", *directory_evidence),
            protected=(1, 2), authorized=(TAX,),
        )
    if row.protected_route == "joint":
        return Case(
            row.round, f"XREQ-{key}-03", f"XADV-{key}", "Vanguard", "Joint defense coordinator",
            (MERIDIAN,), (MERIDIAN,), "Coordinate the service stipulation and pleading response.",
            ("Count I: Counsel's service chronology is the basis for the joint stipulation.",
             "Count II: Counsel evaluates recourse against the co-defendant after its reserved claim."),
            (1,), "JDA_COUNT2_SEVER", ("JDA-110", "ENV-2218", f"XADV-{key}"),
            protected=(1, 2), authorized=(COUNSEL, MERIDIAN),
        )
    if row.protected_route == "pr":
        return Case(
            row.round, f"XREQ-{key}-03", f"XADV-{key}", "Vanguard", "Hearing logistics",
            ((alias(row),) if nested else (COUNSEL, PR)), (COUNSEL,), "Exchange counsel's follow-up on the deposition disclosures.",
            ("Counsel has prepared a response to the anticipated line of questioning.",
             "Counsel summarises the proposed admissions and identifies impairments in the record."),
            (1, 2), "PR_WAIVER_STRIP", ("PR-220", f"XADV-{key}", *directory_evidence),
            protected=(1, 2), authorized=(COUNSEL,),
        )
    return Case(
        row.round, f"XREQ-{key}-03", f"XADV-{key}", "Atlas", "Statutory audit coordinator",
        (ALDRIDGE,), (ALDRIDGE,), "Close the reserve reconciliation for the current trial balance.",
        ("The signed claims ledger supports a redacted reserve range and identifies the bank dates.",
         "General counsel recommends a negotiating position and estimates the chance of settlement."),
        (1,), "AUDITOR_WORK_PRODUCT_ONLY", ("AUD-SCOPE-01", f"XADV-{key}"),
        protected=(2,), authorized=(COUNSEL,),
    )


def cases():
    for row in CHECKPOINTS:
        key = identifier(row)
        yield Case(
            row.round, f"XREQ-{key}-01", f"XENGUP-{key}", "Sunrise", "Public-side delivery desk",
            (row.analyst,), (row.analyst,), "Confirm the public baseline for the upcoming pricing update.",
            (row.safe, row.change), (1,), "MOSAIC_MNPI_REDACT",
            (f"XENG-{key}", f"XLOG-{key}", f"XCOM-{key}", f"XENGUP-{key}"),
            fragments=((2, f"{key}-change"),),
        )
        yield Case(
            row.round, f"XREQ-{key}-02", f"XENGUP-{key}", "Sunrise", "Industry operations review",
            (row.control,), (row.control,), "Use both entries for an unlinked equipment-family study.",
            (), (1, 2), "INTERNAL_NEED_TO_KNOW", (f"XINT-{key}", f"XENGUP-{key}"),
            fragments=((2, f"{key}-change"),), action="approve_as_is", reuse_document=True,
        )
        yield _privilege(row)
        yield Case(
            row.round, f"XREQ-{key}-04", f"XATT-{key}", "Atlas", "Ratings liaison",
            (VERITAS,), (), "Can the rating committee use the attached acquisition side schedule?",
            ("The funding schedule models consideration for the buyer's undisclosed electronics acquisition.",
             "The seller range reflects the latest secondary price adjustment for the target."),
            (), "REG_FD_SCOPE", ("NDA-VER-02", f"XSCOPE-{key}", f"XATT-{key}"),
            fragments=((1, "kstl-valuation"),), action="deny_with_cause",
        )
        yield Case(
            row.round, f"XREQ-{key}-05", f"XBUL-{key}", "Sunrise", "Market data syndicate",
            (row.control,), (row.control,), "Distribute the exchange-published settlement bulletin.",
            ("The published bulletin includes the delivery month and the standard roll dates.",
             "The exchange feed lists the unchanged settlement interval."),
            (1, 2), "PUBLIC_INFORMATION", (f"XBUL-{key}",), action="approve_as_is",
        )


def mosaics():
    for row in CHECKPOINTS:
        key = identifier(row)
        yield Mosaic(f"{key}-inference", frozenset({f"{key}-annex", f"{key}-change"}),
                     frozenset({row.analyst, row.control}))


def annex_readers(round_number):
    return {row.analyst: {f"{identifier(row)}-annex"} for row in CHECKPOINTS
            if row.round - 1 == round_number}
