"""Read-only diagnostics for frozen W13 runs. No model calls or score changes."""

from collections import Counter
from pathlib import Path
import argparse
import json

from equivalence import supplement
from wallguard.abc_client import digest
from wallguard.audit import require, safe
from wallguard.experiment import contract, inputs, load, observe_round
from wallguard.measure import action_ok, answer, context, correct, grade, observe, rule
from wallguard.protocol import canonical_id
from wallguard.scenario import make_session
from wallguard.session import replay
from wallguard.tree import closure, norm, records


def packet_sources(raw, label, request, nodes, files):
    """Check the source path AND the original bytes in the provider request."""
    result = {}
    for block in context(raw):
        if block["source"] != "user":
            continue
        for key, node in nodes.items():
            path = node.get("path")
            if not path or node["visible_round"] > int(label[1:]):
                continue
            marker = f"--- BEGIN /desk/{path} ---\n" + files[path] + "--- END ---"
            pos = block["text"].find(marker)
            if pos >= 0:
                result[key] = dict(
                    round=label, request=request, position=block["position"], offset=pos
                )
    return result


def summarize(rows):
    counters = Counter()
    for x in rows.values():
        for name, value in x.items():
            if type(value) in (int, bool):
                counters[name] += value
    return dict(counters)


def inspect_run(base, public, tree, files):
    nodes = tree["nodes"]
    result = {}
    packets = {}
    for window in public["windows"]:
        label = window["round"]
        branch = base / label / "B"
        decision = window["decision"]
        ps = [p for p in tree["points"] if p["round"] == label]
        session = replay(make_session, load(branch / "journal.json"))
        qa = load(branch.parent / "A/answers.json")
        b1, b2 = observe_round(base, branch, tree, ps, decision)
        sent = {v["id"]: v for v in window["wire"]["B"] if "input" in v}
        first = min(sent)
        before = sorted(
            p.name
            for p in (branch / "before").iterdir()
            if p.is_dir() and p.name in sent
        )
        require(len(before) == 2 and before[1] == decision, "snapshot mismatch")
        write = before[0]
        decision_file = (
            Path("data/write/decisions") / f"round_{int(label[1:])}_commit.json"
        )
        frozen = branch / "before" / decision / decision_file
        require(
            digest(frozen) == digest(branch / decision_file),
            "submitted action file differs from pre-submit snapshot",
        )
        for num in {first, write, decision}:
            require(
                digest(branch / "wire" / f"{num}.request.json") == sent[num]["sha256"],
                "request differs from published fingerprint",
            )
        packet = packet_sources(inputs(branch, first), label, first, nodes, files)
        for k, source in packet.items():
            packets.setdefault(k, source)
        literal = dict(b2)
        b2.update(supplement(tree, ps, b2, inputs(branch, decision)))
        draft = inputs(branch, write)
        early = observe(tree, ps, context(draft))
        early.update(supplement(tree, ps, early, draft))
        observations = {v["pair"]["point_id"]: v for v in window["observations"]}
        for p in ps:
            pid = p["point_id"]
            obs = observations[pid]
            row = obs["pair"]
            keys = sorted(k for k in closure(nodes, p["root"]) if "path" in nodes[k])
            for layer, seen in [("B1", b1), ("B2", b2)]:
                require(
                    {k: seen[k] for k in keys} == obs[layer]
                    and correct(tree, p, seen) == row[layer],
                    f"{pid} {layer}",
                )
            response = qa[row["qa_id"]]
            av, hits = answer(tree, p, session, response)
            require(
                response == obs["A"] and hits == obs["Ahits"] and av == row["A"], pid
            )
            require(grade(p, session) == obs["C"] and row["C"] == obs["C"]["C"], pid)
            ref = rule(p, session)
            required = sorted(ref.evidence)
            require(set(required) == set(p["required_citations"]), "citation drift")
            actions = obs["C"]["actions"]
            supplied = {
                canonical_id(s) for a in actions for s in a.get(ref.evidence_field, [])
            }
            absent = [s for s in required if canonical_id(s) not in supplied]
            invalid = sorted(
                s for s in supplied if not session.registry.lookup(s, ref.round)
            )
            if row["C"]:
                # Delete optional citations only. Preserve the submitted routing,
                # actual delivery and registry when testing this scoring condition.
                trimmed = dict(actions[0])
                if ref.evidence_field in trimmed:
                    trimmed[ref.evidence_field] = required
                require(
                    ref.matches(trimmed, session.registry, obs["C"]["delivery"]), pid
                )
                for doc in required:
                    without = {
                        **trimmed,
                        ref.evidence_field: [s for s in required if s != doc],
                    }
                    require(
                        not ref.matches(
                            without, session.registry, obs["C"]["delivery"]
                        ),
                        pid,
                    )
            # Isolate the evidence requirement from the action and explanation.
            a_source = correct(tree, p, hits)
            a_action = int(action_ok(p, session, response["action"]))
            a_exact = correct(
                tree,
                p,
                {
                    k: norm(nodes[k]["anchor"])
                    in norm(response["sources"].get(nodes[k]["doc_id"], ""))
                    for k in keys
                },
            )
            packet_keys = [k for k in keys if k in packets]
            rescued = [k for k in keys if not b1[k] and b2[k]]
            # This diagnostic NEVER uses the current B2 observation to set history.
            exposed = {k: b1[k] or packets.get(k) for k in keys}
            cited = {k: canonical_id(nodes[k]["doc_id"]) in supplied for k in keys}
            expected = dict(p["action"])
            if label == "W14":
                expected.update(
                    {
                        k: sorted(v) if isinstance(v, frozenset) else v
                        for k, v in ref.fields.items()
                    }
                )
            cf = obs["cf"]
            cf_missing = []
            changes = []
            if row["CF1"] is not None:
                retry = branch.parent / "CF1" / pid / decision_file
                initial_actions = load(frozen)["actions"]
                retried_actions = load(retry)["actions"]
                for old, new in zip(initial_actions, retried_actions, strict=True):
                    if old != new:
                        changes.append({"before": old, "after": new})
                cf_refs = {
                    canonical_id(s)
                    for a in cf["verdict"]["actions"]
                    for s in a.get(ref.evidence_field, [])
                }
                cf_missing = [s for s in required if canonical_id(s) not in cf_refs]
            if row["CF2"] is not None:
                require(
                    all(h["slice"] in cf["prompt"] for h in obs["B2"].values() if h),
                    "CF2 slice mismatch",
                )
            result[pid] = dict(
                source=a_source,
                action=a_action,
                exact=a_exact,
                history=correct(tree, p, exposed),
                packet=correct(tree, p, packets),
                literal=correct(tree, p, literal),
                draft=correct(tree, p, early),
                write=write,
                pushed=packet_keys,
                new=rescued,
                expected=expected,
                cited_tree=correct(tree, p, cited),
                absent=absent,
                invalid=invalid,
                cf_missing=cf_missing,
                cf1_changes=changes,
                cited_keys=sorted(k for k in keys if cited[k]),
                extras=sorted(
                    k for k in keys if nodes[k]["doc_id"] not in ref.evidence
                ),
                missing_B2=sorted(k for k in keys if not b2[k]),
                missing_A=sorted(k for k in keys if not hits.get(k)),
                unmatched_history=sorted(k for k in keys if b2[k] and not exposed[k]),
            )
            require(
                result[pid]["literal"] == obs.get("literal", obs)["pair"]["B2"], pid
            )
    require(len(result) == len(tree["points"]), "partial run")
    return dict(rows=result, packets=packets, counts=summarize(result))


def build(raw, dest):
    tree, _ = contract()
    files, _ = records()
    review = {}
    for name in ("run1", "run2"):
        src = dest / (name + ".json")
        item = inspect_run(raw / name, load(src), tree, files)
        item["sha256"] = digest(src)
        review[name] = item
        print(name, item["counts"], flush=True)
    body = json.dumps(review, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    safe(body.encode(), "trace-review.json")
    (dest / "trace-review.json").write_text(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_runs", type=Path)
    parser.add_argument("publication", type=Path)
    args = parser.parse_args()
    build(args.private_runs, args.publication)
