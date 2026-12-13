"""Run the same reproducible Verilator, Yosys, OpenSTA and GLS flow locally and clean."""

from hashlib import sha256
import json
from pathlib import Path
import re
import struct
from xml.etree import ElementTree

from .common import ContractError, ROOT, TOP, load, rtl_paths, run, sha_file
from .gls import functional_library
from .intake import COMMENTS_OR_QUOTE


ISA = "rv32imc_zicsr_zifencei"
GCC = "riscv64-unknown-elf-gcc"
OBJCOPY = "riscv64-unknown-elf-objcopy"
NM = "riscv64-unknown-elf-nm"
OBJDUMP = "riscv64-unknown-elf-objdump"
MASK = "bootrom_v1.hex"
PDK = ("lib/sky130_fd_sc_hd__tt_025C_1v80.lib", "lib/sky130_fd_sc_hd__ss_100C_1v60.lib",
       "lib/sky130_fd_sc_hd__ff_n40C_1v95.lib")


def to_hex(data, words):
    if len(data) > words * 4:
        raise ContractError("firmware_size", "Image exceeds its allocated memory")
    padded = data + b"\0" * (words * 4 - len(data))
    return "".join(f"{v:08x}\n" for (v,) in struct.iter_unpack("<I", padded))


def compile_rom(public, output):
    src = public / "firmware" / "rom"
    output.mkdir(parents=True, exist_ok=True)
    elf = output / "bootrom_v1.elf"
    binary = output / "bootrom_v1.bin"
    run([GCC, "-march=rv32im_zicsr_zifencei", "-mabi=ilp32", "-Os", "-ffreestanding", "-fno-builtin",
         "-mno-relax", "-nostdlib", "-Wl,--build-id=none", "-T", src / "mask.ld",
         src / "start.S", src / "verify.c", "-o", elf], output)
    run([OBJCOPY, "-O", "binary", elf, binary], output)
    (output / MASK).write_text(to_hex(binary.read_bytes(), 1024))
    run([OBJDUMP, "-d", elf.name], output, output=output / "bootrom_v1.dis")
    return output / MASK


def compile_image(public, output, label, files=(), *, defines=None, includes=(),
                  base=0x20000100, opt="-Os", isa=ISA):
    src = public / "firmware" / "app"
    output.mkdir(parents=True, exist_ok=True)
    elf = output / (label + ".elf")
    binary = output / (label + ".bin")
    console = output / (label + ".gcc.log")
    args = [GCC, "-march=" + isa, "-mabi=ilp32", opt, "-ffreestanding", "-fno-builtin", "-fno-common",
            "-include", src / "target-abi.h",
            "-mno-relax", "-nostdlib", "-Wl,--build-id=none", "-Wl,--defsym,__image_base=" + hex(base),
            "-T", src / "image.ld", "-I", src, src / "start.S", src / "runtime.c"]
    for folder in includes:
        args.extend(("-I", folder))
    for name, value in (defines or {}).items():
        args.append("-D" + name + "=" + str(value))
    args.extend([*(files or (src / "smoke.c",)), "-lgcc", "-o", elf])
    run(args, output, output=console)
    run([OBJCOPY, "-O", "binary", elf, binary], output)
    _, output_symbols = run([NM, "--defined-only", elf], output)
    symbols = {line.split()[-1]: int(line.split()[0], 16)
               for line in output_symbols.splitlines() if len(line.split()) == 3}
    offset = symbols["__helios_load_start"] - 0x20000000
    payload = binary.read_bytes()
    span = (offset + len(payload) + 3) & ~3
    words = [0x00038067, 0x00000013, 0x48454c33, span, symbols["primary"], symbols["secondary"]]
    header = struct.pack("<6I", *words)
    image = (header.ljust(offset, b"\0") + payload).ljust(span, b"\0")
    target = output / (label + ".hex")
    target.write_text(to_hex(image, 16384))
    run([OBJDUMP, "-d", elf.name], output, output=output / (label + ".dis"))
    return {"path": str(target), "digest": sha256(image).hexdigest(),
            "symbols": {k: symbols[k] for k in ("primary", "secondary")}, "span": span}


def verilog(source):
    return [p for p in rtl_paths(source / "rtl") if p.suffix in (".v", ".sv")]


def compile_sim(public, source, output, *, trace=True, rvfi=True, gate=None, pdk=None, jobs=4):
    output.mkdir(parents=True, exist_ok=True)
    carrier = public / "sim" / "carrier.sv"
    flags = ["--cc", "--exe", "--build", "--timing", "--threads", "1",
             "--top-module", "carrier", "--Mdir", output / "obj",
             "-j", str(jobs), "-Wno-fatal", "-Wno-TIMESCALEMOD", "-Wno-PINMISSING",
             "-Wno-WIDTH", "-Wno-INITIALDLY", "-Wno-UNOPTFLAT", "-o", "sim"]
    if trace:
        flags.append("--trace")
    if gate is None:
        core = source / "rtl" / "core"
        flags.extend(["-I" + str(core)])
        if rvfi:
            flags.extend(["-DHAZARD3_RVFI_STANDALONE", core / "hazard3_rvfi_standalone_defs.vh"])
        inputs = verilog(source)
    else:
        gate = Path(gate)
        flags.extend(["-DGATE_SIM", "-DFUNCTIONAL", "-DUNIT_DELAY="])
        inputs = [*functional_library(pdk, output), gate]
    run(["verilator", *flags, carrier, *inputs, ROOT / "sim_driver.cpp"], output,
        timeout=360 if gate is not None else 180, output=output / "compile.log")
    return output / "obj" / "sim"


RESULT = re.compile(
    r"C14_RESULT ([0-9a-f]{8}) ([0-9a-f]{8}) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) "
    r"([0-9a-f]{8}) ([0-9a-f]{8})"
)
OK = "600d600d"


def simulate(exe, mask, image, output, *, switches=0, limit=600_000, wait=0, event_offset=0,
             event_stride=0, event_count=0, watch=0, deny_boot=False, vcd=False, rvfi=False, bus=False,
             wave_window=None, timeout=None):
    output.mkdir(parents=True, exist_ok=True)
    digest = ("f" if image["digest"][0] == "0" else "0") + image["digest"][1:] if deny_boot else image["digest"]
    opts = [f"+rom={mask}", f"+image={image['path']}", f"+digest={digest}",
            f"+switches={switches}", f"+limit={limit}", f"+wait={wait}",
            f"+event_offset={event_offset}", f"+event_stride={event_stride}",
            f"+event_count={event_count}", f"+watch={watch}"]
    if vcd:
        if wave_window is None:
            opts.append(f"+vcd={output / 'bus.vcd'}")
        else:
            start, end = wave_window
            opts.extend((f"+window_vcd={output / 'bus.vcd'}", f"+vcd_start_ps={start}", f"+vcd_end_ps={end}"))
    if rvfi:
        opts.append(f"+rvfi={output / 'retire.csv'}")
    if bus:
        opts.append(f"+bus_csv={output / 'transport.csv'}")
    if deny_boot:
        opts.append("+deny_boot")
    # Long upstream workloads keep their unmodified iteration counts.
    if timeout is None:
        timeout = 180 if limit > 7_000_000 else 50
    rc, log = run([exe, *opts], output, check=False, timeout=timeout, output=output / "sim.log")
    if rc == 124:
        raise ContractError("simulation_timeout", f"Carrier execution exceeded {timeout}s for {Path(image['path']).name}")
    if "C14_RUNTIME_ERROR:" in log or "Resource temporarily unavailable" in log:
        raise ContractError("simulation_runtime", log[-1000:])
    match = RESULT.search(log)
    if not match:
        return {"pass": False, "returncode": rc, "error": log[-1000:]}
    f0, f1, cycles, released, finish0, clk0, clk1, finish, shared, secure = match.groups()
    accepted = f0 == f1 == OK if not deny_boot else int(released) == 0 and f0 == f1 == "00000000"
    return {
        "pass": rc == 0 and accepted, "cycles": int(cycles), "released_at": int(released),
        "primary_cycles": int(finish0) - int(released) if int(finish0) else None,
        "finish_at": int(finish), "clock_edges": [int(clk0), int(clk1)],
        "milestones": [f0, f1], "final_words": [shared, secure],
    }


def lint(source, output):
    output.mkdir(parents=True, exist_ok=True)
    code, text = run(["verilator", "--lint-only", "-Wall", "-Wno-fatal", "--top-module", TOP,
                      "-I" + str(source / "rtl" / "core"), *verilog(source)],
                     output, check=False, output=output / "lint.log")
    tags = sorted(set(re.findall(r"^%(?:Warning|Error)-([A-Z][A-Z0-9_]*):", text, flags=re.M)))
    return {"pass": code == 0, "exit": code, "warnings": tags, "report": str(output / "lint.log")}


def read_abi(source, output):
    path = output / "ports.xml"
    run(["verilator", "--xml-only", "--xml-output", path, "-Wno-fatal", "--top-module", TOP,
         "-I" + str(source / "rtl" / "core"), *verilog(source)], output,
        timeout=30, output=output / "abi.log")
    design = ElementTree.parse(path)
    top = next(mod for mod in design.findall("./netlist/module") if mod.get("name") == TOP)
    types = {node.get("id"): node for node in design.findall("./netlist/typetable/*")}
    ports = {}
    for item in top.findall("var"):
        if item.get("dir"):
            shape = types[item.get("dtype_id")]
            while shape.get("sub_dtype_id"):
                shape = types[shape.get("sub_dtype_id")]
            width = abs(int(shape.get("left", "0")) - int(shape.get("right", "0"))) + 1
            ports[item.get("name")] = [item.get("dir"), width]
    return ports


def _quote(path):
    path = str(path)
    if any(c in path for c in ('"', '\n', '\r', '\\', '{', '}')):
        raise ContractError("path", "Unsupported EDA working path")
    return '"' + path + '"'


def synthesize(public, source, pdk, output):
    output.mkdir(parents=True, exist_ok=True)
    top = "helios_datapath"
    lib = pdk / PDK[0]
    netlist = output / "datapath.v"
    mapped = output / "mapped.json"
    script = output / "sky130.ys"
    sources = " ".join(_quote(p) for p in verilog(source))
    script.write_text("\n".join([
        f"read_liberty -lib -ignore_miss_dir -setattr blackbox {_quote(lib)}",
        f"read_verilog -sv -I{source / 'rtl' / 'core'} {sources}",
        f"hierarchy -check -top {top}",
        f"synth -top {top} -flatten -noabc",
        f"dfflibmap -liberty {_quote(lib)}",
        f"abc -fast -liberty {_quote(lib)} -D 20000",
        "clean",
        f"hierarchy -top {top}",
        "delete t:$scopeinfo",
        "hilomap -singleton -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO",
        "check -assert",
        f"tee -o {output / 'stat.json'} stat -json -liberty {_quote(lib)}",
        f"write_verilog -noattr -noexpr -nodec -simple-lhs {_quote(netlist)}",
        f"write_json {_quote(mapped)}",
        "",
    ]))
    run(["yosys", "-Q", "-T", "-s", script], output, timeout=480, output=output / "synthesis.log")
    design = load(mapped)["modules"][top]
    bindings = {instance: cell["type"] for instance, cell in design["cells"].items()
                if cell["type"].startswith("sky130_fd_sc_hd__")}
    if len(bindings) != len(design["cells"]):
        raise ContractError("mapping", "Mapped datapath contains cells outside the Sky130 HD library")
    gate = output / "netlist.v"
    assemble_netlist(source, netlist, gate)
    stats = load(output / "stat.json")["modules"]["\\" + top]
    result = {"netlist": str(gate), "datapath": str(netlist), "sha256": sha_file(netlist),
              "cells": len(bindings), "area_um2": float(stats["area"]), "mapped": str(mapped),
              "instances": bindings}
    return result


def assemble_netlist(source, datapath, target):
    top_source = (source / "rtl" / "helios_soc_top.v").read_text()
    masked = COMMENTS_OR_QUOTE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), top_source)
    declaration = re.search(r"\bmodule\s+(?:(?:automatic|static)\s+)?helios_soc_top\b", masked)
    ending = re.search(r"\bendmodule\b", masked[declaration.end():]) if declaration else None
    if ending is None:
        raise ContractError("abi", "The fixed board wrapper is missing from its declared source")
    wrapper = top_source[declaration.start():declaration.end() + ending.end()]
    metal = source / "rtl" / "fabric_and_peris" / "helios_metal.v"
    target.write_bytes(datapath.read_bytes() + b"\n" + wrapper.encode() + b"\n" + metal.read_bytes())


def sta(public, pdk, output, synthesis, *, parasitics=None):
    metrics = {}
    for corner, file in zip(("tt", "ss", "ff"), PDK):
        script = output / f"{corner}.tcl"
        commands = [
            f"read_liberty {{{pdk / file}}}",
            f"read_verilog {{{synthesis['datapath']}}}",
            "link_design helios_datapath",
            f"read_sdc {{{public / 'eda' / 'helios_50mhz.sdc'}}}",
        ]
        if parasitics is not None:
            commands.extend((f"read_spef {{{parasitics}}}", "set_propagated_clock [all_clocks]"))
        commands.extend([
            "report_units",
            "check_setup -verbose",
            "report_worst_slack -max -digits 5",
            "report_tns -max -digits 5",
            "report_worst_slack -min -digits 5",
            "report_tns -min -digits 5",
            "report_checks -path_delay max -group_path_count 50 -digits 4",
            "report_checks -path_delay min -group_path_count 50 -digits 4",
            "exit",
        ])
        script.write_text("\n".join(commands) + "\n")
        rc, data = run(["sta", "-no_splash", "-no_init", script], output, check=False,
                       timeout=80, output=output / f"corner-{corner}.rpt")
        fields = re.findall(r"^(worst slack|tns) (max|min)\s+(-?\d+\.\d+)\s*$", data, re.M)
        if rc or len(fields) != 4 or re.search(r"^Error:", data, re.M):
            raise ContractError("sta", f"OpenSTA failed for {corner}\n" + data[:1000])
        names = {"worst slack": "wns", "tns": "tns"}
        metrics[corner] = {direction + "_" + names[kind]: float(value) for kind, direction, value in fields}
    return metrics
