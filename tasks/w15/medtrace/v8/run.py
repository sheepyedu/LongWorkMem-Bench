"""Two isolated native forks at opening. Only the duty ledger rolls forward."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..common import digest, encode, read_json, write_atomic
from ..v4.run import call, fingerprint, fresh
from ..v5.office import Office, counter
from ..v7.run import answer, orders, record
from ..v7.run import normalize as normalize
from .desk import WINDOWS, ask, compile_shift, old, project, require


def sequence(root):
    index = old.v1.load()
    src = old.archive(index)
    office = Office(index)
    history = {}
    for t, w in enumerate(WINDOWS, 1):
        stage = root / w
        seal = stage / "sealed.json"
        tree, files, qa = compile_shift(index, src, history, t)
        pts = [p for p in tree["points"] if p["round"] == w]
        key = digest(encode([tree, qa]))
        if seal.exists():
            frozen = read_json(seal)
            require(key == frozen["contract"], "frozen contract")
            err = office.advance(t, frozen["posted"], frozen["queries"])
            history = record(history, pts, frozen["posted"])
            require(
                err == frozen["errors"] and history == frozen["history"],
                "frozen ledger",
            )
            continue
        base = root / WINDOWS[t - 2] / "B/home" if t > 1 else root / "initial"
        if t == 1 and not base.exists():
            fresh(base)
        desk = stage / "desk"
        lock = stage / "start.json"
        if not lock.exists():
            require(not stage.exists(), "unsealed desk")
            context = project(tree, files, w, office, desk)
            write_atomic(
                lock,
                encode(dict(opening=fingerprint(base), desk=context, contract=key)),
            )
        before = read_json(lock)
        require(
            before
            == dict(opening=fingerprint(base), desk=fingerprint(desk), contract=key),
            "opening drift",
        )

        def work(k):
            def terminal(tmp):
                return counter(tmp, office, t, stage / k / "queries.json")

            return call(
                stage / k,
                base,
                desk,
                ask(w, k),
                branch=k == "B",
                continued=t > 1,
                service=terminal,
            )

        with ThreadPoolExecutor(max_workers=2) as workers:
            b, a = workers.map(work, ["B", "A"])
        require(
            before["desk"] == fingerprint(desk)
            and a["opening"] == b["opening"] == before["opening"] == fingerprint(base),
            "state drift",
        )
        from ..v7.checkpoint import pack

        pack(stage / "B/snap")
        post, source = orders(stage / "B/home", w, b["result"], base)
        answers = answer(stage / "A", a)
        queries = read_json(stage / "B/queries.json")
        errors = office.advance(t, post, queries)
        history = record(history, pts, post)
        write_atomic(
            seal,
            encode(
                dict(
                    **before,
                    history=history,
                    posted=post,
                    source=source,
                    answers=answers,
                    queries=queries,
                    errors=errors,
                    closed={"A": a["home"], "B": b["home"]},
                )
            ),
        )
        print(
            w, "sealed", len(pts), len(answers), len(post), source, errors, flush=True
        )
    write_atomic(root / "office.json", encode(office.scores()))


if __name__ == "__main__":
    sequence(Path(sys.argv[1]).resolve())
