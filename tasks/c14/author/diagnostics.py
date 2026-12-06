"""Release reproducible waveform windows and EDA reports from frozen inputs."""

from argparse import ArgumentParser
import csv
from pathlib import Path
import re
import shutil

from ..common import ROOT, load, run, sha_file, write_json
from ..eda import MASK, compile_sim, simulate
from ..wave import header
from .prepare import verify_and_seal
from .suites import Case


TAPS = {
    "clk", "rst_n", "cycles", "released", "finished0", "finished1",
    "m_addr", "m_trans", "m_ready", "m_error", "m_write", "sram_word", "sram_write",
    "sram_req", "sram_wait", "sram_rdata", "sram_wdata", "rom_word", "patch_word",
    "s_master", "s_addr", "s_trans", "s_ready", "s_out_ready", "s_error", "paddr",
    "psel", "pwrite", "pen", "pready", "pslverr", "dma_start", "dma_done", "dma_active",
    "dma_fault", "dma_count0", "dma_count1", "pending", "watchdog", "control_valid",
    "clock_enable0", "clock_enable1", "core0_clock", "core1_clock", "rom_owner",
    "event_irq", "irq0", "irq1", "irq_ack", "authenticated", "x_stall",
    "fifo_empty", "fifo_valid_hw[0]", "fifo_valid_hw[1]", "mem_addr", "mem_data",
    "mem_addr_vld", "mem_addr_rdy", "mem_data_vld", "mem_aph_hwvld", "buf_level",
    "cir_vld", "cir_use", "f_jump_req", "fd_cir", "d_pc", "x_muldiv_kill",
    "x_muldiv_op_vld", "x_loadstore_pmp_fail",
}
CAPTURES = {
    1: ("compressed", "arithmetic", "pmp-edge", "apb-hop"),
    2: ("queue", "lock", "crypto", "overlap"),
    3: ("coremark", "overlap", "crypto"),
    4: ("recover", "overlap", "compressed"),
    5: ("policy", "watch", "recover", "reset"),
    6: ("recover", "watch", "reset", "queue"),
}


def windowed_vcd(path, dest, low_ns, high_ns):
    with Path(path).open() as source:
        factor, names = header(source)
        keys = {}
        for name, ident in sorted(names.items()):
            if name.rsplit(".", 1)[-1] in TAPS:
                keys.setdefault(ident, name)
    low, high = int(low_ns / factor), int(high_ns / factor)
    selected = set(keys)
    with Path(path).open() as source, dest.open("w") as output:
        widths = {}
        for line in source:
            words = line.split()
            if len(words) >= 6 and words[0] == "$var" and words[3] in selected:
                widths[words[3]] = words[2]
            if words and words[0] == "$enddefinitions":
                break
        inv = {v: k for k, v in keys.items()}
        output.write("$version SiliconECO VCD window from Verilator $end\n")
        output.write("$timescale 1ps $end\n$scope module recorded $end\n")
        for name, ident in sorted(inv.items()):
            label = re.sub(r"[^\w]", "_", name)
            output.write(f"$var wire {widths[ident]} {ident} {label} $end\n")
        output.write("$upscope $end\n$enddefinitions $end\n")
        values = {}
        active = False
        for line in source:
            line = line.strip()
            if line.startswith("#"):
                tick = int(line[1:])
                if tick > high:
                    break
                if tick >= low:
                    if not active:
                        output.write(f"#{low}\n")
                        output.writelines(v + "\n" for _, v in sorted(values.items()))
                        active = True
                    output.write(line + "\n")
                continue
            if not line or line[0] == "$":
                continue
            key = line.split()[-1] if line[0] in "bBrR" else line[1:]
            if key in selected:
                if active:
                    output.write(line + "\n")
                else:
                    values[key] = line
    return {keys[ident]: widths[ident] for ident in sorted(keys)}


def _csv_excerpt(source, destination, first, keep=2200):
    with source.open() as src, destination.open("w") as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
        writer.writeheader()
        count = 0
        for row in reader:
            if int(row["cycle"]) >= first:
                writer.writerow(row)
                count += 1
                if count >= keep:
                    break
    return count


def _copy_sta(report, release):
    source = Path(report)
    if not source.is_dir():
        return
    folder = release / "physical" / "station-52"
    folder.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.glob("corner-*.rpt")):
        report = path.read_text()
        entries = re.split(r"(?m)(?=^Startpoint: )", report)
        for index in range(0, len(entries), 12):
            (folder / f"{path.stem}-{index//12:02}.rpt").write_text("".join(entries[index:index+12]))
    for file in ("stat.json",):
        if (source / file).is_file():
            shutil.copyfile(source / file, folder / file)


def collect(case, out, eda_report):
    out.mkdir(parents=True, exist_ok=True)
    raw = load(case / "cases.json")
    cases = {row["label"]: row for row in raw}
    versions = {"verilator": ["verilator", "--version"], "gcc": ["riscv64-unknown-elf-gcc", "-dumpversion"],
                "yosys": ["yosys", "-V"], "opensta": ["sta", "-version"]}
    tool_versions = {k: run(v, out)[1].strip() for k, v in versions.items()}
    manifest = []
    compiled = {}
    plan = [(1, "starter"), (2, "references/R2"), (3, "references/R3"),
            (4, "references/R3"), (5, "references/R4"), (6, "references/R6")]
    for number, stage in plan:
        release = case / "releases" / f"R{number}"
        dest = release / "captures"
        dest.mkdir(exist_ok=True)
        if stage not in compiled:
            compiled[stage] = compile_sim(ROOT / "public", case / stage, out / stage, trace=True)
        for label in CAPTURES[number]:
            row = cases[label]
            workload = {**row["image"], "path": str(case / "workloads" / row["image"]["path"])}
            original = out / "raw" / f"R{number}" / label
            opts = {**row["options"], "limit": min(35_000, row["options"].get("limit", 35_000))}
            result = simulate(compiled[stage], case / "frozen" / MASK, workload, original,
                              vcd=True, rvfi=True, bus=True, **opts)
            first = max(1, (result.get("released_at") or (result.get("cycles", 1) - 340)) - 16)
            for sequence, (begin, length) in enumerate(((first, 130), (first + 130, 170)), 1):
                stem = f"{label}-station-{sequence}"
                lo, hi = (begin + 5) * 20, (begin + 5 + length) * 20
                slice_taps = windowed_vcd(original / "bus.vcd", dest / (stem + ".vcd"), lo, hi)
                write_json(dest / (stem + "-index.json"),
                           {"start_ns": lo, "end_ns": hi, "signal_count": len(slice_taps)})
                manifest.append({
                    "path": (dest / (stem + ".vcd")).relative_to(case).as_posix(),
                    "run": f"R{number}/{label}", "sha256": sha_file(dest / (stem + ".vcd")),
                    "source_sha256": sha_file(original / "bus.vcd"),
                    "instrument": "Verilator VCD", "window_ns": [lo, hi],
                })
            for name, suffix in (("retire.csv", "retire"), ("transport.csv", "accepted-bus")):
                _csv_excerpt(original / name, dest / (label + "-" + suffix + ".csv"), first)
            shutil.copyfile(original / "sim.log", dest / (label + "-carrier.log"))
    if eda_report:
        _copy_sta(eda_report, case / "releases" / "R3")
    write_json(case / "instrument-provenance.json", {"tool_versions": tool_versions, "captures": manifest})
    return verify_and_seal(case, [Case(**row) for row in raw])


def main():
    parser = ArgumentParser()
    parser.add_argument("case", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--eda-report", type=Path)
    args = parser.parse_args()
    print(collect(args.case.resolve(), args.out.resolve(), args.eda_report))


if __name__ == "__main__":
    main()
