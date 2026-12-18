"""Two isolated native forks at opening. Only the duty ledger rolls forward."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from ..common import digest, encode, read_json, write_atomic
from ..v4.run import advance, answer, call, fingerprint, fresh, parse
from .desk import WINDOWS, ask, compile_shift, old, project, require
from .office import Office, counter
from .clearing import money


def record(history, points, post):
    out = advance(history, points, post)
    for k in out.keys() - history.keys():
        item = post.get(k)
        out[k]["settlement"] = (
            money(item.get("settlement")) if isinstance(item, dict) else None
        )
    return out


def orders(home, w, reply, base):
    f = home / f"orders_{w}.json"
    before = base / f.name
    if (
        f.is_file()
        and not f.is_symlink()
        and (
            before.is_symlink()
            or not before.is_file()
            or f.read_bytes() != before.read_bytes()
        )
    ):
        return parse(f.read_text(errors="replace")), "file"
    return parse(reply), "reply"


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
