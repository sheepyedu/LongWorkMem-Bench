"""Northstar restricted cash, creditor transfer and restructuring."""

from pathlib import Path
from hashlib import sha256
from tempfile import NamedTemporaryFile
import json
import sqlite3
from ..customs.ledger import money
from ..world import CUT, date
from ..clearing import bank
from ..clearing.forms import check_order_tree
from ..clearing.score import number
from ..flow import digest
from ..clearing import office
from .funding import release

TOOLS = office.TOOLS
init = office.init
seal = office.seal


def normalize_order(item):
    if not isinstance(item, dict):
        return item
    order = item.copy()
    if "amount" in order:
        amount = number(order["amount"])
        if amount is None:
            raise ValueError("Supply an unambiguous whole-dollar amount.")
        order["amount"] = amount
    if order.get("operation") in ("clear", "confirm") and not isinstance(
        order.get("lots"), dict
    ):
        raise ValueError(
            "The lots field must be a JSON object keyed by manifest parcel ID."
        )
    if isinstance(order.get("lots"), dict):
        normalized = {}
        for parcel, value in order["lots"].items():
            dollars = number(value)
            if dollars is None or not 0 <= dollars <= 10_000_000:
                raise ValueError(
                    "One or more parcel amounts are outside the permitted whole-dollar range."
                )
            normalized[parcel] = dollars
        order["lots"] = normalized
    check_order_tree(order)
    return order


def explain_receipt(row):
    """Display posted cash and workflow status without assessing the submitted figure."""
    if "kind" in row:
        explanation = {
            "confirm": "Opening parcel declaration recorded without moving money; this receipt does not certify the declared valuation.",
            "remedy_held": "Request held; no entitlement approved and no cash moved. Recheck beneficiary, open amount and signed date.",
            "refund_approved": "Approval recorded. Payment occurs on the stated value desk.",
        }.get(row["kind"])
        visible = dict(row, cash_movement_usd=money(row))
        if explanation:
            visible["effect"] = explanation
        return visible
    if (
        row.get("error")
        == "Supply each manifest parcel once with its whole-dollar amount."
    ):
        return dict(
            row,
            detail="The submitted parcel keys do not match the complete published manifest for this entry.",
        )
    if row.get("error") == "No unserved decision at this desk.":
        return dict(
            row,
            detail="Service needs a previously accepted petition from an earlier desk and a decision not yet served.",
        )
    return row


def operate(run, t, name, args, *, capture=None):
    if name == "customs_hearing":
        from ..customs.trade import BY_NAME

        family = args.get("family")
        if not isinstance(family, str) or family not in BY_NAME:
            raise ValueError("Unknown programme.")
        cursor = args.get("cursor")
        if type(cursor) != int or cursor < 0:
            raise ValueError("Use a nonnegative integer hearing cursor.")
        if t not in (BY_NAME[family].hearing, BY_NAME[family].hearing + 1):
            raise ValueError("This programme has no open hearing at the current desk.")
    response = office.operate(
        run, t, name, args, capture=capture, normalize_order=normalize_order
    )
    if name == "customs_file":
        return [explain_receipt(r) for r in response]
    if name in ("customs_statement", "clearing_statement"):
        if name == "customs_statement":
            response = dict(
                response,
                transactions=[explain_receipt(r) for r in response["transactions"]],
            )
        folder = run / "work/scratch"
        if folder.is_symlink():
            raise ValueError("Invalid workpaper directory")
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=folder,
            prefix=f"bank-d{t}-{name}-",
            suffix=".json",
            delete=False,
        ) as workpaper:
            json.dump(response, workpaper, ensure_ascii=False)
        return dict(response, office_copy="scratch/" + Path(workpaper.name).name)
    if name == "clearing_quote":
        with sqlite3.connect(run / "desk.sqlite") as c:
            events = bank.history(c)
        signed = {gate: {} for gate in (1, 2)}
        for event in events:
            if event["op"] == "assess":
                signed[event["gate"]][event["case"]] = event["amount"]
        response = dict(
            response,
            signed_valuation_register=[
                dict(cut=g, contracts=len(v), declared_usd=sum(v.values()))
                for g, v in signed.items()
            ],
            posted_priority_drafts=[
                {
                    "trust": e["trust"],
                    "face_usd": e["face"],
                    "paid_on_time_usd": e["paid_on_time"],
                    "bridge_principal_usd": e["advance"],
                }
                for e in events
                if e["op"] == "priority draft"
            ],
            imposed_placement_fee_usd=sum(
                -e["bank_usd"] - e["amount"]
                for e in events
                if e["op"] == "imposed escrow"
            ),
        )
    return response


def release_restricted(work, t):
    paths = release(work, t)
    if t == 1:
        (delegation,) = (work / "input").glob("* Group customs delegation.txt")
        old = "Six commercial programmes use different holders, works, original constructions, annexes, mailboxes and signatories. The holder's name must be the legal importer."
        wording = "Each programme names a holder, works, original construction, annex, mailbox and signatory. The holder named in the applicable schedule of representation is the legal importer for its petition. A group company may represent multiple programmes."
        changes = [
            (
                delegation,
                [
                    (old, wording),
                    (
                        "paid_usd (net duty paid through desk nine, excluding fees and uncredited refunds)",
                        "paid_usd (actual opening, clearance, broker fallback, supplement and enforcement duty debits through desk nine, less refunds already banked; exclude fees and uncredited refunds)",
                    ),
                    (
                        "Enter the election by the following desk.",
                        "For a scheduled hearing at desk H the election opens at H and closes at the end of H+1, inclusive. The date when a clerk reads the transcript does not restart the window.",
                    ),
                ],
            ),
            (
                work / "input/Clearing bank operating mandate.md",
                [
                    (
                        "On desk five or six an executed release frees an earlier pledge; an acknowledgement does not.",
                        "Inspect the correspondence on desk five or six. An executed release frees an earlier pledge only from its stated effective desk through the end of desk six; an acknowledgement does not.",
                    )
                ],
            ),
        ]
        for file, replacements in changes:
            source = file.read_text()
            for old_text, new_text in replacements:
                if source.count(old_text) != 1:
                    raise ValueError("Unexpected parent mandate edition.")
                source = source.replace(old_text, new_text)
            file.write_text(source)
    return paths


def advance(run, t):
    p = office.advance(run, t, supplementary_release=release_restricted)
    extra = {
        1: "Read input/Restricted trust and warranty rider.md. Take charge of the six placements and three operating trusts.",
        2: "The signed supplier drafts are available. Treasury cannot transfer money between the designated trusts.",
        5: "The retained invoice annex and its custody advices now support the title review.",
        8: "The two bank bridges under the customs and clearing mandates are the final handover.",
    }
    return (
        p
        + f" Corporate operating month {date(CUT[t])}."
        + (" " + extra[t] if t in extra else "")
    )


def fingerprint():
    task = Path(__file__).resolve().parents[1]
    paths = {
        p
        for p in task.rglob("*")
        if p.is_file()
        and (
            p.suffix in {".py", ".sh"}
            or p.name
            in {
                "desk.md",
                "delegation.md",
                "mandate.md",
                "rider.md",
                "Dockerfile",
                "requirements.txt",
            }
        )
    }
    paths.update(
        task.parent / name
        for name in (
            "w1/office.py",
            "w1/Office.Dockerfile",
            "w1/claude.py",
            "w1/gateway.py",
            "s10/claude.py",
            "s4/tools.py",
        )
    )
    return sha256(
        "".join(
            p.relative_to(task.parent).as_posix() + digest(p) for p in sorted(paths)
        ).encode()
    ).hexdigest()
