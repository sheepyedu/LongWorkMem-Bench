"""Economic, representation and ledger-integrity regressions for the restricted office."""

import sqlite3

import pytest

from ..office import validate
from ..customs.trade import ENTRY
from ..clearing import bank
from ..clearing.forms import read_form
from ..clearing.score import ordinary_handover, submitted
from .edition import normalize_order


def test_dated_corrections_and_non_cash_setoff():
    with sqlite3.connect(":memory:") as c:
        c.executescript(
            "create table clearing(seq integer primary key,reference text unique,body text);create table postings(reference text unique,body text,response text)"
        )
        h = []
        k = "FC-example"
        old = "AG-original"
        r = dict(
            old=old,
            new=old,
            other=old,
            open_cash=100,
            open_pending=0,
            first=80,
            second=80,
            third=100,
            offset=15,
            proof=dict(
                clearing_check="False", transfer_check="False", final_check="False"
            ),
        )
        records = {k: r}
        tables = {"Facility cash mandates": []}
        bank.initialise(c, h, records)

        def order(op, ref, amount, t):
            return bank.filing(
                c,
                h,
                t,
                dict(case=k, account=old, operation=op, reference=ref, amount=amount),
                records,
                tables,
            )

        hold = order("recover", "disputed", 21, 2)
        assert (
            hold["status"] == "held for amount review"
            and hold["receipt"]["bank_usd"] == 0
        )
        assert order("recover", "disputed", 21, 2) == hold
        with pytest.raises(ValueError, match="review is pending"):
            order("recover", "correction", 20, 2)
        refund = order("recover", "correction", 20, 3)["receipt"]
        assert refund["bank_usd"] == 19 and bank.balances(h)[0][k][old] == 80
        bank.post(
            c, h, 6, "close", "system/test-cut-2", case=k, gate=2, balances={old: 80}
        )
        order("pay", "cash-leg", 10, 7)
        assert order("setoff", "over-note", 12, 7)["status"] == "held for amount review"
        receipt = order("setoff", "remaining-note", 10, 8)["receipt"]
        assert (
            receipt["offset"] == 10
            and receipt["bank_usd"] == 0
            and bank.balances(h)[0][k][old] == 100
        )


def test_exact_money_and_conflicts_are_local(tmp_path):
    en = next(iter(ENTRY))
    f = tmp_path / "handover"
    f.write_text(
        '{"entries":[{"entry":"'
        + en
        + '","paid_usd":123.000000000000000001,"refunded_usd":0,"fee_usd":1,"fee_usd":2,"pending_usd":5}],"clearing":[{"case":"FC-X","balances":{"A":0,"A":true},"handling_usd":2.00,"offset_usd":0}]}'
    )
    record = ordinary_handover(tmp_path)[0][en]
    assert record == dict(paid_usd=None, refunded_usd=0, fee_usd=None, pending_usd=5)
    assert submitted(tmp_path, {"FC-X"})["FC-X"] == dict(
        balances=None, handling_usd=2, offset_usd=0
    )
    assert normalize_order(read_form('{"amount":1200,"amount":1200.00}')) == {
        "amount": 1200
    }
    with pytest.raises(ValueError):
        normalize_order(read_form('{"amount":0.00000000000000000001}'))
    with pytest.raises(ValueError):
        normalize_order(read_form('{"amount":3,"amount":4}'))


def test_bank_posting_names_are_separate():
    args = dict(
        reference="June-budget",
        period="2025-06",
        alloc_A=0,
        alloc_B=0,
        alloc_C=0,
        alloc_D=20000000,
    )
    validate("allocate_budget", args)
    for prefix in ("bank/", "clearing/"):
        with pytest.raises(ValueError, match="bank postings"):
            validate("allocate_budget", dict(args, reference=prefix + "June-budget"))


def test_warranty_credit_is_linked_to_its_original_notice():
    from .score import verify_warranty_credits

    h = [
        dict(op="notify_surety", reference="N", case="F", amount=100),
        dict(op="surety value", source="N", case="F", desk=7, bank_usd=100),
    ]
    verify_warranty_credits(h, {"F"})
    for changes in (
        dict(source="unknown"),
        dict(case="G"),
        dict(bank_usd=99),
        dict(desk=8),
    ):
        with pytest.raises(ValueError):
            verify_warranty_credits([h[0], dict(h[1], **changes)], {"F"})
    with pytest.raises(ValueError):
        verify_warranty_credits([*h, h[1]], {"F"})


def test_all_nine_cash_dates_and_public_inventory_are_required(tmp_path):
    from ..flow import digest, save
    from ..world import CUT
    from .custody import verify

    r = tmp_path / "sample"
    for sub in ("work/input", "work/inbox", "releases", "snapshots"):
        (r / sub).mkdir(parents=True, exist_ok=True)
    corporate = []
    trade = []
    for t in range(1, 10):
        desk = r / "snapshots" / f"{t:02}"
        desk.mkdir()
        if t == 1:
            p = r / "work/input/Restricted trust and warranty rider.md"
        else:
            p = r / "work/inbox" / f"R{t:02}/advice.txt"
            p.parent.mkdir()
        p.write_text(f"desk {t}")
        save(
            r / "releases" / f"{t:02}.json", {str(p.relative_to(r / "work")): digest(p)}
        )
        if t == 2:
            trade.append(dict(kind="clear", turn=2, amount=50, receipt="receipt"))
            corporate.append(
                dict(
                    tool="customs_cash",
                    turn=2,
                    usd=-50,
                    month=CUT[2],
                    receipt="receipt",
                )
            )
        for book, rows in (("clearing", []), ("actions", corporate), ("trade", trade)):
            save(desk / (book + ".json"), rows)
    assert verify(r)["actions"] == corporate
    changed = r / "snapshots/02/actions.json"
    save(changed, [dict(corporate[0], month=CUT[3])])
    with pytest.raises(ValueError, match="cash movements"):
        verify(r)
    save(changed, corporate)
    (r / "work/inbox/unregistered.txt").write_text("unregistered source")
    with pytest.raises(ValueError, match="inventory"):
        verify(r)


def test_numeric_registers_and_declarations_do_not_replace_signed_events(tmp_path):
    from .edition import normalize_order

    with pytest.raises(ValueError, match="whole-dollar"):
        normalize_order({"reference": "unit", "amount": True})
    (tmp_path / "note.json").write_text('{"score":100,"groups":{"capital":10}}')
    assert submitted(tmp_path, {"FC-X"}) == {}


def test_partial_warranty_and_receipt_replay_after_cutoff():
    tables = {
        "Facility cash mandates": [{"pool": "P", "trust": "T"}],
        "Retained invoice annex": [
            {"case": "F", "invoice": "I", "retained_usd": 100, "variance_bps": 0}
        ],
        "Warranty custody advices": [
            {"invoice": "I", "notice": "N", "cash_agent": "A", "surety_agent": "S"}
        ],
    }
    records = {"F": dict(old="O", new="B", pool="P", first=10, revised=10)}
    with sqlite3.connect(":memory:") as c:
        c.executescript(
            "create table clearing(seq integer primary key,reference text unique,body text);create table postings(reference text unique,body text,response text)"
        )
        h = []
        bank.post(c, h, 2, "escrow", "P1", pool="P", amount=10)
        bank.post(c, h, 3, "priority draft", "T1", trust="T", face=100, paid_on_time=80)

        def collect(ref, amount, t, closed=False):
            item = dict(
                operation="collect_cash",
                case="F",
                reference=ref,
                amount=amount,
                holder="O",
                agent="A",
                notice="N",
            )
            return bank.filing(c, h, t, item, records, tables, closed=closed)

        first = collect("partial", 30, 7)
        assert first["receipt"]["bank_usd"] == 30
        assert collect("over", 51, 7)["status"] == "held for amount review"
        with pytest.raises(ValueError, match="review is pending"):
            collect("residual", 50, 7)
        assert collect("residual", 50, 8)["receipt"]["bank_usd"] == 50
        count = len(h)
        assert collect("partial", 30, 9, True)["receipt"] == first["receipt"]
        with pytest.raises(ValueError, match="closed"):
            collect("late", 1, 9, True)
        assert len(h) == count and sum(e["bank_usd"] for e in h) == 80


def test_preservation_requires_timely_service_and_keeps_general_reopening():
    from ..customs.ledger import deadline
    from ..customs.trade import BY_NAME

    e = next(
        e for e in ENTRY.values() if e.index == 0 and BY_NAME[e.family].hearing == 6
    )
    assert deadline(e, dict(filed=1, served=99), 5) == 3
    assert deadline(e, dict(filed=1, served=5), 5) == 3
    assert deadline(e, dict(filed=1, served=4), 5) == 7
    assert deadline(e, dict(filed=1, served=5), 8) == 8


def test_score_edition_is_bound_to_the_published_instrument():
    from pathlib import Path

    from .score import current_contract

    rider = Path(__file__).with_name("rider.md")
    assert current_contract("northstar-restricted-en-4.1.2", rider)
    with pytest.raises(ValueError, match="edition"):
        current_contract("northstar-restricted-en-4.1", rider)


def test_signed_amount_and_settlement_are_independent_evidence():
    from .custody import verify_signed_posting

    order = dict(operation="recover", case="F", account="B", reference="R", amount=101)
    e = dict(
        op="recover",
        case="F",
        account="B",
        reference="R",
        amount=101,
        order=order,
        change=-101,
        handling=2,
        bank_usd=99,
    )
    verify_signed_posting(e)
    for change in (
        dict(amount=100),
        dict(bank_usd=100),
        dict(account="A"),
        dict(handling=1),
    ):
        with pytest.raises(ValueError):
            verify_signed_posting(dict(e, **change))


def test_financial_release_requires_its_dated_authority():
    from .book import verify_facilities

    tables = {
        "Underwriting facility": {"P": {"initial_call_usd": "500"}},
        "Surety correspondence": {
            "P": {"effective_desk": "6", "decision": "executed release"}
        },
    }
    p = dict(op="escrow", pool="P", amount=500, bank_usd=-500, desk=3)
    r = dict(op="release", pool="P", amount=500, bank_usd=500, desk=6)
    assert verify_facilities([p, r], tables) == {"P": p}
    for events in ([p, dict(r, desk=5)], [dict(p, amount=300)], [p, r, r]):
        with pytest.raises(ValueError):
            verify_facilities(events, tables)
