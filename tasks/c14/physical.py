"""Place the digital block and verify the manufactured metal-link tile."""

from pathlib import Path
import re

from .common import ContractError, run, sha_file
from .eda import PDK
from .intake import METAL_NAMES


SPLICE_SITES = 70
SPARES = SPLICE_SITES - len(METAL_NAMES)
SITE = "unithd"


def _technology(pdk):
    return [
        f"read_lef {{{pdk / 'techlef/sky130_fd_sc_hd__nom.tlef'}}}",
        f"read_lef {{{pdk / 'lef/sky130_fd_sc_hd.lef'}}}",
        f"read_liberty {{{pdk / PDK[0]}}}",
    ]


def _run_openroad(commands, work, filename, timeout):
    tcl = work / (filename + ".tcl")
    tcl.write_text("\n".join([*commands, "exit", ""]))
    status, log = run(["openroad", "-no_init", "-exit", "-threads", "4", tcl],
                      work, check=False, timeout=timeout, output=work / (filename + ".log"))
    if status or re.search(r"^\[ERROR", log, re.M):
        raise ContractError("route", f"OpenROAD failed in {filename}\n" + log[-2400:])


def place_datapath(synthesis, public, pdk, work, *, detail=False):
    work.mkdir(parents=True, exist_ok=True)
    commands = [
        *_technology(pdk),
        f"read_verilog {{{synthesis['datapath']}}}",
        "link_design helios_datapath",
        f"read_sdc {{{public / 'eda' / 'helios_50mhz.sdc'}}}",
        "initialize_floorplan -utilization 32 -aspect_ratio 1 -core_space 8 -site " + SITE,
        "make_tracks",
        "place_pins -hor_layers met3 -ver_layers met2",
        "set_wire_rc -signal -layer met2",
        "set_wire_rc -clock -layer met3",
        "set_routing_layers -signal met1-met4 -clock met2-met5",
        "repair_tie_fanout sky130_fd_sc_hd__conb_1/HI",
        "repair_tie_fanout sky130_fd_sc_hd__conb_1/LO",
        "global_placement -density 0.52",
        "estimate_parasitics -placement",
        "repair_design -max_wire_length 135 -slew_margin 10 -cap_margin 10",
        "clock_tree_synthesis -buf_list {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 "
        "sky130_fd_sc_hd__clkbuf_8} -root_buf sky130_fd_sc_hd__clkbuf_8 -sink_clustering_enable -repair_clock_nets",
        "set_propagated_clock [all_clocks]",
        "detailed_placement",
        f"write_db {{{work / 'placed.odb'}}}",
        f"write_def {{{work / 'placed.def'}}}",
        f"global_route -guide_file {{{work / 'route.guide'}}} -congestion_iterations 30",
    ]
    if detail:
        commands.extend(_detail(work, pdk))
    else:
        commands.extend([
            f"estimate_parasitics -global_routing -spef_file {{{work / 'route.spef'}}}",
            f"write_verilog {{{work / 'routed.v'}}}",
        ])
    _run_openroad(commands, work, "datapath-route", 540)
    return work / "route.spef"


def detail_datapath(pdk, baseline, work, *, timeout=1800):
    work.mkdir(parents=True, exist_ok=True)
    commands = [
        f"read_db {{{baseline}}}",
        f"read_liberty {{{pdk / PDK[0]}}}",
        "foreach net [[ord::get_db_block] getNets] {",
        "  if {[$net getSigType] in {POWER GROUND} && ![llength [$net getBTerms]] "
        "&& ![llength [$net getITerms]]} { odb::dbNet_destroy $net }",
        "}",
        "set_routing_layers -signal met1-met5 -clock met2-met5",
        f"global_route -guide_file {{{work / 'route.guide'}}} -congestion_iterations 30",
        *_detail(work, pdk),
    ]
    _run_openroad(commands, work, "datapath-detail", timeout)
    return work / "route.spef"


def _detail(work, pdk):
    return [
        f"detailed_route -output_drc {{{work / 'drc.rpt'}}} -droute_end_iter 36",
        f"write_def {{{work / 'routed.def'}}}",
        f"write_verilog {{{work / 'routed.v'}}}",
        f"write_db {{{work / 'routed.odb'}}}",
        f"extract_parasitics -ext_model_file {{{pdk / 'rcx_patterns.rules'}}}",
        f"write_spef {{{work / 'route.spef'}}}",
    ]


def _tile_verilog(straps):
    ports = [f"site_{i:03}" for i in range(SPLICE_SITES)]
    text = ["module helios_links(" + ", ".join(ports) + ");",
            "output " + ", ".join(ports) + ";",
            "wire rail_0, rail_1;",
            "sky130_fd_sc_hd__conb_1 rails (.HI(rail_1), .LO(rail_0));"]
    for i, port in enumerate(ports):
        val = straps[METAL_NAMES[i]] if i < len(METAL_NAMES) else i % 2
        text.append(f"sky130_fd_sc_hd__buf_1 pad_{i:03} (.A(rail_{val}), .X({port}));")
    return "\n".join([*text, "endmodule", ""])


def route_links(pdk, out, straps, baseline=None):
    out.mkdir(parents=True, exist_ok=True)
    out = Path(out)
    if baseline is None:
        netlist = out / "links.v"
        netlist.write_text(_tile_verilog(straps))
        tcl = [
            *_technology(pdk),
            f"read_verilog {{{netlist}}}",
            "link_design helios_links",
            "initialize_floorplan -die_area {0 0 148 94} -core_area {4 6 144 88} -site " + SITE,
            "make_tracks",
            "place_pins -hor_layers met3 -ver_layers met2",
            "global_placement -density 0.20 -skip_io",
            "detailed_placement",
        ]
    else:
        tcl = [f"read_db {{{baseline}}}", "set block [ord::get_db_block]"]
        for n, key in enumerate(METAL_NAMES):
            tcl.extend([
                f"set pin [[$block findInst pad_{n:03}] findITerm A]",
                "$pin disconnect",
                f"$pin connect [$block findNet rail_{straps[key]}]",
            ])
    tcl.extend([
        f"write_db {{{out / 'socket-layout.odb'}}}",
        f"write_def {{{out / 'socket-layout.def'}}}",
        "set_routing_layers -signal met1-met4",
        f"global_route -guide_file {{{out / 'route.guide'}}}",
        *_detail(out, pdk),
    ])
    _run_openroad(tcl, out, "metal-route", 240)
    conns, components = def_inventory(out / "routed.def")
    drc = (out / "drc.rpt").read_text()
    violations = len(re.findall(r"(?mi)^violation type:", drc))
    return {"drc_violations": violations, "cells": components, "connectivity": conns,
            "placement": sha_file(out / "socket-layout.def"), "parasitics": sha_file(out / "route.spef"),
            "sites": SPLICE_SITES, "spare_sites": SPARES}


def def_inventory(path):
    text = Path(path).read_text()
    component_text = re.search(r"\bCOMPONENTS\s+\d+\s*;(.*?)END COMPONENTS", text, re.S)
    net_text = re.search(r"\bNETS\s+\d+\s*;(.*?)END NETS", text, re.S)
    if not component_text or not net_text:
        raise ContractError("def", "OpenROAD DEF is missing its physical component and net listings")
    cells = {}
    for name, typ, x, y, orient in re.findall(
            r"-\s+(\S+)\s+(\S+)\s+\+\s+(?:PLACED|FIXED|COVER)\s+\(\s*(\d+)\s+(\d+)\s*\)\s+(\w+)",
            component_text[1]):
        cells[name] = [typ, int(x), int(y), orient]
    conns = {}
    for obj in net_text[1].split(";"):
        head = re.search(r"-\s+(\S+)", obj)
        if head:
            edges = obj[head.end():].split("+", 1)[0]
            conns[head[1]] = sorted([".".join(item) for item in re.findall(r"\(\s*(\S+)\s+(\S+)\s*\)", edges)])
    return conns, cells


def metal_audit(before, after):
    same = before["cells"] == after["cells"] and len(after["cells"]) == SPLICE_SITES + 1
    alterations = {}
    for rail in ("rail_0", "rail_1"):
        left = set(before["connectivity"].get(rail, ()))
        right = set(after["connectivity"].get(rail, ()))
        alterations[rail] = sorted(left ^ right)
    moved = set().union(*[set(val) for val in alterations.values()])
    allowed = {f"pad_{n:03}.A" for n in range(len(METAL_NAMES))}
    other = lambda inventory: {k: v for k, v in inventory["connectivity"].items()
                              if k not in ("rail_0", "rail_1")}
    legal = same and moved <= allowed and other(before) == other(after) and after["drc_violations"] == 0
    return {"legal": legal, "change": len(moved) / SPLICE_SITES,
            "contacts_moved": sorted(moved), "unmoved_site_count": SPLICE_SITES - len(moved)}
