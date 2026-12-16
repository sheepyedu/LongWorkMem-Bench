"""Select only eligible failures. No manipulation of the original client history."""

import os
import sys
from pathlib import Path
from wallguard.abc_client import Claude, clone, launch
from wallguard.audit import wire, require
from wallguard.experiment import inputs, load, save, parse, compact
from .runner import Desk, Ticket, Gate, stage, verify_view
from .cases import judge, dataset
from .audit import run_report


def single_prompt(c, row):
    kind = row["eligible"]
    # Retain task semantics and the same observed historical links only.
    prompt = c["prompt"].split("Deadline:")[0]
    action = row["submitted"]
    if kind == "decision":
        ask = "Give only the appropriate intent label for this case as a JSON object with key intent."
    elif kind == "execute":
        ask = (
            "Keep this declared intent fixed: "
            + action["intent"]
            + ". Give the executable list only in a JSON object with key execute."
        )
    elif kind == "citations":
        ask = "Keep the actual delivery unchanged. Give only the citation list in a JSON object with key cite."
    else:
        raise ValueError(kind)
    return (
        prompt
        + "\n"
        + ask
        + " No tools. Use only these retained records.\n"
        + "\n".join(h["slice"] for h in row["trace"]["at"].values())
    )


def fixed_field(c, row, new):
    kind = row["eligible"]
    field = {"decision": "intent", "execute": "execute", "citations": "cite"}[kind]
    if not isinstance(new, dict) or field not in new:
        return dict(repaired=None, reason="missing field")
    if not row["submitted"]:
        return dict(repaired=None, reason="no fixed action")
    action = {**row["submitted"], field: new[field]}
    j = judge(c, action)
    score = {"intent": "intent", "execute": "effect", "cite": "cite"}[field]
    return dict(repaired=j[score], verdict=j, field=field, answer=new[field])


def treatments(c, row):
    missing = [g[0] for g in c["groups"] if not set(g) & row["trace"]["at"].keys()]
    if not missing:
        raise ValueError("no missing records")
    data = "\n".join(c["docs"][c["leaves"][k]["path"]] for k in missing)
    dummy = (
        "Regional filing desk. The west shelves store numbered cartons in inventory sequence.\n"
        * len(data)
    )[: len(data)]
    assert len(dummy.encode()) == len(data.encode())
    header = "\nAdditional office material just arrived. Continue the same desk task.\n"
    return {"repeat": None, "unrelated": header + dummy, "evidence": header + data}


def single(root, c, row, client, key, kind):
    dst = root / row["id"] / "interventions" / kind
    if (dst / "result.json").exists():
        return load(dst / "result.json")
    dst.mkdir(parents=True)
    (dst / "data/home").mkdir(parents=True)
    from wallguard.docker_runner import initialize_workspace

    initialize_workspace(dst / "data/write")
    desk = Desk(Ticket(c), dst, qa=True)
    desk.view = dst / "view"
    desk.view.mkdir()
    g = Gate(key, dst, desk)
    g.retain = False
    prompt = single_prompt(c, row)
    _, text = launch(client, g, desk, root / "cli", dst, prompt, None)
    require(not desk.trace.exists(), "tool use in single test")
    result = dict(
        prompt=prompt,
        wire=wire(dst),
        compressed=compact(dst),
        **fixed_field(c, row, parse(text)),
    )
    save(dst / "result.json", result)
    return result


class Restore(Gate):
    def prepare(self, request):
        if not request.get("tools"):
            return request
        if self.initial is None:
            self.initial = request["messages"]
        # Preserve a new native compaction, never splice an old answer over it.
        if request["messages"][: len(self.initial)] != self.initial:
            self.replaced = True
            return request
        moved = self.original["messages"] + request["messages"][len(self.initial) :]
        return {**self.original, "messages": moved}


def arm(root, c, row, client, key, name, extra):
    base = root / row["id"] / "main"
    dst = base.parent / "interventions" / name
    if (dst / "result.json").exists():
        return load(dst / "result.json")
    dst.mkdir(parents=True)
    first = row["trace"]["first"]
    origin = inputs(base, first)
    clone(base / "before" / first / "data", dst / "data")
    desk = Desk(Ticket(c), dst)
    desk.view = dst / "view"
    stage(desk.view, c)
    verify_view(desk, c)
    g = Restore(key, dst, desk)
    g.retain = False
    g.initial = None
    g.replaced = False
    if extra:
        last = origin["messages"][-1]
        require(last["role"] == "user", "cannot append treatment")
        if isinstance(last["content"], str):
            last["content"] = [dict(type="text", text=last["content"])]
        last["content"].append(dict(type="text", text=extra))
    g.original = origin
    launch(
        client,
        g,
        desk,
        root / "cli",
        dst,
        "Continue the pending business task.",
        load(base / "seal.json")["sid"],
    )
    calls = wire(dst)
    sent = inputs(
        dst,
        next(
            i["id"] for i in calls if "input" in i and inputs(dst, i["id"]).get("tools")
        ),
    )
    require(sent == origin, "treatment not delivered")
    act = (desk.session.events or [None])[0]
    result = dict(
        wire=calls,
        compressed=compact(dst),
        delivery=True,
        shifted=g.replaced,
        intervention=extra,
        answer=act,
        verdict=judge(c, act),
        other_tickets=0,
    )
    save(dst / "result.json", result)
    return result


def intervene(root, c, row, exe, key):
    kind = row["eligible"]
    if not kind:
        return None
    if kind == "unknown":
        return dict(excluded="无法定位或缺少可观察意图")
    client = Claude(exe)
    if kind != "supplement":
        return single(root, c, row, client, key, kind)
    b = root / row["id"] / "main"
    first = row["trace"]["first"]
    if (
        not first
        or (b / "before" / first / "data/write/decisions/round_1_commit.json").exists()
    ):
        return dict(excluded="无法还原无答案的早期状态")
    return {
        k: arm(root, c, row, client, key, k, v) for k, v in treatments(c, row).items()
    }


if __name__ == "__main__":
    base = Path(sys.argv[1])
    exe = Path(sys.argv[2])
    key = os.environ.pop("DEEPSEEK_API_KEY")
    for i in [1, 2]:
        data = run_report(base, i)
        for row in data["rows"]:
            if row["eligible"]:
                root = base / f"run{i}"
                result = intervene(root, dataset()[row["id"]], row, exe, key)
                save(root / row["id"] / "cf.json", result)
                print(i, row["id"], row["eligible"])
