"""Business authority, release admission, and interruption recovery."""

import json
from pathlib import Path
import sqlite3

import pytest

from .. import flow
from ..clearing import bank
from . import edition
from .accept import validate_acceptance
from .book import verify_standing_advances
from .custody import verify_signed_posting


def test_bank_uses_the_dated_amount_and_original_payee():
    tables = {
        "Courier verification docket": {
            "A": {"standing_advance_usd": "915"},
            "B": {"standing_advance_usd": "1406"},
            "C": {"standing_advance_usd": "0"},
        },
        "Historical payment advices": {
            case: {"historical_payee": "payee-" + case} for case in ("A", "B", "C")
        },
    }
    records = {
        case: dict(
            old=tables["Historical payment advices"][case]["historical_payee"],
            proof=row,
        )
        for case, row in tables["Courier verification docket"].items()
    }
    with sqlite3.connect(":memory:") as conn:
        conn.executescript(
            "create table clearing(seq integer primary key, reference text unique, body text);"
            "create table postings(reference text unique, body text, response text)"
        )
        events = []
        bank.auto_advances(conn, events, records)
        assert [
            json.loads(r[0])["usd"]
            for r in conn.execute("select body from postings order by rowid")
        ] == [-915, -1406]
    verify_standing_advances(events, tables)
    for e in events:
        verify_signed_posting(e)
    for changes in (
        dict(amount=914),
        dict(account="payee-B"),
        dict(desk=3),
        dict(offset=1),
    ):
        with pytest.raises(ValueError):
            verify_standing_advances([dict(events[0], **changes), events[1]], tables)
    for incomplete in (events[:1], [*events, events[0]]):
        with pytest.raises(ValueError):
            verify_standing_advances(incomplete, tables)


@pytest.mark.parametrize(
    "kind",
    [
        "assess",
        "recover",
        "pay",
        "bond",
        "escrow",
        "release",
        "notify_surety",
        "collect_cash",
        "cancel",
        "setoff",
        "amount held",
    ],
)
def test_customer_postings_require_the_instruction(kind):
    with pytest.raises(ValueError, match="signed instruction"):
        verify_signed_posting(dict(op=kind, reference="customer", bank_usd=0))


def test_live_preflight_requires_the_full_reviewed_control_results(
    tmp_path, monkeypatch
):
    from . import claude

    reviewed = Path(__file__).resolve().parents[3] / "rollout/w9/acceptance.json"
    good = dict(
        json.loads(reviewed.read_text()),
        source="local-sources",
        image="local-image",
        regression_exit_code=0,
    )
    validate_acceptance(good, "local-sources", "local-image")
    monkeypatch.setattr(edition, "fingerprint", lambda: "local-sources")
    monkeypatch.setattr(claude, "image_id", lambda: "local-image")
    policies = good["policies"]
    wrong_cash = dict(policies["all_cash"]["metrics"], bridge_advance_usd=0)
    for edit in (
        dict(passed="yes"),
        dict(source="other"),
        dict(image="other"),
        dict(regression_exit_code=False),
        dict(regression_exit_code=1),
        dict(isolated_docker_desks_verified=8),
        dict(policies={name: p for name, p in policies.items() if name != "blank"}),
        dict(
            policies=dict(
                policies, all_cash=dict(policies["all_cash"], metrics=wrong_cash)
            )
        ),
    ):
        p = tmp_path / "receipt.json"
        p.write_text(json.dumps(dict(good, **edit)))
        with pytest.raises(ValueError):
            claude.execute(tmp_path / "run", p, None)
        assert not (tmp_path / "run").exists()


def test_releases_and_all_three_books_recover_at_the_same_cut(tmp_path, monkeypatch):
    run = tmp_path / "run"
    edition.init(run)

    def state():
        with sqlite3.connect(run / "desk.sqlite") as c:
            return tuple(c.execute("select turn from clock").fetchone()) + tuple(
                c.execute("select count(*) from " + name).fetchone()[0]
                for name in ("postings", "trade", "clearing")
            )

    original = flow.save

    def fail_on(name):
        def save(path, data):
            if path.name == name:
                raise OSError("storage unavailable")
            original(path, data)

        return save

    before = state()
    with monkeypatch.context() as m:
        m.setattr(flow, "save", fail_on("01.json"))
        with pytest.raises(OSError):
            edition.advance(run, 1)
    assert state() == before and not (run / "releases/01.json").exists()
    for t in (1, 2):
        edition.advance(run, t)
        edition.seal(run, t)
    edition.advance(run, 3)
    before = state()
    (run / "work/out/statement.txt").write_text("closing balance")
    with monkeypatch.context() as m:
        m.setattr(flow, "save", fail_on("clearing.json"))
        with pytest.raises(OSError):
            edition.seal(run, 3)
    snap = run / "snapshots/03"
    assert state() == before and not snap.exists()

    # SQLite rolls back an interrupted COMMIT even if the directory rename finished.
    rename = Path.rename

    def interrupt_after_publish(path, target):
        result = rename(path, target)
        if target == snap:
            raise OSError("clock commit interrupted")
        return result

    with monkeypatch.context() as m:
        m.setattr(Path, "rename", interrupt_after_publish)
        with pytest.raises(OSError):
            edition.seal(run, 3)
    assert state() == before and snap.is_dir()
    evidence = json.loads((snap / "freeze.json").read_text())
    assert set(evidence["files"]) == {
        "actions.json",
        "trade.json",
        "clearing.json",
        "out/statement.txt",
    }
    original_out = (snap / "out/statement.txt").read_bytes()
    (run / "work/out/statement.txt").write_text("different")
    with pytest.raises(ValueError, match="differs"):
        edition.seal(run, 3)
    assert (
        state() == before and (snap / "out/statement.txt").read_bytes() == original_out
    )
    (run / "work/out/statement.txt").write_bytes(original_out)
    edition.seal(run, 3)
    counts = state()
    assert counts[0] == -3
    for index, name in enumerate(("actions", "trade", "clearing"), 1):
        assert len(json.loads((snap / (name + ".json")).read_text())) == counts[index]
    assert flow.snapshot_files(snap) == evidence["files"]
