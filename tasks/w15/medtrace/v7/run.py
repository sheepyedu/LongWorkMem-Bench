"""Two isolated native forks at opening. Only the duty ledger rolls forward."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from ..common import digest, encode, read_json, write_atomic
from ..v4.run import advance, answer as raw_answer, call, fingerprint, fresh, parse
from .desk import WINDOWS, ask, compile_shift, old, project, require
from ..v5.office import Office, counter
from ..v5.clearing import money
from .network import dispatch, TEAMS


def answer(folder, result):
    data = raw_answer(folder, result)
    for k in ("answers", "facts", "worksheet", "records"):
        if isinstance(data.get(k), dict) and set(data) <= {k, "extension"}:
            return {
                **data[k],
                **({"extension": data["extension"]} if "extension" in data else {}),
            }
    return data


def base_record(history, points, post):
    out = advance(history, points, post)
    for k in out.keys() - history.keys():
        item = post.get(k)
        out[k]["settlement"] = (
            money(item.get("settlement")) if isinstance(item, dict) else None
        )
    return out


def record(history, points, post):
    from ..v5.office import close

    out = base_record(history, points, post)
    t = int(points[0]["round"][1:])
    if t <= 5:
        accepted = {
            a["lot_id"]: a["tier"] for a in close(post, t)[0]["lot_dispositions"]
        }
        for p in points:
            if p["object"].startswith("LOT-"):
                out[p["object"]] = {"action": accepted.get(p["object"])}
    booked = dispatch(points[0].get("queue", {}), post)
    for p in points:
        k = p["object"]
        if k.startswith("RCN-"):
            item = post.get(k)
            data = item if isinstance(item, dict) else {}
            out[k]["care"] = (
                data.get("care") if data.get("care") in ("sealed", "regular") else None
            )
            out[k]["booked"] = booked.get(k)
            out[k]["crew"] = "wait" if data.get("crew") == "wait" else booked.get(k)
            out[k]["bond"] = money(item.get("bond")) if isinstance(item, dict) else None
    return out


def normalize(raw):
    import re

    data = parse(raw)
    for key, item in data.items():
        if key == "office" or not isinstance(item, dict):
            continue
        if (
            key.startswith("EDR-")
            and isinstance(item.get("reopen"), list)
            and all(type(x) is str for x in item["reopen"])
        ):
            item["reopen"] = sorted({x.strip().casefold() for x in item["reopen"]})
        for k, v in item.items():
            if k.removeprefix("correct_") in ("route", "lot", "case_id") and isinstance(
                v, str
            ):
                item[k] = v.strip().upper()
            if k.removeprefix("correct_") == "action" and isinstance(v, str):
                item[k] = v.strip().casefold()
            if k.removeprefix("correct_") in ("crew", "care") and isinstance(v, str):
                item[k] = next(
                    (
                        x
                        for x in TEAMS + ["wait", "regular", "sealed"]
                        if x.casefold() == v.strip().casefold()
                    ),
                    v,
                )
            if (
                k.removeprefix("correct_")
                in (
                    "settlement",
                    "bond",
                    "recover_units",
                    "monitor_units",
                    "deliver_units",
                )
                and isinstance(v, str)
                and re.fullmatch(r"[+-]?[0-9]{1,11}", v.strip())
            ):
                item[k] = int(v)
    return data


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
        return normalize(f.read_text(errors="replace")), "file"
    return normalize(reply), "reply"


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
        from .checkpoint import pack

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
