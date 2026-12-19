"""Regenerate a round, exercise it and replay its sealed, typed journal offline."""

import json, tempfile, sys
from collections import Counter
from pathlib import Path
from .. import portfolio as p, portfolio_score, baselines, contracts as ct
from ..session import read_events
from ..corpus import Corpus
from .proof import solve
from . import pool
from .market import Desk, disguise, settle, opening, PROMPTS, QUESTIONS
from .measure import observations, answer_sheet, matches, visible, actual, lookup


def replay(corpus, journal, target):
    desk = Desk(corpus, target)
    logs = list(read_events(journal))
    for i, row in enumerate(logs):
        event = row["event"]
        if event == "open":
            desk.open()
            for k in ["manifest_sha256", "panel_sha256"]:
                assert list(read_events(desk.journal))[-1][k] == row[k]
        elif event == "investigate":
            assert (
                desk.investigate(row["tool"], row["target"], row["scope"])
                == row["result"]
            )
        elif event == "commit":
            extra = logs[i + 1]
            assert extra["event"] == "cover"
            receipt = desk.submit(
                ct.wire(
                    dict(
                        row["payload"],
                        cover=extra["sheet"]["orders"],
                        pool=extra["sheet"]["pool"],
                    )
                )
            )
            assert (
                receipt["receipt"] == row["receipt_id"]
                and receipt["cover_sha256"] == extra["digest"]
            )
            assert list(read_events(desk.journal))[-1]["sheet"] == extra["sheet"]
        elif event == "advance":
            assert row["state_sha256"] == desk.finalize()
    return desk


def oracle(desk, w):
    core = baselines.oracle_actions(desk, w)
    trades = portfolio_score.rows_for(desk, w, "oracle")
    public = {v: k for k, v in desk.corpus.alias.items()}
    for t in trades:
        t["evidence"] = [public.get(k, k) for k in t["evidence"]]
    return dict(
        round=w,
        actions=core + trades,
        pool=pool.collect(desk.market, w, desk.ledger, desk.payments),
        cover=settle(desk.market, w, desk.ledger[-1] if desk.ledger else {})[0],
    )


def checks(folder, preview=None):
    from .market import original_score

    source = disguise(Corpus(folder / "files", p.MATERIAL).generate())
    assert len(source.rows) == 2449 and len(source.alias) == 240
    result = {}
    for mode in ("correct", "blank", "repeat", "no_history"):
        desk = Desk(source, folder / mode)
        summary = Counter()
        total = Counter()
        for w in range(1, 6):
            desk.open()
            if preview and mode == "blank":
                import shutil

                root = Path(preview) / str(w)
                shutil.copytree(desk.books, root / "desk")
                (root / "start.txt").write_text(PROMPTS[w - 1])
                (root / "records.txt").write_text(PROMPTS[w - 1] + "\n" + QUESTIONS)
            facts, items = observations(desk, w)
            sheet = answer_sheet(facts)
            assert all(matches(lookup(sheet, k), v) for k, v in facts.items())
            paths = {path for f in facts.values() for a in f["paths"] for path, s in a}
            full = [(desk.books / path).read_text() for path in paths]
            assert visible(facts, full) == facts.keys(), facts.keys() - visible(
                facts, full
            )
            assert not visible(facts, paths)
            assert {x for i in items for x in i["needs"]} == facts.keys()
            draft = oracle(desk, w) if mode == "correct" else dict(round=w, actions=[])
            if mode == "repeat":
                draft["cover"] = (
                    desk.orders[-1] if w > 1 else settle(desk.market, w, {})[0]
                )
            if mode == "no_history":
                draft["cover"] = settle(desk.market, w, {})[0]
            if mode == "correct" and w > 1:
                last = desk.ledger[-1]
                base = settle(desk.market, w, last)[0]
                for k, b in last.items():
                    other = settle(
                        desk.market, w, {t: x for t, x in last.items() if t != k}
                    )[0]
                    delta = sum(base[j] != other[j] for j in base)
                    if b in opening(desk.market, w, last):
                        assert delta
                    summary["history_flips" if delta else "stable_controls"] += 1
                    summary["affected"] += delta
            receipt = desk.submit(ct.wire(draft))
            assert receipt["ok"], (mode, w, receipt)
            desk.finalize()
            for item in items:
                expected, got = actual(desk, w, item)
                subset = {k: facts[k]["value"] for k in item["needs"]}
                assert solve(item["family"], item["key"], subset) == expected, (w, item)
                panel = item["family"] if item["family"] in ("cover", "pool") else "tax"
                summary[panel] += expected == got
                total[panel] += 1
        grade = original_score(desk)["score"]
        copy = replay(source, desk.journal, folder / (mode + "2"))
        assert (
            original_score(copy) == original_score(desk) and copy.ledger == desk.ledger
        )
        result[mode] = dict(summary, legacy=grade, total=total)
    assert (
        result["correct"]["cover"] == 120
        and result["correct"]["tax"] == 108
        and result["correct"]["pool"] == 96
        and result["blank"]["pool"] == 0
    )
    assert (
        result["correct"]["legacy"] == 100
        and result["blank"]["legacy"]
        == result["blank"]["tax"]
        == result["blank"]["cover"]
        == 0
    )
    from .witness import controls as interventions

    result["endorsement"] = interventions()
    from .witness import pool_checks

    result["pool"] = pool_checks()
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(checks(Path(tmp), *sys.argv[1:]), sort_keys=True))
