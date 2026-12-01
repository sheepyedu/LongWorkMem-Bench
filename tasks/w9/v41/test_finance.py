import json
from ..v4.score import number, submitted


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
