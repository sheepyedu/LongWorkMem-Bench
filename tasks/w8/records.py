"""Frozen transactions, signatures and ordinary principal."""

from collections import defaultdict
from decimal import Decimal
import hashlib, json, re
from .cases import money
from .ledger import encoded


def read(path):
    return json.loads(path.read_bytes())


def balances(posts):
    funds = defaultdict(lambda: money(0))
    for row in posts:
        if row["kind"] in ("entry", "refund", "shortfall", "tender"):
            funds[row["entity"]] += Decimal(row["cents"]) / 100
    return funds


def verify(run):
    meta = read(run / "manifest.json")
    if meta["status"] != "complete" or [x["shift"] for x in meta["turns"]] != list(
        range(1, 15)
    ):
        raise ValueError("Incomplete W8 session; no full score")
    prev = []
    oldposts = []
    for t in meta["turns"]:
        snap = run / "snapshots" / f"{t['shift']:02}"
        actions = read(snap / "transactions.json")
        posts = read(snap / "postings.json")
        if (
            actions[: len(prev)] != prev
            or posts[: len(oldposts)] != oldposts
            or hashlib.sha256(encoded([actions, posts]).encode()).hexdigest()
            != t["actions"]
        ):
            raise ValueError(
                f"Frozen transaction evidence mismatch in shift {t['shift']}"
            )
        prev, oldposts = actions, posts
        actual = set()
        for p in (snap / "out").rglob("*"):
            if not p.is_file():
                continue
            rel = str(p.relative_to(snap / "out"))
            actual.add(rel)
            with p.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            if t["outputs"].get(rel) != digest:
                raise ValueError("Frozen delivery changed: " + rel)
        if actual != {
            k for k, v in t["outputs"].items() if re.fullmatch("[0-9a-f]{64}", v)
        }:
            raise ValueError("Missing frozen output")
    return prev, oldposts
