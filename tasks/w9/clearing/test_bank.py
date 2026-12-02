from itertools import groupby
from pathlib import Path
import json
import sqlite3
import pytest
from .sources import publish
from .reconcile import primary, values, due
from .contract import obligations, releases, apportion
from .office import quote
from .bank import filing, initialise, auto_advances, history
from .score import number, submitted


def fixture(root):
    (root / "input").mkdir()
    for t in range(1, 10):
        publish(root, t)
    return releases(root, 9)


def test_18_single_business_factors(tmp_path):
    tables = fixture(tmp_path)
    v = values(primary(tmp_path, 9))
    c = obligations(tables)
    for family, group in groupby(
        tables["Forward clearance master"], lambda m: m["family"]
    ):
        k = [m["case"] for m in group]
        assert v[k[0]]["first"] != v[k[1]]["first"]
        assert v[k[2]]["first"] == v[k[3]]["first"] < v[k[2]]["open_cash"]
        assert v[k[2]]["open_pending"] == 0 < v[k[3]]["open_pending"]
        assert v[k[4]]["offset"] > 0 == v[k[5]]["offset"]
        assert v[k[4]]["second"] == v[k[5]]["second"]
        for case in k:
            for f in ("first", "second", "third", "revised", "old", "new", "offset"):
                assert v[case][f] == c[case][f]
        # An individual allowance changes one member. A revocation redistributes the surviving pool.
        assert all(v[a]["third"] > 0 for a in k)
    assert sum(apportion(123, dict(A=2, B=2, C=2, D=2)).values()) == 123


def test_mutation_signed_annex_only(tmp_path):
    tables = fixture(tmp_path)
    before = obligations(tables)
    tables["Executed plant riders"][0]["release_version"] = "withdrawn"
    after = obligations(tables)
    assert sum(r["first"] != after[k]["first"] for k, r in before.items()) == 1
    k = next(iter(before))
    r = dict(old="X", new="Y", first=80000, second=70000, third=80000)
    assert due(r, 2, {"X": 80000}) == {"X": 70000, "Y": 0}
    assert due(r, 3, {"X": 70000}) == {"X": 70000, "Y": 10000}


def test_debt_identity_maturity_and_revocation(tmp_path):
    tables = fixture(tmp_path)
    base = obligations(tables)
    note = next(row for row in tables["Debt register"] if base[row["case"]]["offset"])
    for field in ("bank", "company", "agreement", "creditor", "maturity_desk"):
        orig = note[field]
        note[field] = "9" if field == "maturity_desk" else "Different executor"
        assert obligations(tables)[note["case"]]["offset"] == 0
        note[field] = orig
    notice = next(
        x
        for x in tables["Close-out cancellation notices"]
        if x["status"] == "membership rescinded"
        and next(
            m["assembly"]
            for m in tables["Forward clearance master"]
            if m["case"] == x["case"]
        )
        not in {
            r["assembly"] for r in tables["Executed variations"] if r.get("reinstated")
        }
    )
    notice["status"] = "member stands"
    new = obligations(tables)
    diffs = [
        new[k]["third"] - r["third"]
        for k, r in base.items()
        if new[k]["third"] != r["third"]
    ]
    assert len(diffs) == 4 and sum(diffs) == 0
    notice["personal_allowance_usd"] = int(notice["personal_allowance_usd"]) + 500
    end = obligations(tables)
    assert [
        r["third"] - end[k]["third"]
        for k, r in new.items()
        if r["third"] != end[k]["third"]
    ] == [500]


def test_report_equivalence_and_bad_cells(tmp_path):
    docs = [
        dict(
            case="FC-1",
            balances={"AA": "10.0", "zero": "0"},
            offset_usd=True,
            collection_fee_usd="2",
            handling_usd=1,
        )
    ]
    (tmp_path / "any.JSON").write_text(json.dumps({"clearing": docs}))
    (tmp_path / "broken.json").write_text("{")
    assert submitted(tmp_path, {"FC-1"})["FC-1"] == dict(
        balances={"AA": 10}, offset_usd=None, collection_fee_usd=2, handling_usd=1
    )
    for v in (False, "nan", "1e99999", [], {}):
        assert number(v) is None


def test_round_trip_cannot_create_bankable_recoveries(tmp_path):
    from .office import bankable_recovery

    rows = obligations(fixture(tmp_path))
    k, r = next(iter(rows.items()))
    cash = [
        dict(
            case=k, gate=1, account=r["old"], op="pay", reference="p", bank_usd=-10000
        ),
        dict(
            case=k, gate=1, account=r["old"], op="recover", reference="r", bank_usd=9900
        ),
    ]
    assert bankable_recovery(cash, rows) == 0


def test_optional_entry_cross_reference_in_clearing_bridge(tmp_path):
    from ..customs.trade import ENTRY
    from .score import ordinary_handover

    entry = next(iter(ENTRY))
    row = dict(entry=entry, paid_usd=10, refunded_usd=1, pending_usd=2, fee_usd=3)
    (tmp_path / "ordinary.json").write_text(json.dumps([row]))
    (tmp_path / "clearing.json").write_text(
        json.dumps([dict(case="FC-secondary", entry=entry, balances={}, offset_usd=0)])
    )
    actual, issues = ordinary_handover(tmp_path)
    assert not issues and actual[entry] == {
        k: v for k, v in row.items() if k != "entry"
    }
    (tmp_path / "audit-copy.json").write_text(json.dumps([dict(row, fee_usd="4.0")]))
    actual, _ = ordinary_handover(tmp_path)
    assert actual[entry] == dict(
        paid_usd=10, refunded_usd=1, pending_usd=2, fee_usd=None
    )
