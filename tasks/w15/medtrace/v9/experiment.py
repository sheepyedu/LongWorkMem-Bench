"""Use native compact as the treatment and replay audited messages through the same CC gateway."""

import random
import sys
from pathlib import Path

from ..abc.native import MODEL, turn
from ..abc.preflight import tokens
from ..abc.release import clean
from ..abc.run import fresh, request
from ..common import encode, read_json, write_atomic
from .worlds import TEAMS, compile_shift, old, present, receipt, trials

ARMS = ["intact", "compact", "reread", "placebo", "swap"]
ACK = "These documents have already been recorded by another department. No tools are available. Do not copy, process or summarize the records. Reply exactly OK.\n\n"
END = "End of intake. Reply OK only."


def intake(case, side):
    rng = random.Random("close" + str(case["seed"]))
    cards = []
    for x in range(32):
        record = [*rng.sample(TEAMS, 9), *["unfilled"] * 3]
        rng.shuffle(record)
        cards.append(
            receipt(
                dict(branch="Depot " + str(5000 + x), shift=case["card"]["shift"]),
                record,
            )
        )
    assert all(case["card"]["branch"] not in s for s in cards)
    cards.insert(13, receipt(case["card"], case["worlds"][side]["booked"]))
    return ACK + "\n\n".join(cards)


def archive():
    index = old.v1.load()
    _, files, _ = compile_shift(index, old.archive(index), {}, 11)
    pages = [
        name + "\n" + body
        for name, body, t in sorted(files.values())
        if t <= 5
        and len(body) > 1600
        and name.split("/")[0]
        in {
            "clinical_maude",
            "erp_and_dhr",
            "lab_and_coa",
            "comms_and_reg",
            "shopfloor_logs",
        }
        and "Depot " not in body
    ]
    return clean(("\n\n".join(pages)).encode()).decode()


def material(case, side):
    card = case["card"]
    a, b = [receipt(card, case["worlds"][i]["booked"]) for i in (side, 1 - side)]
    # A complete response from another branch; no team list copied from the target.
    people = ["unfilled"] * 2 + random.Random(case["seed"] + side).sample(TEAMS, 10)
    neutral = receipt(dict(card, branch="Depot 9900"), people)
    if len(neutral) > len(a):
        neutral = receipt(dict(card, branch="Depot 9900"), TEAMS)
    neutral = neutral.ljust(len(a))
    assert len(neutral.encode()) == len(a.encode()) and a != b
    return dict(reread=a, placebo=neutral, swap=b)


def question(case, side, arm):
    board = present(case["card"])
    if arm in ("intact", "compact"):
        return board
    return (
        "Copy returned by records before posting.\n"
        + material(case, side)[arm]
        + "\n\n"
        + board
    )


def leaf(home, desk, out, msg, resume=False, replay=None):
    if out.exists():
        raise RuntimeError("Attempt exists, no resampling")
    result, audit, comp = turn(
        home, desk, out, msg, resume=resume, no_tools=True, replay=replay
    )
    for a in audit:
        assert not a["tools"] and not request(out, a).get("tools")
    write_atomic(out / "response.json", encode(result))
    return result, audit, comp


def prepare(path, case, side, docs, desk):
    root = path / "prefix"
    home = root / "home"
    fresh(home)
    offset = 0
    used = 0
    ratio = 3.1
    for step in range(17):
        if step == 0:
            msg = intake(case, side)
        elif used >= 272000:
            msg = END
        elif 270000 <= used:
            msg = ACK + " recorded" * (273500 - used)
        else:
            n = min(180000, int(max(1600, (273000 - used) * ratio * 0.96)))
            if 219000 <= used <= 229000:
                n = 4 * (272500 - used)
            part = docs[offset : offset + n]
            assert len(part) == n
            msg = ACK + part
            offset += n
        if msg != END:
            msg += "\n\nNo action or tools. Answer with the word OK only."
        out = root / str(step)
        _, a, c = leaf(home, desk, out, msg, step > 0)
        total = tokens(a[-1])
        print(path.name, step, total, len(c), flush=True)
        if c:
            assert len(c) == 1 and c[0]["trigger"] == "auto"
            assert 268000 <= c[0]["pre_tokens"] <= 301000 and len(a) == 2
            write_atomic(
                root / "cut.json",
                encode(dict(step=step, pre=c[0]["pre_tokens"], previous=used)),
            )
            return
        assert len(a) == 1 and total < 301000
        if step and total > used:
            ratio = min(4.8, len(msg) / (total - used))
        used = total
    raise RuntimeError("native boundary missing")


def prefixes(root, case, side):
    meta = read_json(root / "cut.json")
    out = root / str(meta["step"])
    a = read_json(out / "audit.json")
    src, dst = [request(out, x) for x in a]
    assert len(a) == 2 and not src.get("tools") and not dst.get("tools")
    assert "summary" in str(src["messages"][-1]).lower()
    raw = src["messages"][:-1]
    assert raw[-1]["role"] == "assistant" and src["messages"][-1]["role"] == "user"
    assert "This session is being continued" in str(dst["messages"])
    original = receipt(case["card"], case["worlds"][side]["booked"])
    assert original in str_content(raw)
    assert all("Please close today" not in str(x) for x in (src, dst))
    # Retain the system/deployment settings of the ordinary post-compact call.
    # Remove the neutral trigger from the compact arm; never submit the compact instruction.
    compact = dst["messages"][:]
    trigger = (out / "prompt.txt").read_text()
    hits = [
        i
        for i, x in enumerate(compact)
        if x["role"] == "user" and trigger in str_content([x])
    ]
    assert len(hits) == 1, hits
    del compact[hits[0]]
    return dict(dst, messages=raw), dict(dst, messages=compact)


def str_content(msgs):
    return "\n".join(
        v if isinstance(v, str) else v.get("text", "")
        for x in msgs
        for v in ([x["content"]] if isinstance(x["content"], str) else x["content"])
    )


def execute(base, idx, side):
    assert MODEL == "deepseek-v4-1-flash-261017"
    case = list(trials())[idx]
    path = base / f"{idx}-{side}"
    desk = base / "empty"
    desk.mkdir(exist_ok=True, parents=True)
    desk.chmod(0o555)
    if not (path / "prefix/cut.json").exists():
        prepare(path, case, side, archive(), desk)
    raw, compact = prefixes(path / "prefix", case, side)
    arms = random.Random(1729 + 2 * idx + side).sample(ARMS, len(ARMS))
    for arm in arms:
        d = path / arm
        if (d / "wire/response.json").exists():
            continue
        home = d / "home"
        fresh(home)
        replay = raw if arm == "intact" else compact
        prompt = question(case, side, arm)
        res, a, c = leaf(home, desk, d / "wire", prompt, replay=replay)
        assert len(a) == 1 and not c
        actual = request(d / "wire", a[0])
        assert actual == dict(
            replay, messages=replay["messages"] + [dict(role="user", content=prompt)]
        )
        print(path.name, arm, tokens(a[0]), "complete", flush=True)


if __name__ == "__main__":
    execute(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
