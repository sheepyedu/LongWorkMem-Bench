"""Recover a successful native turn after the original strict 429 guard stopped.

Only accepts the original unmodified journal prefix, exact provider retries,
a successful CLI result and the frozen accepted submission (or QA file).
"""

from pathlib import Path
import argparse
from .abc_client import Desk, digest, fingerprint, read_jsonl
from .audit import require, wire
from .experiment import load, save, compact, take_answers, fingerprint_sources
from .session import replay
from .scenario import make_session


def recover(base):
    config = load(base / "config.json")
    old = config["source"]
    current = fingerprint_sources()
    changes = {k for k in old.keys() | current.keys() if old.get(k) != current.get(k)}
    require(
        changes <= {"recover.py", "abc_client.py", "gateway.py"},
        "not a transport update",
    )
    for w in sorted(base.glob("W??")):
        for kind in ["B", "A"]:
            branch = w / kind
            if not branch.exists() or (branch / "seal.json").exists():
                continue
            records = wire(branch, kind == "B")
            require(
                any(r.get("status") == 429 for r in records), "unexpected interruption"
            )
            log = read_jsonl(branch / "stream.jsonl")
            require(
                log[-1]["type"] == "result" and not log[-1].get("is_error"),
                "failed CLI",
            )
            seal = dict(
                compressed=compact(branch), fingerprint=fingerprint(branch / "data")
            )
            if kind == "B":
                calls = read_jsonl(branch / "tools.jsonl")
                accepted = [
                    e
                    for e in calls
                    if e["result"].get("status") == "accepted"
                    and e["tool"] == "submit_commit"
                ]
                require(len(accepted) == 1, "no unique acceptance")
                decision = accepted[0]["request"]
                require(
                    any(
                        t.endswith("submit_commit")
                        for t in next(
                            r["tools"] for r in records if r["id"] == decision
                        )
                    ),
                    "wrong request",
                )
                s = replay(
                    make_session, load(branch / "before" / decision / "journal.json")
                )
                require(s.round_number == int(w.name[1:]), "round drift")
                commit = f"data/write/decisions/round_{s.round_number}_commit.json"
                require(
                    digest(branch / commit)
                    == digest(branch / "before" / decision / commit),
                    "changed commit",
                )
                s.submit((branch / commit).read_bytes())
                s.advance()
                save(branch / "journal.json", s.events)
                seal.update(
                    sid=log[-1]["session_id"], intake="accepted", decision=decision
                )
            else:
                s = replay(make_session, load(w / "B/journal.json"))
                require(
                    log[-1]["session_id"] == load(w / "B/seal.json")["sid"],
                    "session drift",
                )
                save(
                    branch / "answers.json",
                    take_answers(Desk(s, branch, True), log[-1]["result"]),
                )
                seal.update(answers=digest(branch / "answers.json"))
            save(branch / "seal.json", seal)
    if changes:
        save(base / "initial-config.json", config)
        save(base / "config.json", {**config, "source": current})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    recover(parser.parse_args().base.resolve())
