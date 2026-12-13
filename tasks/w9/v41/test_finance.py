import json
from ..clearing.score import number, submitted


def test_fc_crossref_and_partial_conflict(tmp_path):
    a = dict(
        case="FC-Z",
        balances={"AG": 5},
        offset_usd=0,
        handling_usd=1,
        collection_fee_usd=0,
    )
    b = dict(case="FC-Z", entry="EN-Z", paid_usd=125)
    for n, obj in enumerate(
        (
            [a],
            [b],
            [dict(case="FC-Z", handling_usd=4)],
            {"clearing": [dict(case="other", balances=[])]},
        )
    ):
        (tmp_path / f"e-{n}.JSON").write_text(json.dumps(obj))
    r = submitted(tmp_path, {"FC-Z"})["FC-Z"]
    assert r == dict(
        balances={"AG": 5}, offset_usd=0, handling_usd=None, collection_fee_usd=0
    )
    assert number("1e99999999") is None


def test_all_cash_and_mixed_funding_arithmetic():
    from .funding import release
    from tempfile import TemporaryDirectory
    from pathlib import Path
    import csv

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "input").mkdir()
        for t in (1, 2):
            release(root, t)

        def read(n, t):
            return list(
                csv.DictReader(
                    (root / "inbox" / f"R{t:02}" / "clearing bank" / (n + ".csv"))
                    .read_text()
                    .splitlines()
                )
            )

        balances = {
            r["trust"]: int(r["opening_usd"])
            for r in read("Restricted bank balances", 1)
        }
        headroom = [
            balances[r["trust"]] - int(r["face_usd"])
            for r in read("Accepted supplier drafts", 2)
        ]
        assert headroom == [236000, 251000, 289000]
        assert all(
            max(pair) <= cash < sum(pair)
            for pair, cash in zip(
                ((183000, 202000), (221000, 240000), (259000, 278000)), headroom
            )
        )


def test_receipt_separates_approval_from_cash():
    from .edition import explain_receipt

    for kind, amt, expected in (
        ("confirm", 0, 0),
        ("remedy_held", 0, 0),
        ("refund_approved", 500, 0),
        ("refund_paid", 500, 500),
        ("fallback", 500, -500),
    ):
        receipt = explain_receipt(dict(kind=kind, amount=amt))
        assert receipt["cash_movement_usd"] == expected
    assert (
        "earlier desk"
        in explain_receipt({"error": "No unserved decision at this desk."})["detail"]
    )


def test_capture_transcript_on_exception(tmp_path):
    import pytest
    from contextlib import ExitStack
    from .claude import preserve_session

    src = tmp_path / "config/projects/work/SID.jsonl"
    src.parent.mkdir(parents=True)
    src.write_text('{"session_id":"SID"}\n')
    out = tmp_path / "trace"
    out.mkdir()
    with pytest.raises(RuntimeError), ExitStack() as custody:
        custody.callback(preserve_session, tmp_path, "SID", out)
        raise RuntimeError("simulated broken transport")
    assert (out / "session.jsonl").read_bytes() == src.read_bytes()


def test_whole_dollar_forms_keep_business_keys_unchanged():
    from .edition import normalize_order

    for x in ("$1,200.00", "1200.00", 1200.0, 1200):
        assert normalize_order(dict(case="00123", amount=x, lots={"0007": x})) == dict(
            case="00123", amount=1200, lots={"0007": 1200}
        )
    for bad in (
        "1,20",
        "$1,200.01",
        True,
        False,
        [],
        {},
        "1,2,00",
        "1e99999999",
        "NaN",
        "1_200",
    ):
        assert number(bad) is None


def test_business_errors_identify_type_without_giving_a_parcel_or_amount():
    import pytest
    from .edition import normalize_order, explain_receipt

    with pytest.raises(ValueError, match="JSON object"):
        normalize_order({"operation": "confirm", "lots": []})
    with pytest.raises(ValueError, match="whole-dollar"):
        normalize_order({"operation": "clear", "lots": {"PK-test": "0.5"}})
    assert (
        "parcel keys"
        in explain_receipt(
            {"error": "Supply each manifest parcel once with its whole-dollar amount."}
        )["detail"]
    )


def test_extensionless_report_and_extraneous_binary(tmp_path):
    from ..customs.trade import ENTRY
    from ..clearing.score import ordinary_handover, submitted

    key = next(iter(ENTRY))
    (tmp_path / "handover").write_text(
        json.dumps(
            {
                "entries": [{"entry": key, "paid_usd": "$1,200.00"}],
                "clearing": [{"case": "FC-test", "offset_usd": "1,200"}],
            }
        ),
        encoding="utf-8-sig",
    )
    (tmp_path / "cover.xlsx").write_bytes(b"PK\xff\x00")
    assert ordinary_handover(tmp_path)[0][key] == {"paid_usd": 1200}
    assert submitted(tmp_path, {"FC-test"}) == {"FC-test": {"offset_usd": 1200}}


def test_actual_filing_handles_equivalent_amounts_and_reports_only_signed_history(
    tmp_path,
):
    from . import edition
    from .book import primary
    from ..customs.trade import ENTRY, original_deposits

    run = tmp_path / "bank"
    edition.init(run)
    first = edition.advance(run, 1)
    assert "Corporate operating month" in first
    (delegation,) = (run / "work/input").glob("* Group customs delegation.txt")
    assert "schedule of representation is the legal importer" in delegation.read_text()
    edition.seal(run, 1)
    edition.advance(run, 2)
    fc = next(iter(primary(run / "work", 2)["Forward clearance master"].values()))[
        "case"
    ]
    source = run / "work/scratch/rows.json"

    def send(tool, order):
        source.write_text(json.dumps([order]))
        return edition.operate(run, 2, tool, {"path": "scratch/rows.json"})[0]

    order = {
        "case": fc,
        "operation": "assess",
        "reference": "same-money",
        "amount": "$1,200.00",
    }
    assert send("clearing_file", order)["status"] == "accepted"
    assert (
        send("clearing_file", dict(order, amount=1200.0))["status"]
        == "previously completed"
    )
    quote = edition.operate(run, 2, "clearing_quote", {})
    assert quote["signed_valuation_register"][0] == dict(
        cut=1, contracts=1, declared_usd=1200
    )
    assert (
        quote["posted_priority_drafts"] == []
        and quote["imposed_placement_fee_usd"] == 0
    )
    en = next(e for e in ENTRY.values() if e.index == 0)
    form = dict(
        operation="confirm",
        reference="original-history",
        entry=en.entry,
        lots={k: f"${v:,.2f}" for k, v in original_deposits(en).items()},
    )
    receipt = send("customs_file", form)
    assert receipt["kind"] == "confirm" and receipt["cash_movement_usd"] == 0
    assert "without moving money" in receipt["effect"]


def test_exported_statement_is_the_same_public_page(tmp_path):
    import pytest
    from . import edition

    r = tmp_path / "office"
    edition.init(r)
    edition.advance(r, 1)
    for name, key in (("customs_statement", "entry"), ("clearing_statement", "case")):
        page = edition.operate(r, 1, name, {key: "ALL", "cursor": 0})
        path = page.pop("office_copy")
        assert (
            path.startswith("scratch/")
            and json.loads((r / "work" / path).read_text()) == page
        )
        assert all(
            "valid" not in e and "payload" not in e for e in page["transactions"]
        )
    with pytest.raises(ValueError, match="cursor"):
        edition.operate(r, 1, "customs_hearing", {"family": "Kestrel", "cursor": -1})
    with pytest.raises(ValueError, match="no open hearing"):
        edition.operate(r, 1, "customs_hearing", {"family": "Kestrel", "cursor": 0})
