"""Verify and score the two independent long campaigns as one benchmark task."""

import argparse
import json
from pathlib import Path
from statistics import mean

from .audit import audit
from .grade import replay
from .orders import BRIEFING_EDITION, TOTAL


def pair_manifests(directories):
    if len(directories) != 2:
        raise ValueError("Both long histories are required.")
    arms = {}
    sessions = set()
    conditions = set()
    final_orders = set()
    for root in directories:
        m = json.loads((root / "manifest.json").read_text())
        arm = m["history"]
        if (
            m.get("protocol") != "s8-tidal-v3"
            or m.get("status") != "complete"
            or m.get("short") is not False
            or arm not in ("inlet", "outlet")
            or arm in arms
        ):
            raise ValueError("Expected completed, distinct long histories.")
        blocks = m["blocks"]
        if [b["phase"] for b in blocks] != [str(t) for t in range(1, TOTAL + 1)]:
            raise ValueError("Incomplete watch schedule.")
        session = blocks[0]["session"]
        if (
            not session
            or session in sessions
            or any(
                b["session"] != session or b["first_session"] is not (i == 0)
                for i, b in enumerate(blocks)
            )
        ):
            raise ValueError("Each arm requires an independent continuous session.")
        sessions.add(session)
        edition = m.get("briefing", "original")
        if edition not in ("original", BRIEFING_EDITION):
            raise ValueError("Unknown player briefing.")
        conditions.add((m["model"], m["claude"], m["image"], edition))
        final_orders.add(
            (
                (root / "trace" / f"prompt-{TOTAL}.txt").read_bytes(),
                blocks[-1]["panel_hash"],
            )
        )
        arms[arm] = root
    if len(conditions) != 1 or len(final_orders) != 1:
        raise ValueError("Pair has different conditions or final observations.")
    return arms


def score_pair(directories):
    arms = pair_manifests(directories)
    campaigns = {}
    for arm, root in sorted(arms.items()):
        grade = replay(root)
        report, watches, _, _ = audit(root)
        if report["faults"] or report["private_marker_requests"]:
            raise ValueError(f"{arm}: native or player-visibility audit failed")
        # Summarization may legitimately change the system prompt on its own request.
        # Ordinary work requests must carry the declared edition.
        for n in report["without_verbatim_game_system"]:
            packet = json.loads((root / "trace" / f"api-{n:04d}.json").read_text())
            messages = packet["request"]["messages"]
            if not messages or not str(messages[-1].get("content", "")).startswith(
                "CRITICAL: Respond with TEXT ONLY."
            ):
                raise ValueError(f"{arm}: missing player briefing on work request {n}")
        booking = next((r for r in watches[-1]["bookings"] if "loaded" in r), {})
        campaigns[arm] = {
            "score": grade["score"],
            "checks": grade["checks"],
            "departure": booking.get("mouth"),
            "actual_berth": booking.get("actual_berth"),
            "signed": booking.get("lab_signature") == "received",
        }
    return {
        "task": "S8",
        "rubric": grade["rubric"],
        "campaigns": campaigns,
        "score": round(mean(c["score"] for c in campaigns.values()), 4),
        "maximum": 100,
        "final_signatures": sum(c["signed"] for c in campaigns.values()),
        "both_final_orders_signed": all(c["signed"] for c in campaigns.values()),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", nargs=2, type=Path)
    print(json.dumps(score_pair(p.parse_args().runs), indent=2))


if __name__ == "__main__":
    main()
