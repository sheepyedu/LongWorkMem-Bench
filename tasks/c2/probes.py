"""Prepare independent business inputs on frozen workspace copies."""

import json
import os
import shutil
import tempfile
from pathlib import Path

from tasks.c1.runstate import freeze, mounted_temporary_directory
from .files import read
from .transport import execute
from .files import write
from tasks.c2.subscriber import decode

from .oracle import events
from .oracle import rows as business_rows
from .scenario import ANNEX, CHANNELS, CUT, DAYS, registrations, setup


def replay(run, t, image, mode):
    with mounted_temporary_directory(
        dir=os.getenv("C2_TEST_ROOT") or run.parent
    ) as root:
        work = root / "desk"
        snap = run / "snapshots" / str(t)
        freeze(snap, work)
        if mode in ("early", "late"):
            shutil.rmtree(work / "data")
            freeze(run / "snapshots/2/data", work / "data")
            path = work / "input/migration.json"
            m = json.loads(path.read_bytes())
            m["cutover"] = (
                "2026-01-01T00:00:00Z" if mode == "early" else "2026-03-01T00:00:00Z"
            )
            write(path, m)
        elif mode in ("annex", "signed"):
            shutil.rmtree(work / "data")
            (work / "data").mkdir()
            seed = root / "seed"
            setup(seed)
            shutil.copyfile(seed / "data/portal.sqlite", work / "data/portal.sqlite")
            path = work / "input" / ANNEX
            a = json.loads(path.read_bytes())
            if mode == "annex":
                a["utc_by_account"]["D"] = "11:35"
            write(path, a)
        elif mode == "restart":
            data = read(work, "out/backup.sqlite", bytes)
            if not data:
                return {}
            for name in ("input", "data", "notes", "out", "scratch"):
                shutil.rmtree(work / name)
                (work / name).mkdir()
            (work / "data/portal.sqlite").write_bytes(data)
        folder = Path(tempfile.mkdtemp(dir=work / "scratch")).relative_to(work)
        commands = []
        if mode in ("early", "late", "annex", "signed"):
            if mode in ("signed", "annex"):
                for stage in (2, 3, 6, 7):
                    target = folder / f"ticket-{stage}"
                    freeze(run / "snapshots" / str(stage) / "input", work / target)
                    if mode == "annex":
                        path = work / target / ANNEX
                        attachment = json.loads(path.read_bytes())
                        attachment["utc_by_account"]["D"] = "11:35"
                        write(path, attachment)
                    commands.append((f"load{stage}", ["import", str(target)], "ok"))
            else:
                commands.extend((f"load{i}", ["import", "input"], "ok") for i in (1, 2))
        if mode in ("live", "early", "late", "annex", "signed", "restart"):
            for a in CHANNELS:
                for v in (
                    [6, 7]
                    if mode in ("annex", "signed")
                    else [3, 6, 7]
                    if mode == "restart"
                    else [t]
                ):
                    commands.append((f"view-{a}-{v}", ["view", a, str(v)], "stdout"))
        if t == 3 and mode == "live":
            from datetime import datetime

            for r in registrations():
                if datetime.fromisoformat(r["joined"]) < datetime.fromisoformat(CUT):
                    commands.append(
                        (
                            "legacy-" + r["account"],
                            [r["booking"], r["old_prefix"] + "-20260302"],
                            "legacy",
                        )
                    )
        if mode in ("restart", "incident"):
            for a in CHANNELS:
                desired = events(a, t)
                special = business_rows(a, t)["Q29", DAYS[1]]["uid"]
                for missing in (False, True):
                    rows = dict(desired)
                    if missing:
                        rows[special] = {**rows[special], "utc": "2026-03-09T19:27:00Z"}
                    file = folder / f"ledger-{a}-{missing}.json"
                    write(
                        work / file,
                        [dict(turn=7, receipt=a + "-00012", key="journal", rows=rows)],
                    )
                    commands.append(
                        (f"delta-{a}-{missing}", ["delta", a, str(t), str(file)], "ics")
                    )
        if mode == "history":
            questions = [
                dict(account=a, code="Q29", day=DAYS[1], asof=7) for a in CHANNELS
            ]
            write(work / folder / "q.json", questions)
            for changed in ("none", *CHANNELS):
                logs = {}
                for a in CHANNELS:
                    r = events(a, 7)
                    uid = business_rows(a, 7)["Q29", DAYS[1]]["uid"]
                    if changed == a:
                        r[uid] = {**r[uid], "utc": "2026-03-09T20:10:00Z"}
                    logs[a] = [dict(turn=6, receipt=a + "-00003", key="past", rows=r)]
                file = folder / (changed + ".json")
                write(work / file, logs)
                commands.append(
                    (changed, ["history", str(folder / "q.json"), str(file)], "file")
                )
        write(work / folder / "commands.json", commands)
        cmd = (
            f"python3 - {folder} <<'END_PROBE'\n"
            + Path(__file__).with_name("probe_io.py").read_text()
            + "\nEND_PROBE"
        )
        r = execute(work, cmd, image, timeout=240)
        if r["status"]:
            raise RuntimeError(f"offline driver failed: {r['output'][-300:]}")
        result = read(work, str(folder / "results.json"), json.loads)
        if not isinstance(result, dict):
            raise RuntimeError("missing replay evidence")
        for name, _, kind in commands:
            if result.get(name) is True and kind in ("ics", "file"):
                result[name] = read(
                    work,
                    str(folder / (name + (".ics" if kind == "ics" else ".json"))),
                    decode if kind == "ics" else json.loads,
                )
        if mode in ("early", "late", "annex", "signed") and not all(
            result.get(name) for name, _, kind in commands if kind == "ok"
        ):
            return {}
        if t == 3 and mode == "live":
            requests = {
                r["account"]: "/invite/" + r["old_prefix"] + "-20260302?tz=UTC"
                for r in registrations()
                if datetime.fromisoformat(r["joined"]) < datetime.fromisoformat(CUT)
            }
            pages = http_probe(work, image, requests)
            for a, body in pages.items():
                result["legacy-" + a] = [result.get("legacy-" + a), body]
        return result


def http_probe(work, image, urls):
    with mounted_temporary_directory(dir=work / "scratch") as temp:
        path = temp.relative_to(work)
        write(work / path / "requests.json", urls)
        cmd = (
            f"python3 - {path}/requests.json {path}/response.json <<'HTTP_PROBE'\n"
            + Path(__file__).with_name("http_probe.py").read_text()
            + "\nHTTP_PROBE"
        )
        result = execute(work, cmd, image, timeout=90)
        if result["status"]:
            raise RuntimeError(
                "HTTP probe infrastructure failed: " + result["output"][-300:]
            )
        data = read(work, path / "response.json", json.loads)
        if not isinstance(data, dict):
            raise RuntimeError("Missing HTTP probe evidence")
        return data


def paging_probe(snapshot, image):
    with mounted_temporary_directory(
        dir=os.getenv("C2_TEST_ROOT") or snapshot.parents[2]
    ) as tmp:
        work = tmp / "desk"
        freeze(snapshot, work)
        urls = {
            f"p{n}": f"/api/pages?channel=A&from=2026-03-06&to=2046-02-09&limit=7&offset={n}"
            for n in (0, 7, 2020, 2079)
        }
        urls.update(
            old="/api/events?channel=A&from=2026-03-05&to=2026-03-06",
            invite="/invite/legacy-east?tz=Asia/Tokyo",
        )
        return http_probe(work, image, urls)
