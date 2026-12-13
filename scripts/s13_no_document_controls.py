"""Run no-document players and their duplicate filings on the frozen S13 market."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from tasks.s13.assessment import assess
from tasks.s13.controls import Policy, retarget
from tasks.s13.desk import Desk
from tasks.s13.native_run import verify_release
from tasks.s13.process_checkpoints import scorecard
from tasks.s13.vault import View

VAULT_SHA = "ffa00a0f5fb13894fe5a6fa9262aeb6305d3fa5f1e2088a5bd32548293570597"
POLICIES = ("momentum", "equal_weight", "hedged")


def hedged(symbols, panel):
    if panel["window"] != 1:
        return []
    targets = dict.fromkeys(symbols, 0.80 / len(symbols))
    targets["ETF-MKT"] = -0.15
    return retarget({}, targets, panel)


def submit(desk, window, orders, repeat):
    args = dict(op="submit_orders", window=window, orders=orders)
    result = desk.dispatch("portfolio_and_trade", args)
    if result.get("filed") != window:
        raise ValueError(f"Rejected filing in window {window}")
    if repeat and desk.dispatch("portfolio_and_trade", args) != result:
        raise ValueError("Duplicate acknowledgement changed")


def run(root, name, repeat, calibration):
    vault = root / "market_vault.sqlite"
    db = View.open(vault, 0).db
    calls = Counter()
    try:
        desk = Desk(db, json.loads((root / "catalysts.json").read_text()))
        equities = [s for s in desk.symbols if s.startswith("EQ")]
        policy = None if name == "hedged" else Policy(name, equities)

        def quote(tool, args):
            if tool != "market_quote":
                raise ValueError("Unexpected access outside price history")
            calls[tool] += 1
            return desk.dispatch(tool, args)

        for window in range(1, 91):
            panel = desk.panel()
            orders = (
                hedged(equities, panel)
                if policy is None
                else policy.decisions(quote, panel)
            )
            submit(desk, window, orders, repeat)
        if desk.index != 90 or len(desk.book.daily) != 252:
            raise ValueError("Incomplete settlement")
        book = desk.book
    finally:
        db.close()
    annual = assess(vault, root, book, calibration["anchors"])
    quarterly = scorecard(annual, book.daily)
    ledger = json.dumps({"daily": book.daily, "fills": book.ledger})
    return dict(
        ledger_sha256=hashlib.sha256(ledger.encode()).hexdigest(),
        quote_calls=calls["market_quote"],
        annual=annual["score"],
        score=quarterly["score"],
        version=quarterly["version"],
        hedge_days=sum(r["positions"].get("ETF-MKT", 0) < 0 for r in book.daily),
    )


def replay(root, campaign, expected, calibration):
    vault = root / "market_vault.sqlite"
    db = View.open(vault, 0).db
    try:
        desk = Desk(db, json.loads((root / "catalysts.json").read_text()))
        rows = (campaign / "actions.jsonl").read_text().splitlines()
        if len(rows) != 90 or expected["market"] != VAULT_SHA:
            raise ValueError("Wrong campaign or market")
        for window, line in enumerate(rows, 1):
            row = json.loads(line)
            if (row["window"], row["opening_session"], row["opening_nav"]) != (
                window,
                desk.day,
                desk.status()["nav"],
            ):
                raise ValueError(f"Opening account mismatch at {window}")
            submit(desk, window, row["submitted"], False)
            if (row["settled_through"], row["closing_nav"], row["market_ledger"]) != (
                desk.day,
                desk.status()["nav"],
                desk.recent,
            ):
                raise ValueError(f"Settlement mismatch at {window}")
        annual = assess(vault, root, desk.book, calibration["anchors"])
        quarterly = scorecard(annual, desk.book.daily)
        if quarterly["score"] != expected["score"]["score"]:
            raise ValueError("Changed campaign score")
        return dict(
            windows=desk.index, days=len(desk.book.daily), score=quarterly["score"]
        )
    finally:
        db.close()


def compare(root):
    _, calibration = verify_release(root)
    sha = calibration["vault_sha256"]
    if sha != VAULT_SHA:
        raise ValueError("Wrong market")
    rollout = Path(__file__).resolve().parents[1] / "rollout/s13"
    official = json.loads((rollout / "quarterly-scores.json").read_text())
    campaigns = {
        name: replay(root, rollout / name, expected, calibration)
        for name, expected in official.items()
    }
    data = {}
    for name in POLICIES:
        baseline = run(root, name, False, calibration)
        repeated = run(root, name, True, calibration)
        if baseline != repeated:
            raise ValueError(f"Equivalent orders diverged under {name}")
        if name in ("equal_weight", "momentum") and (
            baseline["ledger_sha256"] != calibration["ledger_sha256"][name]
        ):
            raise ValueError(
                f"Archived ledger mismatch for {name}. Use Python 3.12 with the frozen release."
            )
        data[name] = dict(
            **baseline,
            duplicate_filings=90,
            score_delta=repeated["score"] - baseline["score"],
            archived_digest_match=(
                (baseline["ledger_sha256"] == calibration["ledger_sha256"][name])
                if name in calibration["ledger_sha256"]
                else None
            ),
        )
    return dict(vault_sha256=sha, controls=data, campaigns=campaigns)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("market", type=Path)
    print(json.dumps(compare(parser.parse_args().market), indent=2))
