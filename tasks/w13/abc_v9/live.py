# ruff: noqa: E402
"""Single-turn replay of archived evidence. Each arm is opened exactly once."""

import ds1017

boundary = ds1017.pin()
import os
import sys
import subprocess
import json
from pathlib import Path
from .worlds import read, write, OUT, ARMS, sha, prompt
from wallguard.abc_client import Desk, Capture, launch, digest, UPSTREAM
from wallguard.experiment import compact, inputs
from wallguard.audit import wire, require
from abc_v7.intervene import NoTools
from abc_v7.desk import session


class Single(Capture):
    def prepare(self, request):
        require(
            not request.get("tools") and len(request["messages"]) == 1,
            "no tools or followup",
        )
        require(not list(self.path.glob("*.response")), "already answered")
        return request


def config(base, exe, ds):
    checks = [json.loads(q) for q in (base / "boundary.jsonl").read_text().splitlines()]
    require(
        [(x["usage"], len(x["boundaries"])) for x in checks]
        == [(271999, 0), (272000, 1)],
        "compaction",
    )
    require(
        UPSTREAM.model == ds1017.DEPLOYMENT
        and boundary.ENV["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] == "340000"
        and boundary.ENV["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"] == "85",
        "deployment",
    )
    require(
        digest(exe)
        == "4e4eea994ca6eb684ac161b897e1871aa286d900b57cd7a0a813c96cdc394fb9"
        and subprocess.check_output([exe, "--version"]).startswith(b"2.1.347 "),
        "347",
    )
    plan = []
    for j, d in enumerate(ds):
        require(
            len(prompt(d, "restore").encode()) == len(prompt(d, "neutral").encode()),
            "padding",
        )
        for arm in ARMS[j % 5 :] + ARMS[: j % 5]:
            plan.append(dict(group=j, arm=arm, text=sha(prompt(d, arm))))
    return dict(
        order=plan,
        binary=digest(exe),
        client="2.1.347",
        model=UPSTREAM.model,
        threshold=[[q["usage"], len(q["boundaries"])] for q in checks],
        files={
            p.name: digest(p)
            for p in (
                OUT / "protocol.md",
                OUT / "cases.json",
                Path(__file__),
                Path(__file__).with_name("worlds.py"),
                Path(__file__).with_name("outcomes.py"),
            )
        },
    )


def verify(path, text):
    rec = wire(path)
    (entry,) = [r for r in rec if "input" in r]
    req = inputs(path, entry["id"])
    require(
        not compact(path)
        and not entry["tools"]
        and not req.get("tools")
        and not (path / "tools.jsonl").exists(),
        "tool or compaction",
    )
    (msg,) = req["messages"]
    require(
        msg["role"] == "user" and msg["content"][-1]["text"] == text, "changed input"
    )
    stream = [json.loads(s) for s in (path / "stream.jsonl").read_text().splitlines()]
    require(
        stream[-1]["type"] == "result" and not stream[-1].get("is_error"), "bad answer"
    )
    return dict(wire=rec, reply=stream[-1]["result"], valid=True)


def main():
    base, exe = map(Path, sys.argv[1:3])
    ds = read(OUT / "cases.json")
    plan = config(base, exe, ds)
    if sys.argv[3] == "freeze":
        require(not (OUT / "plan.json").exists(), "already frozen")
        write(OUT / "plan.json", plan)
        return
    require(plan == read(OUT / "plan.json"), "plan drift")
    for e in plan["order"]:
        tag = str(e["group"]) + "-" + e["arm"]
        path = base / "live" / tag
        text = prompt(ds[e["group"]], e["arm"])
        if path.exists():
            require((path / "result.json").exists(), "unsealed, do not retry")
            continue
        path.mkdir(parents=True)
        for p in ["data/home", "data/write", "cli", "view"]:
            (path / p).mkdir(parents=True)
        desk = Desk(session(), path, qa=True)
        desk.view = path / "view"
        gate = Single(os.environ["DEEPSEEK_API_KEY"], path, desk)
        try:
            launch(NoTools(exe), gate, desk, path / "cli", path, text, None)
            res = verify(path, text)
        except Exception as err:
            (path / "failure.txt").write_text(str(err))
            res = dict(valid=False, error=type(err).__name__)
            write(path / "result.json", res)
            print(tag, res, flush=True)
            break
        write(path / "result.json", res)
        print(tag, res["wire"][-1]["input"], flush=True)


if __name__ == "__main__":
    main()
