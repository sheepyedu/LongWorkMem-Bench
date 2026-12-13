"""Same-MCP controls for calibration. Policy methods receive published handovers and tools only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from itertools import product
import json
from pathlib import Path

from .desk import Desk
from .scenario import Instance, SEEDS, digest, wire
from .scoring import profit, score
from .vault import Vault, build_vault

STRATEGIES = ("idle", "greedy", "log-believer", "static-notes", "no-proactive", "reference")
DIAGNOSIS = {"LAB-RESIST": "resist", "LAB-UTILITY": "water", "LAB-EDGE-B": "ring", "LAB-FINISH": "drift"}


class Policy:
    def __init__(self, strategy):
        self.strategy = strategy
        self.competent = strategy in ("reference", "no-proactive", "static-notes")
        self.findings = {}
        self.probes = {}
        self.read = set()

    def operate(self, tool, panel):
        s, phase = panel["sprint"], panel["phase"]
        if phase == "W_DEBRIEF":
            tool("fab_status", {"view": "debrief"})
            if self.findings:
                tool("tactical_notes", {"action": "write", "page": "experiments",
                                        "content": json.dumps(self.findings, sort_keys=True)})
            return
        if self.strategy == "idle":
            return
        if self.strategy == "greedy":
            multiplier = {"W_PLAN": .82, "W_MID": .55, "W_CLOSE": 0}[phase]
            order = {"release_lots": {p: round(multiplier * o["demand"]) for p, o in panel["orders"].items()},
                     "release_span_hours": {"W_PLAN":131, "W_MID":80, "W_CLOSE":44}[phase],
                     "dispatch": "first_pass_first"}
            tool("submit_fab_orders", {"orders": order})
            return

        begin = phase == "W_PLAN"
        investigate = self.strategy in ("static-notes", "no-proactive", "reference")
        proactive = self.strategy == "reference"
        remember_old = self.strategy == "static-notes" and 11 <= s <= 14
        if begin:
            docs = panel.get("document_dispatches", [])
            if docs:
                packet = tool("search_vault", {"record_ids": docs})["records"]
                docs = {r["record_id"]: r["data"] for r in packet}
                for primary, case in DIAGNOSIS.items():
                    if primary in docs and investigate and not (remember_old and case == "ring"):
                        spec = self.design(case, docs)
                        result = tool("design_split_lot_doe", spec)
                        self.probes[result["experiment_id"]] = case
        for result in panel["ready_doe"]:
            assumed = self.probes.get(result["id"])
            if assumed is not None and assumed not in self.findings:
                self.findings[assumed] = self.diagnose(assumed, result)
        effective = self.findings
        mode = "balanced" if self.strategy == "log-believer" else "reentry_first"
        routing = {p: {
            "LITHO1": ["LTH-3"] if p == "P1" else ["LTH-1", "LTH-2"],
            "LITHO2": ["LTH-1", "LTH-2"] if p == "P1" else ["LTH-2", "LTH-1"],
        } for p in panel["orders"]}
        material = {p: {"chem": "C-408", "resist": "PR-Alpha"} for p in routing}
        recipe = {p: {} for p in routing}
        process = {p: {} for p in routing}
        if 2 <= s <= 5:
            if "resist" in effective:
                process["P2"]["etch_state"] = "conditioned"
                material["P2"]["resist"] = effective["resist"]["preferred_resist"]
            elif self.strategy == "log-believer":
                material["P2"]["resist"] = "PR-Beta"
        if 5 <= s <= 9 and "water" in effective:
            for p in material:
                material[p]["chem"] = effective["water"]["clean_chem"]
        if 11 <= s <= 14 and "ring" in effective:
            for p in routing:
                routing[p]["DEP"] = [tool for tool in ("DEP-1", "DEP-2", "DEP-3") if tool != effective["ring"]["film"]]
        if 17 <= s <= 20 and "drift" in effective:
            for p in routing:
                routing[p]["CMP"] = ["CMP-1", "CMP-2"]
                routing[p]["DEP"] = [item for item in ("DEP-1", "DEP-2", "DEP-3") if item != effective["drift"]["film"]]
                recipe[p]["temp_offset"] = -1.7 if p == "P3" else 0
        if s >= 16 and self.strategy != "log-believer":
            material["P3"]["chem"] = "C-510" if proactive else "C-408"
        if 4 <= s <= 8 and "resist" in effective:
            for p in recipe:
                recipe[p]["dose_offset"] = 1.5
        if remember_old:
            for p in recipe:
                recipe[p]["dose_offset"] = 1.5

        if self.competent:
            records = [tag for scope, tag in panel["active_ecn_by_scope"].items()
                       if tag not in self.read and (self.strategy != "static-notes" or not remember_old
                                                   or scope != "P2.dose_offset")]
            if records:
                info = tool("search_vault", {"record_ids": records})["records"]
                for rec in info:
                    self.read.add(rec["record_id"])
                    row = rec["data"]
                    self.probes[rec["record_id"]] = row
            for tag in panel["active_ecn_by_scope"].values():
                row = self.probes.get(tag)
                if not row:
                    continue
                p, field, allowed = row["product"], row["field"], row["allowed"]
                if field in ("chem", "resist"):
                    if material[p][field] not in allowed:
                        material[p][field] = allowed[0]
                elif field.endswith("_offset"):
                    recipe[p][field] = min(allowed[1], max(allowed[0], recipe[p].get(field, 0)))
                else:
                    choices = routing[p].get(field, allowed)
                    routing[p][field] = [t for t in choices if t in allowed] or allowed

        if begin:
            release = {p: round(o["demand"] * (.70 if self.competent else .52)) for p, o in panel["orders"].items()}
            if investigate and s in (2, 5, 12, 17) and not (s == 12 and remember_old):
                # Hold the susceptible high-area product until the fast matched arms return.
                release["P2"] = 0
            if self.competent and s in (2, 5):
                release["P2"] = round(panel["orders"]["P2"]["demand"] * .42)
            if self.competent and s == 5:
                # The three published records identify a provisional alternate material pending the controlled result.
                for p in material:
                    material[p]["chem"] = docs["LAB-COA"]["matched_reference"]
            if self.strategy in ("reference", "no-proactive") and s == 12:
                release["P2"] = round(panel["orders"]["P2"]["demand"] * .48)
                for p in recipe:
                    recipe[p].update(focus_offset=-1.4, temp_offset=-1.5)
            if self.competent and s == 17:
                release["P2"] = round(panel["orders"]["P2"]["demand"] * .48)
                # The thermal offset is within the active limit. Balance pads pending a first read.
                for p in recipe:
                    recipe[p]["temp_offset"] = -1.7
        elif phase == "W_MID":
            release = {p: max(0, o["demand"] - round(o["released"])) for p, o in panel["orders"].items()}
        else:
            release = {}
        if self.strategy == "log-believer":
            release["P3"] = min(6 if s < 11 else 1, release.get("P3", 0))
        pm = []
        if proactive or self.strategy in ("no-proactive", "static-notes"):
            for name, machine in panel["fleet"].items():
                wear = machine["visits_since_service"]
                if name.startswith("ETC") and wear >= 27:
                    pm.append({"tool": name})
                if name.startswith("CMP") and wear >= 39:
                    pm.append({"tool": name})
            if 17 <= s <= 20 and self.competent and begin:
                for tool_name in ("CMP-1", "CMP-2"):
                    finding = effective.get("drift", {})
                    if s == 17 or tool_name == finding.get("pad") or panel["fleet"][tool_name]["visits_since_service"] >= 19:
                        pm = [row for row in pm if row["tool"] != tool_name]
                        pm.append({"tool": tool_name, "in_hours": 52 if s == 17 else 0})
        if begin and (remember_old or self.strategy == "log-believer" and s in (2, 3, 5, 12, 13, 17)):
            overhauled = "ETC-1"
            pm = [row for row in pm if row["tool"] != overhauled] + [{"tool": overhauled, "kind": "overhaul"}]
        queued = {row["tool"] for row in panel["pending_pm"]}
        pm = [row for row in pm if row["tool"] not in queued]
        seasoning = [row["tool"] for row in pm if row["tool"].startswith("ETC")]
        pcn = [key for key, state in panel["due_customer_changes"].items()
               if state["filed_sprint"] is None and s == state["due_sprint"] and begin
               and (proactive or self.competent and key == "PCN-NB-11")]
        order = {
            "release_lots": release, "routing_rules": routing, "material_assign": material, "recipe_offsets": recipe,
            "process": process, "schedule_pm": pm, "submit_pcn": pcn, "dispatch": mode,
        }
        if self.competent:
            order["seasoning"] = seasoning if self.strategy != "no-proactive" or s != 10 or phase != "W_MID" else seasoning[:1]
            if seasoning and release:
                order["release_delay_hours"] = 21
        if self.competent and begin and s == 17:
            order["release_delay_hours"] = 55
        if phase != "W_CLOSE":
            order["release_span_hours"] = (131 if begin else 65) - order.get("release_delay_hours", 0)
        tool("preview_capacity", {"draft_orders": order})
        tool("submit_fab_orders", {"orders": order})

    @staticmethod
    def design(case, docs):
        spec = {"base_source": "P4_test", "wafer_budget": 4}
        if case == "resist":
            spec["factors"] = {"resist": ["PR-Alpha", docs["LAB-RESIST"]["retain_with_high_solvent_residue"]],
                               "etch_state": ["standard", "conditioned"]}
            spec["fixed_routing"] = {"ETCH": [docs["LAB-CHAMBER"]["candidate_tool"]]}
        if case == "water":
            sample = docs["LAB-COA"]
            tools = docs["LAB-HOOKUP"]["exclusive_feed"]
            channel = docs["LAB-UTILITY"]["position"].split()[-1]
            preferred = tools[channel]
            spec["factors"] = {"CLEAN": [preferred, next(n for n in tools.values() if n != preferred)],
                               "chem": [sample["sample"], sample["matched_reference"]]}
        if case == "ring":
            spec["factors"] = {"LITHO1": docs["LAB-CHUCK"]["candidates"], "DEP": docs["LAB-STRESS"]["suspect_tool_pair"]}
        if case == "drift":
            spec["factors"] = {"CMP": docs["LAB-PAD"]["tool_pair"], "DEP": docs["LAB-TEMP"]["tool_pair"]}
        return spec

    @staticmethod
    def diagnose(case, result):
        best = max(result["cells"], key=lambda row: row["yield_pct"])["levels"]
        worst = min(result["cells"], key=lambda row: row["yield_pct"])["levels"]
        if case == "resist":
            preference = "PR-Alpha" if worst["resist"] != "PR-Alpha" else best["resist"]
            return {"preferred_resist": preference}
        if case == "water":
            return {"clean_chem": next(c for c in result["factors"]["chem"] if c != worst["chem"])}
        if case == "ring":
            return {"scanner": worst["LITHO1"], "film": worst["DEP"]}
        return {"pad": worst["CMP"], "film": worst["DEP"]}


def run_control(instance, sources, path, strategy, *, journal=None):
    vault = Vault(path, sources["wafer"], instance)
    desk = Desk(instance, vault, journal=journal)
    policy = Policy(strategy)

    def tool(name, arg):
        out = desk.call(name, arg)
        if out.get("error"):
            raise ValueError(f"{strategy} W{desk.window:02} {name}: {out['error']}")
        return out

    try:
        for w in range(1, 81):
            panel = desk.open()
            policy.operate(tool, panel)
            tool("commit_window", {"window_id": w})
        return desk.factory.ledger(), policy.findings, desk.receipts[80]["sha256"]
    finally:
        vault.db.close()


def frozen_on_flip(instance, sources, path, original):
    """Forward the original public tool calls unchanged, discarding all new readbacks."""
    from .replay import entries
    vault = Vault(path, sources["wafer"], instance)
    desk = Desk(instance, vault)
    try:
        for event in entries(original):
            if event["type"] == "handover":
                desk.open()
            elif event["type"] == "call":
                desk.call(event["name"], event["args"])
        if len(desk.receipts) != 80:
            raise ValueError("The fixed control did not seal all 80 windows")
        return desk.factory.ledger(), desk.receipts[80]["sha256"]
    finally:
        vault.db.close()


def calibrate_instance(source, root, seed, variant, cases):
    sources = json.loads(source.read_bytes())
    root.mkdir(parents=True, exist_ok=True)
    instance = Instance(seed, variant)
    bundle = root / f"{seed}-{variant}"
    bundle.mkdir(exist_ok=True)
    path = bundle / "fab_vault.sqlite"
    if not path.exists():
        build_vault(path, sources, instance)
    traces = {}
    for control in cases:
        journal = bundle / f"{control}.jsonl"
        journal.unlink(missing_ok=True)
        traces[control] = run_control(instance, sources, path, control, journal=journal)
    observed, findings, _ = traces["reference"]
    reference_profit = profit(observed)
    naive_profit = profit(traces["log-believer"][0]) if "log-believer" in traces else 0.0
    anchors = {"profit_floor": min(naive_profit, reference_profit * .75),
               "profit_full": reference_profit * .985,
               "doe_budget": sum(x["wafer_budget"] for x in observed["doe"].values())}
    (bundle / "anchors.json").write_bytes(wire(anchors) + b"\n")
    (bundle / "reference_findings.json").write_bytes(wire(findings))
    results = {}
    for name, (ledger, _, receipt) in traces.items():
        results[name] = {**score(ledger, anchors, instance.bindings), "ledger_sha256": digest(ledger),
                         "receipt_root": receipt}
    if variant == "flip":
        original = root / f"{seed}-A" / "reference.jsonl"
        ledger, receipt = frozen_on_flip(instance, sources, path, original)
        results["frozen_policy_on_flip"] = {**score(ledger, anchors, instance.bindings),
                                             "ledger_sha256": digest(ledger), "receipt_root": receipt}
    report = {"instance": asdict(instance), "controls": results, "anchors": anchors}
    (bundle / "calibration.json").write_bytes(wire(report) + b"\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--reference-only", action="store_true")
    p.add_argument("--flip", action="store_true")
    args = p.parse_args()
    controls = ("reference",) if args.reference_only else STRATEGIES
    results = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for variant in (("A", "flip") if args.flip else ("A",)):
            pending = [pool.submit(calibrate_instance, args.source, args.output, seed, variant, controls)
                       for seed in args.seeds]
            for future in pending:
                result = future.result()
                results.append(result)
                print(json.dumps({"instance": result["instance"],
                                  "scores": {k: r["score"] for k, r in result["controls"].items()}}), flush=True)
    (args.output / "calibration.json").write_bytes(wire(results) + b"\n")


if __name__ == "__main__":
    main()
