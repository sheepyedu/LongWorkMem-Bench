"""Audit the experiment from local receipts. No thinking traces or raw histories leave the host."""

import gzip
import json
import sys
import random
from pathlib import Path
from . import paper
from ..common import digest, encode, read_json
from ..abc.native import events, MODEL
from ..abc.run import request
from ..v7.network import dispatch
from .worlds import TEAMS, independent, proof, trials, sha
from .experiment import ARMS, question, prefixes, str_content, material


def decode(text):
    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError
        return dict(pairs)

    try:
        z = json.loads(
            text[text.index("{") : text.rindex("}") + 1], object_pairs_hook=unique
        )
    except (TypeError, ValueError):
        return {}

    def name(s):
        return next(
            (
                k
                for k in [*TEAMS, "wait"]
                if isinstance(s, str) and k.casefold() == s.strip().casefold()
            ),
            None,
        )

    return {
        k: [name(i) for i in z[k]]
        for k in ("crew", "blocked")
        if isinstance(z, dict) and isinstance(z.get(k), list) and len(z[k]) <= 12
    }


def score(c, side, answer):
    card = c["card"]
    world = c["worlds"][side]
    gold = independent(card, world["booked"])
    assert gold == world["gold"]
    crew = answer.get("crew", [])
    blocked = answer.get("blocked", [])
    opening = (
        "blocked" in answer
        and len(blocked) == len(gold["blocked"])
        and set(blocked) == set(gold["blocked"])
    )
    queue = {}
    delay = {x: d for x, d, _ in card["roads"]}
    for i, a, mode, limit in card["stops"]:
        # Route and lot pre-certified and held fixed in the dispatch-only task.
        queue[i] = dict(
            stop=i,
            lot=a,
            route=a,
            care=mode,
            possible=[
                x
                for x, r, s in card["quotes"][a]
                if x not in gold["blocked"]
                and (v := r if mode == "regular" else s) != "-"
                and int(v) + delay[x] <= limit
            ],
        )
    posted = {i: dict(queue[i], crew=x) for i, x in enumerate(crew, 1)}
    booked = dispatch(queue, posted)
    good = [
        i
        for i, x in enumerate(gold["crew"], 1)
        if posted.get(i, {}).get("crew") == x and (x == "wait" or booked.get(i) == x)
    ]
    return dict(
        opening=opening,
        accepted=sorted(booked),
        correct=good,
        affected=set(c["changes"]) <= set(good),
        stable=len(set(good) - set(c["changes"])),
        full=len(good) == 12,
    )


def check(d):
    rows = []
    for m in read_json(d / "audit.json"):
        p = request(d, m)
        stream = gzip.decompress((d / (m["id"] + ".sse.gz")).read_bytes())
        parts = list(events(stream))
        (st,) = [x["message"] for x in parts if x["type"] == "message_start"]
        assert st["model"] == MODEL == p["model"] and st["id"] == m["response_id"]
        assert (
            not m["tools"]
            and not p.get("tools")
            and sum(x["type"] == "message_stop" for x in parts) == 1
        )
        assert not any(
            x.get("content_block", {}).get("type") == "tool_use" for x in parts
        )
        output = "".join(x.get("delta", {}).get("text", "") for x in parts)
        rows.append(
            dict(
                request=m["sha256"],
                response=digest(stream),
                id_hash=sha(st["id"]),
                usage=m["usage"],
                text_hash=sha(output.strip()),
                final_chars=len(output.strip()),
                stop=[
                    e["delta"].get("stop_reason")
                    for e in parts
                    if e["type"] == "message_delta"
                ],
                system=sha(p.get("system")),
            )
        )
    assert rows[-1]["text_hash"] == sha(read_json(d / "response.json").strip())
    return rows


def collect(c, i, p, original, short, extra):
    idx = c["index"]
    arms = list(paper.ARMS) if extra else ARMS
    results = {}
    for arm in random.Random((8820 if extra else 1729) + 2 * idx + i).sample(
        arms, len(arms)
    ):
        d = p / ("paper" if extra else ".") / arm / "wire"
        receipts = check(d)
        prompt = question(c, i, arm) + (paper.NOTE if extra else "")
        prefix = original if arm == "intact" else short
        assert not read_json(d / "compact.json")
        assert "/var/tmp/CPU-DEV" not in str(prefix)
        assert "/home/node" in str(prefix)
        if len(receipts) > 1:
            assert all(m["request"] == receipts[0]["request"] for m in receipts)
            assert "max_tokens" in receipts[0]["stop"]
        for r in read_json(d / "audit.json"):
            assert request(d, r) == dict(
                prefix,
                messages=prefix["messages"] + [dict(role="user", content=prompt)],
            )
        reply = read_json(d / "response.json")
        tool = "DSML" in reply
        a = {} if tool else decode(reply)
        target = 1 - i if arm == "swap" else i
        results[arm] = dict(
            receipts=receipts,
            eligible=len(receipts) == 1,
            prefix=sha(prefix),
            target=target,
            answer=a,
            text_tool=tool,
            delivered=len(a.get("crew", [])) == 12,
            **score(c, target, a),
        )
    return results


def audit(base, partial=False):
    result = []
    for c in trials():
        idx = c["index"]
        t = dict(case=c, proof=proof(c), sides=[])
        for side in (0, 1):
            p = base / f"{idx}-{side}"
            cut = read_json(p / "prefix/cut.json")
            original, short = prefixes(p / "prefix", c, side)
            hist = []
            for step in range(cut["step"] + 1):
                d = p / "prefix" / str(step)
                hist.extend(check(d))
                assert bool(read_json(d / "compact.json")) == (step == cut["step"])
            text = str_content(short["messages"])
            payloads = material(c, side)
            assert cut["pre"] == read_json(d / "compact.json")[0]["pre_tokens"]
            assert read_json(d / "compact.json")[0]["trigger"] == "auto"
            record = dict(
                cut=cut,
                history=hist,
                branch=c["card"]["branch"] in text,
                number=c["card"]["branch"].split()[-1] in text,
                team=c["team"] in text,
                has_full=payloads["reread"] in text,
                supplement_bytes={k: len(v.encode()) for k, v in payloads.items()},
            )
            for key in (["arms"] if partial else ["arms", "paper"]):
                record[key] = collect(c, side, p, original, short, key == "paper")
            assert (
                len(
                    {
                        r["system"]
                        for k in record.keys() & {"arms", "paper"}
                        for a in record[k].values()
                        for r in a["receipts"]
                    }
                )
                == 1
            )
            t["sides"].append(record)
        result.append(t)
    return result


def aggregate(data, key):
    out = {}
    arms = ARMS if key == "arms" else paper.ARMS
    for arm in arms:
        obs = [s[key][arm] for v in data for s in v["sides"]]
        a = [x for x in obs if x["eligible"]]
        pairs = [
            i
            for i in range(len(data))
            if all(x["eligible"] for x in obs[i * 2 : i * 2 + 2])
        ]
        changed = sum(
            len(v["case"]["changes"])
            for v in data
            for s in v["sides"]
            if s[key][arm]["eligible"]
        )
        out[arm] = dict(
            n=len(a),
            valid_pairs=pairs,
            pairs=[
                i for i in pairs if all(x["affected"] for x in obs[i * 2 : i * 2 + 2])
            ],
            changed=sum(len(x["correct"]) - x["stable"] for x in a),
            stable=sum(x["stable"] for x in a),
            targets=changed,
            opening=sum(x["opening"] for x in a),
            full=sum(x["full"] for x in a),
            dsml=sum(x["text_tool"] for x in a),
            boards=sum(x["delivered"] for x in a),
        )
    return out


def report(data):
    ids = []
    keys = ["arms", "paper"] if "paper" in data[0]["sides"][0] else ["arms"]
    for v, case in zip(data, trials(), strict=True):
        c = v["case"]
        assert c == case and v["proof"] == proof(case)
        for i, s in enumerate(v["sides"]):
            assert (
                len(
                    {
                        item["prefix"]
                        for k in keys
                        for arm, item in s[k].items()
                        if arm != "intact"
                    }
                )
                == 1
            )
            assert s["supplement_bytes"]["reread"] == s["supplement_bytes"]["placebo"]
            ids.extend(x["id_hash"] for x in s["history"])
            for k in keys:
                a = s[k]
                for r in ARMS if k == "arms" else paper.ARMS:
                    item = a[r]
                    target = 1 - i if r == "swap" else i
                    assert target == item["target"] and item["eligible"] == (
                        len(item["receipts"]) == 1
                    )
                    for name, z in score(c, target, item["answer"]).items():
                        assert z == item[name]
                    ids.extend(x["id_hash"] for x in item["receipts"])
    assert len(set(ids)) == len(ids)
    return dict(requests=len(ids), **{k: aggregate(data, k) for k in keys})


if __name__ == "__main__":
    p = Path(sys.argv[1])
    if p.is_dir():
        data = audit(p, "--primary" in sys.argv)
        Path(sys.argv[2]).write_bytes(encode(data))
    else:
        data = read_json(p)
    print(encode(report(data)).decode())
