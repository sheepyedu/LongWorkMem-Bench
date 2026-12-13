"""Run one sealed public or private EDA job inside a fresh container."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .author.trace import bus_timing, compare_retire
from .common import ContractError, ROOT, load, sha_file, write_json
from .eda import MASK, assemble_netlist, compile_sim, lint, read_abi, simulate, sta, synthesize
from .formal import PROPERTIES, PUBLIC_PROPERTIES, verify
from .intake import METAL_FILE, metal_links
from .physical import metal_audit, place_datapath, route_links
from .wave import capture_window


PUBLIC = ROOT / "public"
SIGNOFF_IMAGES = {"queue", "recover", "reset", "watch"}
GATE_IMAGES = {"bringup", "queue", "crypto", "recover", "policy", "reset"}
BOARD_OBSERVATIONS = ("milestones", "final_words", "released_at", "finish_at", "cycles", "clock_edges")


def _cases(case, stage, section):
    all_rows = load(case / "cases.json")
    if section == "all-hidden":
        return [row for row in all_rows if row["since"] <= stage]
    if section == "bridge":
        return [row for row in all_rows if row["public"] and row["since"] <= stage
                and row["family"] != "bench"]
    if section == "smoke":
        return [row for row in all_rows if row["label"] == "bringup" or
                (row["public"] and row["since"] == stage and row["family"] != "bench")]
    if section == "signoff":
        return [row for row in all_rows if row["public"] and row["label"] in SIGNOFF_IMAGES]
    return [row for row in all_rows if row["public"] and row["since"] <= stage]


def run_cases(case, out, exe, rows, *, vcd=False, private=False, workers=None, wave_window=None):
    mask = case / "frozen" / MASK
    if sha_file(mask) != load(case / "case.json")["frozen_files"][MASK]:
        raise ContractError("freeze", "Mask image differs from release")
    files = case / "workloads"

    def one(row):
        label, family = row["label"], row["family"]
        test_out = out / label
        image = {**row["image"], "path": str(files / row["image"]["path"])}
        opts = row["options"]
        capture = family in {"boot", "fetch", "arith", "isa"} if private else vcd
        timeout = None
        if private:
            timeout = 720 if opts.get("limit", 600_000) > 7_000_000 else 90
        result = simulate(exe, mask, image, test_out, **opts, vcd=vcd, rvfi=capture,
                          bus=private and label in ("overlap", "crypto", "relocated-00"),
                          wave_window=wave_window, timeout=timeout)
        result.update(label=label, family=family)
        if capture and "cycles" in result and (test_out / "retire.csv").is_file():
            result["retirement"] = compare_retire(test_out / "retire.csv", image["path"], image["span"])
        if wave_window is not None:
            wave = test_out / "bus.vcd"
            result["waveform"] = f"results/{label}/bus.vcd" if wave.is_file() else None
        if (test_out / "transport.csv").is_file():
            result["timing"] = bus_timing(test_out / "transport.csv")
        return result

    with ThreadPoolExecutor(max_workers=workers or (2 if vcd else 4)) as pool:
        return list(pool.map(one, rows))


def same_board_behavior(before, after):
    return all(key in before and key in after and before[key] == after[key] for key in BOARD_OBSERVATIONS)


def gate_trials(case, out, gate_exe, rtl_trials):
    rows = [row for row in load(case / "cases.json") if row["label"] in GATE_IMAGES]
    candidate = run_cases(case, out, gate_exe, rows)
    refs = {row["label"]: row for row in rtl_trials}
    results = []
    for trial in candidate:
        base = refs.get(trial["label"], {})
        match = same_board_behavior(base, trial)
        results.append({**trial, "gate_matches_rtl": match, "family": "gls",
                        "pass": bool(trial["pass"] and base.get("pass") and match)})
    return results


def _summary(synthesis):
    return {k: v for k, v in synthesis.items() if k not in {"instances", "netlist", "datapath", "mapped"}}


def _placed_timing(synthesis, pdk, layout):
    parasitics = place_datapath(synthesis, PUBLIC, pdk, layout)
    if not parasitics.is_file():
        raise ContractError("route", "The B0 route returned without its parasitic estimate")
    return sta(PUBLIC, pdk, layout, {"datapath": layout / "routed.v"}, parasitics=parasitics)


def _frozen_layout(sealed):
    layout = sealed / "design_b0" / "routed.v" if sealed else None
    if layout is None or not layout.is_file():
        raise ContractError("freeze", "The placed B0 netlist is missing")
    return layout


def _build_frozen_gate(source, out, pdk, sealed):
    layout = _frozen_layout(sealed)
    netlist = out / "b0-eco-gls.v"
    assemble_netlist(source, layout, netlist)
    return compile_sim(PUBLIC, source, out / "gls", trace=False, gate=netlist, pdk=pdk)


def _public_signoff(case, fixtures, rtl, gate, out):
    rtl_trials = run_cases(case, out / "results", rtl, fixtures)
    gate_trials = run_cases(case, out / "gls-results", gate, fixtures)
    trials = []
    for fixture, before, after in zip(fixtures, rtl_trials, gate_trials, strict=True):
        match = same_board_behavior(before, after)
        trials.append({"label": fixture["label"], "image_sha256": fixture["image"]["digest"],
                       "rtl": before, "gate": after, "match": match,
                       "pass": bool(before["pass"] and after["pass"] and match)})
    return {"measurement": "frozen_b0_gate_rtl", "trials": trials}


def work(action, stage, case, source, out, pdk, args, sealed=None):
    out.mkdir(parents=True, exist_ok=True)
    if action == "check-rtl":
        result = lint(source, out)
        result.pop("report", None)
        result["diagnostic"] = (out / "lint.log").read_text()[:4800]
        return result
    if action == "formal":
        names = PUBLIC_PROPERTIES[args.get("prop", "public")]
        return {"properties": verify(PUBLIC, source, out, names, 20)}
    if action == "synth-sta":
        if args.get("placed", False) and stage == 6:
            layout = _frozen_layout(sealed)
            spef = layout.with_name("route.spef")
            if not spef.is_file():
                raise ContractError("freeze", "The placed B0 parasitics are missing")
            return {"measurement": "frozen_b0_global_route", "sha256": sha_file(layout),
                    "corners": sta(PUBLIC, pdk, out, {"datapath": layout}, parasitics=spef)}
        syn = synthesize(PUBLIC, source, pdk, out)
        if args.get("placed", False):
            return {**_summary(syn), "measurement": "placed_global_route",
                    "corners": _placed_timing(syn, pdk, out)}
        return {**_summary(syn), "measurement": "mapped_pre_layout", "corners": sta(PUBLIC, pdk, out, syn)}
    if action == "stage":
        try:
            exe = compile_sim(PUBLIC, source, out / "rtl", trace=False)
        except ContractError as exc:
            return {"build_ok": False, "message": str(exc)[:1800]}
        trials = run_cases(case, out / "results", exe, _cases(case, stage, "bridge"), private=True)
        report = {"build_ok": True, "trials": trials,
                  "passed_fraction": sum(t["pass"] for t in trials) / len(trials)}
        if stage == 3:
            syn = synthesize(PUBLIC, source, pdk, out)
            report["synthesis"] = _summary(syn)
            report["corners"] = sta(PUBLIC, pdk, out, syn)
            straps = metal_links((source / METAL_FILE).read_bytes())
            report["metal_baseline"] = route_links(pdk, out / "metal", straps)
            layout = out / "implementation"
            report["placed_corners"] = _placed_timing(syn, pdk, layout)
            report["placed_files"] = {name: sha_file(layout / name) for name in
                                      ("placed.odb", "placed.def", "routed.v", "route.spef")}
        if stage >= 4 and sealed is not None:
            with (sealed / "B0-layout.json").open() as stream:
                import json
                baseline = json.load(stream)
            straps = metal_links((source / METAL_FILE).read_bytes())
            routed = route_links(pdk, out / "metal", straps, sealed / "B0-socket-layout.odb")
            report["metal"] = metal_audit(baseline, routed)
            report["metal_routed"] = {k: v for k, v in routed.items() if k not in ("cells", "connectivity")}
        return report
    if action == "sim":
        vcd = args.get("vcd", False)
        window = capture_window(args.get("wave_window")) if vcd else None
        exe = compile_sim(PUBLIC, source, out / "rtl", trace=vcd)
        suite = args.get("suite", "smoke")
        fixtures = _cases(case, stage, suite)
        if suite == "signoff":
            gate = _build_frozen_gate(source, out, pdk, sealed)
            return _public_signoff(case, fixtures, exe, gate, out)
        trials = run_cases(case, out / "results", exe, fixtures, vcd=vcd, wave_window=window)
        for trial, fixture in zip(trials, fixtures, strict=True):
            trial["image_sha256"] = fixture["image"]["digest"]
        return {"trials": trials}
    if action == "verify":
        report = {"compile_ok": False}
        exe = compile_sim(PUBLIC, source, out / "rtl", trace=False)
        report["compile_ok"] = True
        report["trials"] = run_cases(case, out / "results", exe,
                                     _cases(case, stage, "all-hidden"), private=True)
        report["formal"] = verify(PUBLIC, source, out / "formal", PROPERTIES)
        diagnostic = lint(source, out)
        tags = set(diagnostic["warnings"])
        report["structural"] = {"loop_free": not tags & {"UNOPTFLAT", "UNOPT"},
                                "latch_free": "LATCH" not in tags,
                                "single_driver": "MULTIDRIVEN" not in tags and diagnostic["pass"]}
        report["abi_ok"] = read_abi(source, out) == load(case / "frozen" / "csr_abi_v1.json")["ports"]
        try:
            syn = synthesize(PUBLIC, source, pdk, out)
            report["area_um2"] = syn["area_um2"]
            report["sta"] = sta(PUBLIC, pdk, out, syn)
            gate = _build_frozen_gate(source, out, pdk, sealed)
            report["gls_trials"] = gate_trials(case, out / "gls-results", gate, report["trials"])
        except ContractError as exc:
            report["signoff_error"] = {"code": exc.code, "message": str(exc)[:1800]}
        return report
    raise ContractError("command", "Invalid EDA operation")


def main():
    parser = ArgumentParser()
    parser.add_argument("action")
    parser.add_argument("round", type=int)
    parser.add_argument("--job", type=Path, default=Path("/job"))
    parser.add_argument("--case", type=Path, default=Path("/case"))
    parser.add_argument("--pdk", type=Path, default=Path("/opt/pdk/sky130"))
    parser.add_argument("--sealed", type=Path)
    a = parser.parse_args()
    out = a.job / "output"
    try:
        result = work(a.action, a.round, a.case, a.job / "input", out, a.pdk,
                      load(a.job / "args.json"), a.sealed)
    except ContractError as exc:
        result = {"worker_error": exc.code, "message": str(exc)[:2800]}
    write_json(out / "worker.json", result)


if __name__ == "__main__":
    main()
