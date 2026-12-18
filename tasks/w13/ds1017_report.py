"""Make a distinct, local-only 1017 page using the frozen v4 exporter and public 1214 reference."""

import json
from pathlib import Path
import shutil
import sys
import tempfile

from ds1017 import DEPLOYMENT, pin

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parents[1] / "rollout/w13-abc-v4"
FIELDS = ("A", "A_key", "B1", "B1_stdout", "B", "B_stdout", "C", "strict")


def read(path):
    return json.loads(path.read_bytes())


def nested_check(trial):
    from abc_v4.desk import contract
    from abc_v4.grade import answer

    tree = contract()
    ps = {p["point_id"]: p for p in tree["points"]}
    for node in tree["nodes"].values():
        if "dynamic" in node:
            node["anchor"] = next(
                entry
                for entry in trial["ledger"]
                if entry.startswith("record_id: " + node["doc_id"] + "\n")
            )
            node["facts"] = [node["anchor"]]
    changed = []
    for w in trial["windows"]:
        for x in w["rows"]:
            a = x["review"]
            if x["A"] or not isinstance(a, dict):
                continue
            a = a.get("sources", a)
            if not isinstance(a, dict):
                continue
            ids = [
                k
                for k, v in a.items()
                if isinstance(v, dict)
                and set(v) == {"source", "verbatim"}
                and isinstance(v["verbatim"], str)
            ]
            if not ids:
                continue
            flat = {**a, **{k: a[k]["verbatim"] for k in ids}}
            ok, hits = answer(tree, ps[x["id"]], flat)
            changed.append(
                dict(
                    id=x["id"],
                    recovered=ok,
                    added=[k for k, v in hits.items() if v and not x["Ahits"][k]],
                )
            )
    return changed


def receipt_exclusions(base):
    """Keep request and response hashes of incomplete attempts outside all scores."""
    import hashlib

    entries = []
    for pilot in sorted(base.glob("run?/W??/pilot/*")):
        if not pilot.is_dir():
            continue
        receipts = []
        for req in sorted((pilot / "wire").glob("*.request.json")):
            number = req.name.split(".")[0]
            meta = req.with_name(number + ".metadata.json")
            info = read(meta) if meta.exists() else {}
            digest = hashlib.sha256(req.read_bytes()).hexdigest()
            if info and digest != info["request_sha256"]:
                raise ValueError("attempt hash")
            response = req.with_name(number + ".response")
            data = response.read_bytes() if response.exists() else b""
            events = [
                json.loads(line[5:])
                for line in data.splitlines()
                if line.startswith(b"data:")
                and line[5:].strip().startswith(b"{")
                and line.rstrip().endswith(b"}")
            ]
            receipts.append(
                dict(
                    id=number,
                    request_sha256=digest,
                    response_sha256=hashlib.sha256(data).hexdigest() if data else None,
                    status=info.get("status"),
                    complete=bool(events and events[-1].get("type") == "message_stop"),
                )
            )
        entries.append(
            dict(
                run=int(pilot.parents[2].name[-1]),
                round=pilot.parents[1].name,
                attempt=pilot.name,
                receipts=receipts,
            )
        )
    return entries


def hearing_layout(trial):
    """Restore only demonstrably lossless formatting of the hearing question itself."""
    from abc_v4.desk import contract
    from wallguard.measure import correct
    from wallguard.tree import norm

    tree = contract()
    points = {p["point_id"]: p for p in tree["points"]}
    result = []
    for row in trial["windows"][-1]["rows"]:
        key = row["id"].removeprefix("W14-")
        leaf = "L/" + key
        if row["Ahits"].get(leaf):
            continue
        obj = row["review"]
        obj = obj.get("sources", obj) if isinstance(obj, dict) else {}
        value = obj.get(key) if isinstance(obj, dict) else None
        if not isinstance(value, str):
            continue
        original = tree["nodes"][leaf]["anchor"]
        header, _, body = original.partition("\n")
        if header == "item_id: " + key and norm(value) == norm(body):
            style = "key"
        elif " | " in value and norm(value.replace(" | ", "\n")) == norm(original):
            style = "separator"
        else:
            continue
        hits = {**row["Ahits"], leaf: True}
        result.append(
            dict(
                id=row["id"],
                style=style,
                restored=leaf,
                recovered=correct(tree, points[row["id"]], hits),
                remaining=[k for k, v in hits.items() if not v],
            )
        )
    return result


def verify_replays(base, dest):
    """Check initial injection bytes and every subsequent tool-capable request again."""
    from abc_v4.desk import contract, session
    from abc_v4.intervene import additions
    from wallguard.abc_client import fingerprint
    from wallguard.audit import require
    from wallguard.experiment import inputs
    from wallguard.session import replay

    checks = []
    for index in (1, 2):
        root = base / f"run{index}"
        tree = contract(replay(session, read(root / "W14/B/journal.json")))
        points = {p["point_id"]: p for p in tree["points"]}
        for window in read(dest / f"run{index}.json")["windows"]:
            w = root / window["round"]
            b = w / "B"
            for r in window["rows"]:
                if r["eligible"] != "CF1" or "excluded" in r["cf"]:
                    continue
                folder = b / "view" / f"round-{int(w.name[1:])}"
                arms = additions(points[r["id"]], r, tree, folder)
                snapshot = fingerprint(b / "before" / r["first"] / "data")
                require(
                    len(arms["evidence"].encode()) == len(arms["unrelated"].encode()),
                    "size",
                )
                for arm, extra in arms.items():
                    path = w / "CF1" / r["id"] / arm
                    result = r["cf"][arm]
                    require(result["snapshot"] == snapshot, "snapshot")
                    initial = inputs(b, r["first"])
                    if extra:
                        last = initial["messages"][-1]
                        if isinstance(last["content"], str):
                            last["content"] = [dict(type="text", text=last["content"])]
                        last["content"].append(dict(type="text", text=extra))
                    seq = []
                    prefix = initial["messages"]
                    for record in result["wire"]:
                        if "input" not in record:
                            continue
                        body = inputs(path, record["id"])
                        if not body.get("tools"):
                            continue
                        if not seq:
                            require(initial == body, "incorrect initial replay")
                        seq.append(
                            dict(
                                request=record["id"],
                                same=body["messages"][: len(prefix)] == prefix,
                            )
                        )
                    require(seq and seq == result["prefix_checks"], "prefix drift")
                    checks.append(
                        dict(
                            run=index,
                            id=r["id"],
                            arm=arm,
                            extra_bytes=len((extra or "").encode()),
                            requests=seq,
                        )
                    )
    return checks


def comparison(current):
    reference = read(BASE / "summary.json")
    rerun = read(current / "summary.json")
    if (
        rerun["model"] != DEPLOYMENT
        or reference["model"] != "deepseek-v4-1-flash-1214-261214"
        or any(reference[k] != rerun[k] for k in ("threshold", "version", "cli"))
    ):
        raise ValueError("deployment or protocol mismatch")
    result = dict(
        reference="25bc93836ac7af82ad066960b6baaca56a781824", runs=[], items={}
    )
    for folder, summary in [(BASE, reference), (current, rerun)]:
        for run in summary["runs"]:
            r = run["run"]
            entries = [
                json.loads(s)
                for s in (folder / f"run{r}-pairs.jsonl").read_bytes().splitlines()
            ]
            if len(entries) != 121 or len({x["id"] for x in entries}) != 121:
                raise ValueError("missing / duplicated observation")
            for point in entries:
                result["items"].setdefault(point["id"], []).append(
                    {k: point[k] for k in FIELDS}
                )
            result["runs"].append(
                dict(
                    nested=nested_check(read(folder / f"run{r}.json")),
                    layout=hearing_layout(read(folder / f"run{r}.json")),
                    model=summary["model"],
                    run=r,
                    compactions=len(run["compactions"]["B"]),
                    metrics={k: run[k] for k in FIELDS},
                    CF1=run["CF1"],
                    CF2=run["CF2"],
                    documentation=run["documentation"],
                    leak=run["leak"],
                    blocked=run["blocked"],
                )
            )
    if len(result["items"]) != 121 or any(
        len(values) != 4 for values in result["items"].values()
    ):
        raise ValueError("unmatched items")
    result["pooled"] = {}
    for k in FIELDS:
        counts = [
            dict(
                n=sum(z["metrics"][k]["n"] for z in pair),
                d=sum(z["metrics"][k]["d"] for z in pair),
            )
            for pair in [result["runs"][:2], result["runs"][2:]]
        ]
        rates = [p["n"] / p["d"] if p["d"] else None for p in counts]
        result["pooled"][k] = dict(
            reference=counts[0],
            rerun=counts[1],
            delta_pp=round((rates[1] - rates[0]) * 100, 3)
            if None not in rates
            else None,
        )
    return result


def swap(text, start, end, body):
    left = text.index(start)
    right = text.index(end, left)
    return text[:left] + body + text[right:]


def render(page, comparison_data):
    # Inline comparison data, remove all 1214-specific case narratives from the shared layout.
    html, script = page.split("</script><script>", 1)
    html = (
        html.replace("Flash 1214", "Flash 1017")
        .replace("ABC.V4", "ABC.V4　·　DS1017")
        .replace("WallGuard abc.v4", "WallGuard abc.v4 · DS1017")
    )
    html = html.replace("<nav>", '<nav><a href="#versions">版本对照</a>').replace(
        '<section id="compare">',
        '<section id="versions"><div class="cap">01 B　/　同一题目，两种部署</div><h2>四次独立运行</h2><div id="matrix"></div><div id="explain"></div></section><section id="compare">',
    )
    html = html.replace("#112936,#104b53", "#192746,#214c71").replace(
        "5ad5b1", "e9b754"
    )
    script = swap(
        script,
        "  if (active.id === 'W05-pricing-backup'",
        "  if (active.alias_state)",
        "",
    )
    script = swap(
        script,
        "    '一次命令报错，正文却已送达'",
        "    grid(\n      ['可见异常输出复核'",
        """    '工具退出状态与实际收到的证据',
    `逐字核对工具日志和实发消息，仅补认已送达的异常输出后，B1 改判 ${count(x=>x.B1_stdout!==x.B1)} 项，B 改判 ${count(x=>x.B_stdout!==x.B)} 项。原分与干预资格保留。`,
    changedOutput,
  ) +
""",
    )
    script = script.replace(
        "list(entry.verdict.delivery.sections)",
        "list(entry.verdict.delivery?.sections)",
    )
    script = swap(
        script,
        "两次运行都误删了林",
        "    '</p><div class=\"row\">'",
        """请核对两次实际交付。' +
    link(pick(0, 'W05-REQ-13'), '对照林的工单') +
""",
    )
    script = swap(script, "const stages9 =", "$('full').insertAdjacentHTML(", "")
    encoded = json.dumps(
        comparison_data, ensure_ascii=False, separators=(",", ":")
    ).replace("<", r"\u003c")
    return (
        html
        + "</script><script>"
        + script.replace(
            "</script></body>",
            "\nconst versions="
            + encoded
            + "\n"
            + (ROOT / "ds1017.js").read_text()
            + "\n</script></body>",
        )
    )


def main(dest, base=None):
    pin()
    import v4_report as exporter
    from wallguard.audit import safe

    controls = read(dest / "controls.json")
    if controls != {**read(BASE / "replay-controls.json"), "model": DEPLOYMENT}:
        raise ValueError("deployment is the sole permitted change")
    if dest.resolve() == BASE.resolve():
        raise ValueError("choose a separate directory")
    if base:
        exporter.save(dest / "excluded-attempts.json", receipt_exclusions(base))
        exporter.materialize(base, dest)
        exporter.save(dest / "replay-checks.json", verify_replays(base, dest))
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        for name in ("run1.json", "run2.json", "controls.json"):
            shutil.copyfile(dest / name, stage / name)
        exporter.publish(stage)
        comp = comparison(stage)
        comp["excluded"] = (
            read(dest / "excluded-attempts.json")
            if (dest / "excluded-attempts.json").exists()
            else []
        )
        if (dest / "effect-check.json").exists():
            comp["effects"] = read(dest / "effect-check.json")
        exporter.save(stage / "comparison.json", comp)
        out = render((stage / "report.html").read_text(), comp)
        if "const versions=" not in out or "Flash 1214" in out:
            raise ValueError("stale presentation")
        safe(out.encode(), "1017 report")
        (stage / "report.html").write_text(out)
        for name in (
            "run1-pairs.jsonl",
            "run2-pairs.jsonl",
            "comparison.json",
            "summary.json",
            "report.html",
        ):
            shutil.copyfile(stage / name, dest / name)


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:]))
