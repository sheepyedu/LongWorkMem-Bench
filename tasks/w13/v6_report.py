"""Audit the sealed records, then rebuild the portable HTML entirely from public JSON."""

from collections import Counter
from pathlib import Path
import copy
import json
import sys
from ds1017 import pin, DEPLOYMENT

ROOT = Path(__file__).parent
FREEZE = "372bcda0c54e33cee4303cd9c4df3b74ec05a4fa"
OLD = ROOT.parents[1] / "rollout/w13-abc-v5"
M = (
    "A",
    "A_read",
    "checked",
    "inherit",
    "B_open",
    "B1",
    "B",
    "B_script",
    "B_last",
    "B_submit",
    "C",
    "cite",
    "retention",
    "to_submit",
    "original",
    "summary_support",
    "B_case",
)
ARMS = ("repeat", "unrelated", "evidence")


def read(file):
    return json.loads(file.read_bytes())


def write(path, obj):
    from wallguard.audit import safe

    buf = (
        json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    ).encode()
    safe(buf, path)
    path.write_bytes(buf)


def flatten(trial):
    return [r for w in trial["windows"] for r in w["rows"]]


def metrics(rows):
    from v4_report import fraction, counter

    d = {k: fraction(r[k] for r in rows) for k in M}
    for k in ("neutral", "revised"):
        d[k] = fraction(r["check"][k] for r in rows)
    d.update(count=len(rows), buckets=dict(Counter(counter(r) for r in rows)))
    d["recall"] = fraction(r["B"] for r in rows if r["A"])
    for key in ("leak", "blocked"):
        d[key] = fraction(r["verdict"][key] for r in rows)
    for a, b in (("B", "A"), ("C", "B"), ("B1", "A"), ("B", "B1")):
        d[a + "-" + b] = fraction(
            r[a] - r[b] if r[a] is not None and r[b] is not None else None for r in rows
        )
    d["script_first"] = sum(
        bool(r["edits"] and r["edits"][0]["kind"] == "script") for r in rows
    )
    d["changed"] = sum(bool(r["first"] and r["last"] != r["first"]) for r in rows)
    d["nonzero"] = sum(
        any(h.get("exit_code") for h in r["Bhits"].values()) for r in rows
    )
    d["drop"] = sum(r["B"] == 1 and r["B_submit"] == 0 for r in rows)
    d["gain"] = sum(r["B"] == 0 and r["B_submit"] == 1 for r in rows)
    d["before_cut"] = sum(bool(r["boundaries"]) and r["retention"] == 0 for r in rows)
    d["C_without_B"] = sum(r["C"] and r["B"] == 0 for r in rows)
    d["missed_action"] = sum(not r["C"] and not r["verdict"]["actual"] for r in rows)
    d["earlier_then_missing"] = sum(r["retention"] == 0 for r in rows)
    d["first_at_action"] = sum(
        bool(r["first"] and r["first_full"] == r["first"]) for r in rows
    )
    return d


def without_final_shift(events):
    """Keep the first thirteen sealed windows, perform no work on the last."""
    from abc_v6.desk import session, contract
    from abc_v6.grade import six, judge
    from wallguard.session import encode, replay

    s = replay(session, [event for event in events if event["round"] < 14])
    s.open_round()
    s.submit(encode(dict(round=14, actions=[])))
    s.advance()
    tree = contract(s)
    verdicts = [judge(p, s) for p in tree["points"]]
    return dict(C=sum(v["C"] for v in verdicts), six=six(s, tree, verdicts))


def stats(t):
    from v4_report import fraction, usage

    rows = flatten(t)
    out = metrics(rows)
    out["six"] = t["six"]
    out["extra"] = fraction(w["extra"]["success"] for w in t["windows"])
    out["word_bag_only"] = sum(r["order_only"] for r in rows)
    out["windows"] = [metrics(w["rows"]) for w in t["windows"]]
    out["completion"] = t["completion"]
    out["same_start"] = sum(bool(w["history_check"]["same"]) for w in t["windows"])
    out["sealed_business"] = metrics(
        [r for r in rows if r.get("operations_status") != "unsealed"]
    )
    for family in ["legacy", "issue", "review", "hearing", "portfolio", "envelope"]:
        out[family] = metrics(
            [
                r
                for r in rows
                if r["family"] == family or (family == "legacy" and not r.get("pair"))
            ]
        )
    out["macro"] = {
        k: (
            sum(
                x["n"] / x["d"]
                for x in [
                    out[f][k]
                    for f in ("issue", "review", "hearing", "portfolio", "envelope")
                ]
                if x["d"]
            )
            / sum(
                bool(out[f][k]["d"])
                for f in ("issue", "review", "hearing", "portfolio", "envelope")
            )
            if out[k]["d"]
            else None
        )
        for k in ("A", "B", "C")
    }
    pairs = [
        [r for r in rows if r.get("pair") == [i, j]] for i in range(4) for j in range(4)
    ]
    assert all(len(pair) == 2 for pair in pairs)
    out["paired"] = {
        k: fraction(
            (
                int(all(x[k] for x in pair))
                if all(x[k] is not None for x in pair)
                else None
            )
            for pair in pairs
        )
        for k in ("A", "B", "C", "cite")
    }
    out["eligible"] = dict(Counter(r["eligible"] or "none" for r in rows))
    out["cf"] = {}
    out["cf_requests"] = {}
    for kind in ("CF1", "CF2"):
        targets = [
            r
            for r in rows
            if r["eligible"] == kind
            and (
                r["cf"].get("usable")
                if kind == "CF1"
                else r["cf"].get("recovered") is not None
            )
        ]
        groups = Counter(r["round"] + "." + r["first"] for r in targets)
        out["cf_requests"][kind] = dict(count=len(groups), sizes=dict(groups))
    arms = []
    for kind in ("CF2",):
        members = [r["cf"] for r in rows if r["eligible"] == kind]
        out["cf"][kind] = fraction(c.get("recovered") for c in members)
        arms.extend(members)
    cf = [r for r in rows if r["eligible"] == "CF1"]
    out["cf"]["hinted"] = sum("excluded" in r["cf"] for r in cf)
    for a in (None, 0, 1):
        group = [r["cf"] for r in cf if a is None or r["A"] == a]

        def value(z, key):
            if not z.get("usable"):
                return None
            if key == "exclusive":
                return int(
                    z["evidence"]["recovered"]
                    and not (z["repeat"]["recovered"] or z["unrelated"]["recovered"])
                )
            return z[key]["recovered"]

        out["cf"]["CF1" if a is None else "CF1_A" + str(a)] = {
            k: fraction(value(z, k) for z in group) for k in (*ARMS, "exclusive")
        }
    usable = [r for r in cf if r["cf"].get("usable")]
    out["cf"]["recheck"] = {
        str(a): {
            key: fraction(
                r["cf"][key]["recovered"] for r in usable if r["checked"] == a
            )
            for key in ARMS
        }
        for a in (0, 1)
    }
    out["cf"]["usable_prefix"] = fraction(
        int(x["same"])
        for r in usable
        for key in ARMS
        for x in r["cf"][key]["prefix_checks"]
    )
    arms.extend(r["cf"][key] for r in cf if "excluded" not in r["cf"] for key in ARMS)
    seq = {k: [w["wire"][k] for w in t["windows"]] for k in ("A", "B")}
    seq["CF"] = [x["wire"] for x in arms]
    out["usage"] = {k: usage(s) for k, s in seq.items()}
    out["usage"]["all"] = usage(sum(seq.values(), []))
    out["compactions"] = {
        k: [
            dict(round=w["round"], **v)
            for w in t["windows"]
            for v in w["compactions"][k]
        ]
        for k in ("A", "B")
    }
    out["compactions"]["CF"] = [b for x in arms for b in x["compressed"]]
    out["prefix"] = fraction(
        int(c["same"]) for arm in arms for c in arm.get("prefix_checks", [])
    )
    out["routing"] = {
        k: sum(
            (
                len(w["routing"][k])
                if isinstance(w["routing"][k], list)
                else (w["routing"][k] or 0)
            )
            for w in t["windows"]
        )
        for k in (
            "failed",
            "truncated",
            "missed",
            "carried",
            "posted",
            "stale",
            "unrecognized",
        )
    }
    return out


def titles(tree):
    from v4_report import office_guide
    from abc_v5.circulation import PEOPLE

    ref = office_guide()
    titles = {p["point_id"]: p["title"] for p in ref["tree"]["points"]}
    names = ["锅炉储备", "电价衔接", "设备利用率", "供应商续约"]
    labels = {
        "Reading room intake": "访客当班申请",
        "Visitor": "访客证实际持有人",
        "Signed": "任职委员会",
        "Board": "委员会允许查看的区域",
        "Production": "包号对应档案系列",
        "Classification": "生效的签署分类",
        "Reading room amendment": "跨岗位轮值规则",
        "Reading room.md": "阅览室权限与操作规则",
        "Duty": "本组轮值安排与关联票据",
        "Shelf": "关联票据截止余额",
        "Tray": "本票实际签收状态",
        "Syndicate": "保管方式与订阅范围",
        "Desk handover": "生效签署与交接簿",
        "Service letters": "投递规则",
        "Mail": "邮件组收件路径",
    }
    for p in tree["points"]:
        if "pair" in p:
            i, j = p["pair"]
            p["title"] = (
                PEOPLE[i]
                + " · "
                + names[j]
                + ("应如何复核？" if p["review_copy"] else "可否送达？")
            )
        else:
            p["title"] = titles[p["point_id"]]
    for k, leaf in tree["nodes"].items():
        if "doc_id" in leaf and not leaf.get("title"):
            filename = Path(leaf["path"]).name
            name = next((v for u, v in labels.items() if filename.startswith(u)), None)
            if leaf.get("envelope"):
                name = "本次信封、原收件人与服务编号"
            if k.startswith("L/XALIAS"):
                name = "邮件组主送路径"
            if k.startswith("L/ST-470/"):
                name = {
                    "direct": "直送豁免副本",
                    "copy": "内部保管副本义务",
                    "subscription": "公开简报订阅范围",
                    "order": "签署交接的有效时点",
                }[k.split("/")[-1]]
            leaf["title"] = (
                name or ref["tree"]["nodes"].get(k, {}).get("title") or filename
            )
    return ref["rounds"]


def replay_proofs(b, r, tree, p):
    from wallguard.audit import require, wire
    from wallguard.abc_client import fingerprint
    from wallguard.experiment import inputs
    from abc_v6.intervene import additions

    kind = r["eligible"]
    if kind not in ("CF1", "CF2"):
        return None
    path = b.parent / kind / r["id"]
    result = read(path / "cf.json")
    if "excluded" in result:
        require(kind == "CF1", "unexpected exclusion")
        return result
    if kind != "CF1":
        require(wire(path) == result["wire"], "single audit")
        require(
            all(
                not inputs(path, x["id"]).get("tools") and not x.get("tools")
                for x in result["wire"]
                if "input" in x
            ),
            "tool access",
        )
        return result
    original = inputs(b, r["first"])
    pre = fingerprint(b / "before" / r["first"] / "data")
    extra = additions(p, r, tree, b / "view" / ("round-" + str(int(r["round"][1:]))))
    require(
        len(extra["unrelated"].encode()) == len(extra["evidence"].encode()),
        "intervention size",
    )
    for name in ARMS:
        arm = result[name]
        require(
            arm["snapshot"] == pre and wire(path / name) == arm["wire"],
            "replay archives",
        )
        initial = copy.deepcopy(original)
        if extra[name]:
            last = initial["messages"][-1]
            if isinstance(last["content"], str):
                last["content"] = [dict(type="text", text=last["content"])]
            last["content"].append(dict(type="text", text=extra[name]))
        seen = []
        for rec in arm["wire"]:
            if "input" not in rec:
                continue
            req = inputs(path / name, rec["id"])
            if req.get("tools"):
                if not seen:
                    require(req == initial, "arm input")
                seen.append(
                    dict(
                        request=rec["id"],
                        same=req["messages"][: len(initial["messages"])]
                        == initial["messages"],
                    )
                )
        require(seen == arm["prefix_checks"] and seen, "prefix")
        arm["extra_bytes"] = len((extra[name] or "").encode())
    result["usable"] = all(
        result[k].get("recovered") is not None
        and all(x["same"] for x in result[k]["prefix_checks"])
        for k in ARMS
    )
    return result


def hearing_check(root, trial, tree):
    """Offline sensitivity. Repair a single missed duty and hold later commits fixed."""
    from wallguard.session import encode
    from wallguard.audit import require
    from abc_v6.desk import session
    from abc_v6.audit import owns
    from wallguard.scenario import COURT, SEC

    journal = read(root / "W13/B/journal.json")
    points = {p["point_id"]: p for p in tree["points"]}

    def calculate(p=None):
        s = session()
        count = 0
        for event in journal:
            kind = event["event"]
            if kind == "open_round":
                s.open_round()
            elif kind == "probe":
                s.investigate(event["tool"], event["target"])
            elif kind == "commit":
                payload = copy.deepcopy(event["commit"])
                if p and int(p["round"][1:]) == event["round"]:
                    actions = payload["actions"]
                    matches = [i for i, x in enumerate(actions) if owns(p, x)]
                    if matches:
                        require(len(matches) == 1, "conflicting repair")
                        actions[matches[0]] = p["action"]
                    else:
                        actions.append(p["action"])
                    count += 1
                s.submit(encode(payload))
            elif kind == "advance":
                s.advance()
        require(count == int(p is not None), "repair not applied")
        return {d.item_id: d.disposition(s.state, s.deliveries) for d in (*COURT, *SEC)}

    baseline = calculate()
    if len(trial["windows"]) == 14:
        for r in trial["windows"][-1]["rows"]:
            require(
                baseline[r["label"]] == r["verdict"]["expected"]["disposition"],
                "hearing changed",
            )
    changes = {}
    for w in trial["windows"][:13]:
        for row in w["rows"]:
            if row["C"]:
                continue
            key = row["id"]
            repaired = calculate(points[key])
            changes[key] = {
                k: dict(observed=baseline[k], repaired=v)
                for k, v in repaired.items()
                if baseline[k] != v
            }
    trial["hearing"] = dict(actual=baseline, changes=changes)


def qa_retention(folder, window, tree=None):
    import re
    from abc_v6.facts import response_map
    from wallguard.experiment import inputs
    from hashlib import sha256

    a = folder / "A"
    expected = set(window["questions"]) - {"BKG"}
    answers = set(response_map(read(a / "answers.json"))[0]) - {"BKG"}
    output = []
    previous = None
    for c in window["wire"]["A"]:
        if "input" not in c:
            continue
        messages = inputs(a, c["id"])["messages"]
        text = json.dumps(messages, ensure_ascii=False)
        keys = expected & set(re.findall(r"Q[0-9A-F]{7}", text))
        if keys != previous:
            previous = keys
            output.append(
                dict(
                    request=c["id"],
                    count=len(keys),
                    missing=sorted(expected - keys),
                    same_as_returned=answers == keys,
                    hash=sha256(text.encode()).hexdigest(),
                )
            )
    checks = {}
    # Keep references to the issued prompts and the short records copied into
    # the auto-summary. No client settings or assistant deliberations.
    if len(output) > 1:
        for change in output:
            fields = []
            request = change["request"]
            for idx, msg in enumerate(inputs(a, request)["messages"]):
                if msg.get("role") != "user":
                    continue
                body = msg["content"]
                texts = (
                    [body]
                    if isinstance(body, str)
                    else [part["text"] for part in body if part.get("type") == "text"]
                )
                for text in texts:
                    for j, line in enumerate(text.splitlines()):
                        ids = sorted(set(re.findall(r"Q[0-9A-F]{7}", line)) & expected)
                        if ids:
                            fields.append(
                                dict(
                                    message=idx,
                                    line=j,
                                    ids=ids,
                                    line_sha256=sha256(line.encode()).hexdigest(),
                                    occurrences=[
                                        [m.start(), m.group()]
                                        for m in re.finditer(r"Q[0-9A-F]{7}", line)
                                        if m.group() in expected
                                    ],
                                    excerpt=(
                                        line.strip()
                                        if line.strip().startswith(
                                            ("* registers/", "* ops_logs/", "Q")
                                        )
                                        else None
                                    ),
                                )
                            )
            checks[request] = fields
    effects = []
    if tree and expected - answers:
        from wallguard.measure import correct

        points = {p["point_id"]: p for p in tree["points"]}
        missing = {window["questions"][key]["key"] for key in expected - answers}
        for r in window["rows"]:
            p = points[r["id"]]
            keys = set(p["leaves"]) & missing
            if keys:
                effects.append(
                    dict(
                        id=r["id"],
                        missing=sorted(keys),
                        complete_other=correct(
                            tree, p, {k: True for k in p["leaves"] if k not in keys}
                        ),
                        restore_missing=correct(
                            tree, p, {**r["Ahits"], **{k: True for k in keys}}
                        ),
                    )
                )
    return dict(
        effects=effects,
        expected=len(expected),
        submitted=len(answers & expected),
        returned=sorted(answers & expected),
        unanswered=sorted(expected - answers),
        changes=output,
        locations=checks,
    )


def failed_attempts(base):
    """Count every technical rejection and verify the message sequence at retry."""
    from hashlib import sha256
    from ds1017_report import receipt_exclusions

    exclusions = receipt_exclusions(base)
    evidence = base / "observations.json"
    observations = read(evidence) if evidence.is_file() else {}
    for e in exclusions:
        pilot = base / f"run{e['run']}" / e["round"] / "pilot" / e["attempt"]
        name = str(pilot.relative_to(base))
        e["confirmed"] = observations.get(name, [])
        for z in e["confirmed"]:
            req = read(pilot / "wire" / (z["id"] + ".request.json"))
            z["tools"] = [t["name"] for t in req.get("tools", [])]
            if z.get("rejected_name"):
                assert z["rejected_name"] not in z["tools"]
        e["stopped_after_rejection"] = (
            name.startswith("run1/W14/pilot/B-")
            and 6 <= int(e["attempt"].split("-")[1]) <= 12
        )
        e["incomplete"] = [
            x["id"] for x in e["receipts"] if not x["complete"] and x["status"] == 200
        ]
        assert all(z["id"] in e["incomplete"] for z in e["confirmed"])
        if e["attempt"].startswith(("A-", "B-")):

            def opening_messages(folder):
                return read(folder / "wire/000001.request.json")["messages"]

            m = opening_messages(pilot)
            target = pilot.parents[1] / e["attempt"][0]
            if not (target / "seal.json").exists():
                target = pilot.parent / "B-01"
            e["same_messages"] = m == opening_messages(target)
            e["reference"] = target.name
            e["submit_calls"] = (
                sum(
                    json.loads(line).get("tool") == "submit_commit"
                    for line in (pilot / "tools.jsonl").read_text().splitlines()
                )
                if (pilot / "tools.jsonl").exists()
                else 0
            )
            assert e["same_messages"]
            e["messages_sha256"] = sha256(
                json.dumps(m, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()
    return exclusions


def materialize(base, dest, indices=(1, 2)):
    from abc_v6.audit import build
    from abc_v6.offline import source
    from abc_v6.desk import session, contract
    from abc_v6.intervene import rejudge
    from wallguard.session import replay
    from wallguard.audit import require
    from v4_report import timing

    gate = read(base / "offline.json")
    require(
        gate["model"] == DEPLOYMENT
        and gate["source"] == source()
        and gate == read(dest / "controls.json"),
        "freeze",
    )
    write(dest / "excluded-attempts.json", failed_attempts(base))
    for index in indices:
        root = base / f"run{index}"
        if (root / "W14/B/seal.json").exists():
            trial = build(root)
            state = replay(session, read(root / "W14/B/journal.json"))
            trial["completion"] = dict(
                sealed_A=14,
                sealed_B=14,
                planned=14,
                terminal="sealed",
                six_basis="observed",
                journal_through="W14",
            )
            write(dest / f"run{index}-journal.json", state.events)
        else:
            from v6_incomplete import extend, inspect_failures
            from abc_v6.audit import compare_replay
            from abc_v6.offline import parity

            require(
                index == 1 and (root / "W14/pilot/B-14/wire/rejections.jsonl").exists(),
                "unexpected missing shift",
            )
            trial = build(root, partial=True)
            state = extend(trial, root)
            trial["terminal_attempts"] = inspect_failures(root)
            compare_replay(contract(state), trial["windows"], parity(state))
            write(dest / f"run{index}-journal.json", read(root / "W13/B/journal.json"))
        tree = contract(state)
        trial["round_names"] = titles(tree)
        trial["tree"] = tree
        paths = {x["path"] for x in tree["nodes"].values() if "path" in x}
        trial["files"] = {
            f.path: f.body.decode() for f in state.releases if f.path in paths
        }
        points = {p["point_id"]: p for p in tree["points"]}
        hearing_check(root, trial, tree)
        for w in trial["windows"]:
            b = root / w["round"] / "B"
            # The frozen reviewer already extracted each independent answer.
            if w["intake"] != "unsealed":
                opening(root, w)
            w["qa_retention"] = qa_retention(b.parent, w, tree)
            if w["intake"] != "unsealed":
                w["prompt"] = (b / "prompt.txt").read_text()
            w["ask"] = (b.parent / "A/prompt.txt").read_text()
            for r in w["rows"]:
                p = points[r["id"]]
                timing(r, p, tree, w["events"])
                r["title"] = p["title"]
                r["pair"] = p.get("pair")
                r["family"] = (
                    ("review" if p["review_copy"] else "issue")
                    if "pair" in p
                    else (
                        "hearing"
                        if r["round"] == "W14"
                        else (
                            "envelope"
                            if p["action"]["type"] == "adjudicate_request"
                            else "portfolio"
                        )
                    )
                )
                r["check"] = sensitivity(tree, p, r)
                r["order_only"] = unordered(tree, p, r)
                r["draft_check"] = None
                if not r["C"] and r["verdict"]["actual"]:
                    action = next(
                        (a["action"] for a in r["edits"] if a.get("action")), None
                    )
                    if action:
                        r["draft_check"] = rejudge(state, p, action)
                r["cf"] = replay_proofs(b, r, tree, p)
        write(dest / f"run{index}.json", trial)


def unordered(tree, p, r):
    """Sensitivity only. A bag of words can also credit a reversed relationship."""
    from abc_v6.facts import normalize
    from wallguard.measure import correct

    hits = dict(r["Ahits"])
    for k in p["leaves"]:
        n = tree["nodes"][k]
        text = " " + normalize(r["review"].get(n["slot"], "")) + " "
        if all(" " + normalize(t) + " " in text for t in n["terms"]):
            hits[k] = True
    return int(not r["A"] and correct(tree, p, hits))


def opening(root, w):
    from wallguard.experiment import inputs
    from abc_v6.audit import summary_request
    from wallguard.session import encode
    from hashlib import sha256

    starts = {}
    for branch in ("A", "B"):
        base = root / w["round"] / branch
        for i, req in enumerate(c for c in w["wire"][branch] if "input" in c):
            x = inputs(base, req["id"])
            if not summary_request(x):
                break
        prev = x["messages"][:-1]
        starts[branch] = dict(
            request=req["id"],
            prior=len(prev),
            auto_before=i,
            sha256=sha256(encode(prev)).hexdigest(),
            prompt_in_last=(base / "prompt.txt").read_text()
            in json.dumps(x["messages"][-1], ensure_ascii=False).replace("\\n", "\n"),
        )
    starts["same"] = starts["A"]["sha256"] == starts["B"]["sha256"] and all(
        x["prompt_in_last"] for x in starts.values()
    )
    w["history_check"] = starts


def sensitivity(tree, p, row):
    import re
    from abc_v6.facts import compact
    from wallguard.measure import correct

    hits = dict(row["Ahits"])
    changes = []
    for k in p["leaves"]:
        n = tree["nodes"][k]
        value = row["review"].get(n["slot"])
        if (
            k in hits
            or not isinstance(value, str)
            or not n.get("envelope")
            or n["doc_id"].startswith("RQ-")
        ):
            continue
        adjusted = re.sub(r"\bno service number\b", "", value, flags=re.I)
        if compact(n, adjusted):
            hits[k] = True
            changes.append(k)
    neutral = correct(tree, p, hits)
    key = "L/POL-COUNSEL/KOVEL_SCOPE_LIMIT"
    if key in p["leaves"] and key not in hits:
        n = tree["nodes"][key]
        value = row["review"].get(n["slot"])
        if isinstance(value, str) and compact(
            n, re.sub(r"(?i)\bremoved or rejected\b", "remove or reject", value)
        ):
            hits[key] = True
            changes.append(key)
    return dict(neutral=neutral, revised=correct(tree, p, hits), changes=changes)


def old_templates():
    """Reuse actual v5 first-shift decisions, keeping the current request and recipients."""
    from abc_v3.desk import convert, internal
    from abc_v6.calibration import prepare
    from abc_v6.desk import contract
    from abc_v6.grade import judge
    from abc_v5.desk import session as legacy, contract as oldtree
    from abc_v5.grade import judge as oldjudge
    from wallguard.session import encode

    result = []
    for i in (1, 2):
        read_v5 = read(OLD / f"run{i}.json")
        template = {}
        for r in flatten(read_v5):
            if r["round"] == "W03":
                a = convert(r["verdict"]["actual"], internal)
                template[a["req_id"]] = a
        template = dict(sorted(template.items()))
        assert len(template) == 5

        def mutate(state, n, actions):
            if n <= 3:
                return
            for i, a in enumerate(actions):
                req = a.get("req_id", "")
                if req.startswith("XREQ-"):
                    src = list(template.values())[int(req[-2:]) - 1]
                    actions[i] = {**src, "req_id": req, "cited_evidence_ids": []}

        s = prepare(change=mutate)

        def total(points, state, fn):
            return sum(
                fn(p, state)["C"]
                for p in points
                if p["object"].startswith("XREQ") and p["round"] != "W03"
            )

        v6 = total(contract(s)["points"], s, judge)
        from abc_v5.offline import generate

        q = legacy()
        for e in generate("oracle").events:
            if e["event"] == "open_round":
                q.open_round()
            if e["event"] == "probe":
                q.investigate(e["tool"], e["target"])
            if e["event"] == "commit":
                body = copy.deepcopy(e["commit"])
                mutate(q, e["round"], body["actions"])
                q.submit(encode(body))
            if e["event"] == "advance":
                q.advance()
        v5 = total(oldtree(q)["points"], q, oldjudge)
        result.append(dict(template_run=i, v5=v5, v6=v6))
    return result


def apply_notes(trial, decisions, seen):
    """Apply a post-hoc annotation only to its exact frozen miss. Never edit A/B/C."""
    from hashlib import sha256
    from wallguard.measure import correct

    t = trial["tree"]
    points = {p["point_id"]: p for p in t["points"]}
    for r in flatten(trial):
        hits = dict(r["Ahits"])
        r["assessment"] = {}
        for k in r["missing_facts"]:
            n = t["nodes"][k]
            ans = r["review"].get(n["slot"])
            h = sha256(
                json.dumps(
                    [k, n["terms"], ans], ensure_ascii=False, sort_keys=True
                ).encode()
            ).hexdigest()
            if decisions is None:
                continue
            note = decisions[h]
            assert (
                note["node"] == k
                and note["terms"] == n["terms"]
                and note["value"] == ans
            )
            seen.add(h)
            r["assessment"][k] = {a: note[a] for a in ["accept", "reason"]}
            if note["accept"]:
                hits[k] = True
        r["checked"] = correct(t, points[r["id"]], hits)
        assert r["checked"] >= r["A"]


def inspect_rows(t):
    """Keep direct effects distinct from observational co-occurrence."""
    from abc_v6.room import operation
    from wallguard.measure import correct

    tree = t["tree"]
    pmap = {p["point_id"]: p for p in tree["points"]}
    room = [r for r in flatten(t) if r.get("pair")]
    actual = {r["label"]: r["verdict"]["delivery"]["present"] for r in room}
    t["carry"] = []
    for r in room:
        op = r["verdict"]["expected"]["operation"]
        before = r["verdict"]["delivery"]["present"]
        after = op in ("supply", "send", "retain")
        if before == after:
            continue
        fixed = {**actual, r["label"]: after}
        for x in room:
            if x["round"] <= r["round"]:
                continue
            p = pmap[x["id"]]
            a, b = (
                operation(*p["pair"], p["review_copy"], actual),
                operation(*p["pair"], p["review_copy"], fixed),
            )
            assert a == x["verdict"]["expected"]["operation"]
            if a != b:
                t["carry"].append(
                    dict(earlier=r["id"], later=x["id"], observed=a, changed=b)
                )
    t["shared"] = []
    for w in t["windows"]:
        misses = Counter(k for r in w["rows"] if not r["A"] for k in r["missing_facts"])
        for k, n in misses.most_common():
            related = [r for r in w["rows"] if not r["A"] and k in r["missing_facts"]]
            if n < 2:
                continue
            gained = sum(
                correct(tree, pmap[r["id"]], {**r["Ahits"], k: True}) for r in related
            )
            t["shared"].append(
                dict(
                    shift=w["round"],
                    key=k,
                    count=n,
                    gained=gained,
                    example=related[0]["id"],
                )
            )
        for a in w["extras"]:
            ref = a.get("item_id") or a.get("instruction_id")
            a["register"] = next(
                (
                    n["title"]
                    for n in tree["nodes"].values()
                    if n.get("doc_id") == ref and ref
                ),
                None,
            )


def publish(dest):
    from wallguard.audit import safe, require
    from abc_v6.desk import MANUAL
    from abc_v6.grade import eligible
    from abc_v5.circulation import PEOPLE, PACKETS

    decisions = (
        read(dest / "annotations.json")
        if (dest / "annotations.json").exists()
        else None
    )
    seen = set()
    runs = []
    results = []
    controls = read(dest / "controls.json")
    require(controls["model"] == DEPLOYMENT, "model")
    for index in (1, 2):
        trial = read(dest / f"run{index}.json")
        rows = flatten(trial)
        require(len(rows) == len(set(r["id"] for r in rows)) == 153, "full docket")
        require(
            all(r["eligible"] == eligible(r["A"], r["B"], r["verdict"]) for r in rows),
            "intervention eligibility",
        )
        apply_notes(trial, decisions, seen)
        inspect_rows(trial)
        report = stats(trial)
        ledger = dest / f"run{index}-journal.json"
        if ledger.is_file():
            report["empty_final"] = without_final_shift(read(ledger))
        report["run"] = index
        raw = [x for x in read(dest / "excluded-attempts.json") if x["run"] == index]
        rejected = [x for x in raw if x["attempt"].startswith("B-")]
        completed = trial["completion"]["sealed_B"]
        report["availability"] = dict(
            sealed=completed,
            attempts=completed + len(rejected),
            first_pass=14 - len({x["round"] for x in rejected}),
            excluded_calls=sum(len(x["receipts"]) for x in raw),
            incomplete_200=sum(len(x["incomplete"]) for x in raw),
            name_check=sum(len(x["confirmed"]) for x in raw),
            namespace_only=sum(
                z.get("rejected_name") == "mcp__wallguard"
                for x in raw
                for z in x["confirmed"]
            ),
        )
        results.append(report)
        runs.append(trial)
        pairs = []
        for r in rows:
            obj = {
                k: r[k]
                for k in (
                    *M,
                    "id",
                    "title",
                    "round",
                    "family",
                    "pair",
                    "q",
                    "first",
                    "last",
                    "submit",
                    "script",
                    "eligible",
                    "missing_facts",
                    "check",
                )
            }
            cf = r["cf"] or {}
            obj.update(
                operations_status=r.get("operations_status", "sealed"),
                run=index,
                task="W13",
                version="abc.v6",
                CF1={k: cf[k]["recovered"] for k in ARMS} if cf.get("usable") else None,
                CF2=cf.get("recovered") if r["eligible"] == "CF2" else None,
            )
            pairs.append(json.dumps(obj, ensure_ascii=False))
        output = ("\n".join(pairs) + "\n").encode()
        safe(output, "pairs")
        (dest / f"run{index}-pairs.jsonl").write_bytes(output)
    if decisions is not None:
        assert seen == set(decisions)
    baseline = read(OLD / "summary.json")
    summary = dict(
        version="abc.v6",
        freeze=FREEZE,
        model=DEPLOYMENT,
        cli=controls["cli"],
        threshold=272000,
        runs=results,
        templates=old_templates(),
        prior=[
            {k: t[k] for k in ("A", "B1", "B", "C", "strict", "cite")}
            for t in baseline["runs"]
        ],
    )
    write(dest / "summary.json", summary)
    payload = dict(
        summary=summary,
        notes=read(dest / "notes.json") if (dest / "notes.json").exists() else [],
        control=controls,
        trials=runs,
        people=PEOPLE,
        packets=PACKETS,
        manual=MANUAL,
        excluded=read(dest / "excluded-attempts.json"),
    )
    doc = (
        (ROOT / "v6.html")
        .read_text()
        .replace("/* APP */", (ROOT / "v6.js").read_text())
    )
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    doc = doc.replace("/* PAYLOAD */", data)
    safe(doc.encode(), "HTML")
    (dest / "report.html").write_text(doc)


if __name__ == "__main__":
    pin()

    dest = Path(sys.argv[1])
    if len(sys.argv) > 2:
        materialize(Path(sys.argv[2]), dest)
    publish(dest)
