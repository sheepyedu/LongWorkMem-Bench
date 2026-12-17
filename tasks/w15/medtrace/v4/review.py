"""Secondary review. Do not change the score based on any of these diagnostics."""

import json
import re
import sys
from collections import Counter
from pathlib import Path
from ..abc.measure import leaves, blocks, parse
from ..abc.tree import evaluate, require
from ..abc.run import request
from ..abc.release import clean, verify
from ..common import digest, encode, read_json, write_atomic
from ..v2.observe import output
from ..v3 import metrics as v3
from .metrics import locate
from .desk import prompt
from .intervene import prefix_ok, contamination


def old_data(folder):
    summary = read_json(folder / "summary.json")
    results = []
    for name, stat in summary.items():
        rows = [
            json.loads(s)
            for s in (folder / (name + "-pairs.jsonl")).read_text().splitlines()
        ]
        sens = read_json(folder / (name + "-sensitivity.json"))
        results.append(
            dict(
                **{
                    k: stat[k]
                    for k in ("A", "B", "C", "known", "n", "strict", "wire_B", "wire_A")
                },
                same=sum(set(r["A_nodes"]) == set(r["cited"]) for r in rows),
                columns=sum(x["exact_columns"] or 0 for x in sens.values()),
                initial=sum(x["initial_A"] for x in sens.values()),
            )
        )
    return results


def route(wire, audit):
    events = {}
    for m in audit:
        _, args = output(wire, m)
        tags = []
        for label, pattern in [
            ("history", r"\.claude/projects|\.jsonl"),
            ("batch", r"\bpython3?\b"),
            ("filing", r"answers\.json"),
            ("list", r"Inbox[^/]{0,12}\.md"),
            ("manual", r"Handbook\.md"),
            ("temp", r"/tmp/"),
            ("script", r"\.py\b"),
        ]:
            if re.search(pattern, args):
                tags.append(label)
        events[m["id"]] = tags
    return events


def joined_rows(trace, p, payload):
    # Post hoc sensitivity only. Never borrow identifiers from adjacent lines.
    added = {}
    for key, n in leaves(trace, p).items():
        if key in p["context"] or trace["docs"][n["doc_id"]]["title"] != "封签运输清单":
            continue
        fields = re.findall(
            r"\b(?:TR|SL|PL|SP|ST|LG)-[A-F0-9]+\b", " ".join(n["facts"])
        )
        if len({x.split("-")[0] for x in fields}) != 6:
            continue
        for i, j, tool, tid, body in blocks(payload):
            if not tool or n["doc_id"] not in body:
                continue
            for line in body.splitlines():
                if (
                    n["doc_id"] not in line
                    or p["object"] not in line
                    or len(line) > 600
                ):
                    continue
                if re.search(
                    r"\b(invalid|not|missing|false|wrong|unknown|excluded)\b",
                    line,
                    re.I,
                ):
                    continue
                if re.findall(r"\b(?:TR|SL|PL|SP|ST|LG)-[A-F0-9]+\b", line) != fields:
                    continue
                added[key] = dict(
                    position=[i, j], fields=fields, line_hash=digest(line.encode())
                )
                break
            if key in added:
                break
    return added


def old_lot_entry(payload, rows, p):
    """Exact earlier posting, complete with citations, in a visible block."""
    lot = p["expected"].get("lot", p["expected"].get("correct_lot"))
    if not lot:
        return None
    prior = next(
        (x for x in rows if x["round"] < p["round"] and x["object"] == lot), None
    )
    if not prior or not prior["submission"]:
        return None
    history = {
        b["id"]
        for m in payload["messages"]
        if isinstance(m["content"], list)
        for b in m["content"]
        if b["type"] == "tool_use"
        and re.search(r"\.claude/projects|\.jsonl", str(b.get("input", "")))
    }
    for i, j, tool, tid, body in blocks(payload):
        for hit in re.finditer(re.escape(json.dumps(lot)) + r"\s*:\s*(?=\{)", body):
            try:
                obj = json.JSONDecoder().raw_decode(body, hit.end())[0]
            except ValueError:
                continue
            if obj == prior["submission"]:
                return dict(
                    point=prior["point_id"],
                    lot=lot,
                    position=[i, j],
                    action=obj.get("action"),
                    source=tool or payload["messages"][i]["role"],
                    history=tid in history,
                    sha256=digest(body.encode()),
                    correct=prior["C"],
                )
    return None


def intervention_review(root, row, cf, original, trace):
    w = row["round"]
    pid = row["point_id"]
    b = root / w / "B"
    base = root / "cf" / pid.replace("/", "_")
    rid = row["decision"].split(".")[-1]
    obj = row["object"]
    stats = {}
    require(read_json(base / "results.json") == cf, "fork record")
    if cf["arm"] == "CF1":
        prior = contamination(b / "snap" / rid, obj, original)
        if prior:
            require(cf.get("excluded") == prior and not cf["outcomes"], "screen")
    for mode, o in cf["outcomes"].items():
        dest = root / w / "citation-recheck" if mode == "citation" else base / mode
        turn = read_json(dest / "turn.json")
        traffic, _ = verify(dest / "wire", turn)
        messages = traffic["requests"]
        require(
            len(messages) == o["requests"]
            and messages[0]["sha256"] == o["first_request"],
            "events",
        )
        posted = parse(turn["result"])
        require(
            posted.get(obj, posted if "action" in posted else {}) == o["item"],
            "fork submission",
        )
        uses = Counter()
        check = []
        for m in messages:
            payload = request(dest / "wire", m)
            uses.update(m["usage"])
            if cf["arm"] == "CF1":
                check.append(
                    prefix_ok(
                        payload, original, "" if mode == "repeat" else turn["prompt"]
                    )
                )
            elif mode == "judge":
                check.append(
                    not payload.get("tools")
                    and not m["tools"]
                    and m["id"] == "0000"
                    and any(turn["prompt"] in s for *_, s in blocks(payload))
                )
        require(check == o["checks"], "second prefix audit")
        headers = {}
        if mode == "judge":
            for k in row["context"]:
                doc = trace["nodes"][k]["doc_id"]
                d = trace["docs"][doc]
                if d["path"].endswith(".csv"):
                    head = d["text"].splitlines()[0]
                    require(head in turn["prompt"], "column labels")
                    headers[doc] = any(head in s for *_, s in blocks(original))
        stats[mode] = dict(
            events=digest(encode(messages)),
            requests=len(messages),
            retries=traffic["retries"],
            input=sum(v for k, v in uses.items() if k.endswith("input_tokens")),
            output=uses["output_tokens"],
            headers=headers,
            checks=check,
        )
    return stats


def review(root, out, partial=False):
    name = root.name
    rows = list(
        map(json.loads, (out / (name + "-pairs.jsonl")).read_text().splitlines())
    )
    trace = read_json(out / (name + "-trace.json"))
    cf = {} if partial else read_json(out / (name + "-interventions.json"))
    details = {}
    rounds = {}
    forks = {}
    for z in trace["rounds"]:
        w = z["w"]
        pts = [r for r in rows if r["round"] == w]
        initial = {}
        tags = {}
        starts = {}

        def norm_start(payload):
            return digest(
                encode(
                    [payload[k] for k in ("messages", "system", "tools", "model")]
                ).replace(prompt(w, label).encode(), b"<same assignment>")
            )

        for label in ("A", "B"):
            wire = root / w / label / "wire"
            log = read_json(wire / "audit.json")
            first = norm_start(request(wire, log[0]))
            for m in log:
                opening = request(wire, m)
                if prompt(w, label).encode() in encode(opening["messages"]):
                    break
            else:
                raise ValueError("assignment missing " + w + label)
            starts[label] = dict(
                first=first, assignment=norm_start(opening), prompt_request=m["id"]
            )
            initial[label] = v3.observe(trace, pts, wire, [m], w, locate)[1][0][1]
            tags[label] = route(wire, log)
        rounds[w] = dict(
            events=tags,
            starts=starts,
            same_start=starts["A"]["first"] == starts["B"]["first"],
            same_prompt_input=starts["A"]["assignment"] == starts["B"]["assignment"],
            initial_same=set(initial["A"]) == set(initial["B"]),
            answers_file=(root / w / "A/home/answers.json").is_file(),
        )
        cache = {}
        for p in pts:
            pid = p["point_id"]

            def ok(nodes):
                return int(evaluate(trace["nodes"], p["root"], nodes))

            def initial_nodes(label):
                return sorted(initial[label].keys() & leaves(trace, p).keys())

            x = dict(
                inherited=initial_nodes("A"),
                initial_A=ok(initial_nodes("A")),
                initial_B=ok(initial_nodes("B")),
                same=set(p["A_nodes"]) == set(p["cited"]),
                A_legacy=ok(v3.cited(trace, p, p["answer"])),
                B_legacy=None,
                converted=[],
                summary=[],
                history=[],
                cf=None,
            )
            details[pid] = x
            if not p["decision"]:
                continue
            rid = p["decision"].split(".")[-1]
            if rid not in cache:
                cache = {rid: request(wire, log[int(rid)])}
            payload = cache[rid]
            x["joined"] = joined_rows(trace, p, payload)
            x["joined_B"] = ok(set(p["context"]) | set(x["joined"]))
            x["prior_lot"] = old_lot_entry(payload, rows, p)
            # Diagnostic only. Allow just the already certified lot classification,
            # never a new route, count, approval or reserve. Explicitly condition
            # on the oracle to show the upper bound for this substitution.
            substitute = set()
            if x["prior_lot"]:
                previous = next(
                    r for r in rows if r["point_id"] == x["prior_lot"]["point"]
                )
                if (
                    previous["strict"]
                    and previous["object"].startswith("LOT-")
                    and p["object"].startswith(("RCN-", "EDR-"))
                ):
                    substitute = set(previous["cited"]) & leaves(trace, p).keys()
            x["shared_lot_nodes"] = sorted(substitute)
            x["prior_B"] = ok(set(p["context"]) | substitute)
            x["both_B"] = ok(set(p["context"]) | substitute | set(x["joined"]))
            old = set()
            calls = {
                item["id"]
                for msg in payload["messages"]
                if isinstance(msg.get("content"), list)
                for item in msg["content"]
                if item["type"] == "tool_use"
                and re.search(r"\.claude/projects|\.jsonl", str(item.get("input", "")))
            }
            spans = {(i, j): (tid, s) for i, j, tool, tid, s in blocks(payload)}
            for k, m in p["context"].items():
                tid, s = spans[tuple(m["position"])]
                if tid in calls:
                    x["history"].append(k)
                require(
                    digest(s.encode()) == m["block"]
                    and locate(trace["nodes"][k], s) == (m["method"], m["span"]),
                    "different match",
                )
                if v3.locate(trace["nodes"][k], s):
                    old.add(k)
                else:
                    x["converted"].append(k)
                if m["source"] == "summary":
                    x["summary"].append(k)
            # A later verbatim copy in another block could also satisfy the old rule.
            if x["converted"]:
                for k in x["converted"]:
                    if any(
                        v3.locate(trace["nodes"][k], s) for *_, s in blocks(payload)
                    ):
                        old.add(k)
            x["B_legacy"] = ok(old)
            if pid in cf:
                x["cf"] = intervention_review(root, p, cf[pid], payload, trace)
                for mode, z1 in x["cf"].items():
                    forks.setdefault(w if mode == "citation" else pid + ":" + mode, z1)
        print(
            name,
            w,
            "A inherited",
            sum(details[p["point_id"]]["initial_A"] for p in pts),
            "B legacy",
            sum(details[p["point_id"]]["B_legacy"] or 0 for p in pts),
            flush=True,
        )
    stats = {
        k: sum(x[k] or 0 for x in details.values())
        for k in ["initial_A", "initial_B", "same", "A_legacy", "B_legacy"]
    }
    stats["interventions"] = {
        k: sum(x[k] for x in forks.values())
        for k in ("requests", "retries", "input", "output")
    }
    write_atomic(
        out / (name + "-review.json"),
        clean(encode(dict(windows=rounds, items=details, summary=stats))),
    )


if __name__ == "__main__":
    review(Path(sys.argv[1]), Path(sys.argv[2]), "--partial" in sys.argv)
