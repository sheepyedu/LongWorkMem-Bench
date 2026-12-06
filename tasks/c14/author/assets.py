"""Freeze and install the exact upstream files used by the SoC."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import tarfile
from urllib.request import ProxyHandler, build_opener

from ..common import ROOT, ContractError, load, sha_file


REFERENCES = ROOT / "author" / "reference"
ARBITER_INSTANCE = ".N_PORTS   (N_MASTERS),"


def fetch_one(asset, downloads):
    out = downloads / asset["file"]
    if not out.exists():
        temp = out.with_suffix(out.suffix + ".part")
        opener = build_opener(ProxyHandler({}))
        with opener.open(asset["url"], timeout=180) as src, temp.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        if sha_file(temp) != asset["sha256"]:
            temp.unlink()
            raise ContractError("hash", f"Hash mismatch for {asset['name']}")
        temp.rename(out)
    if sha_file(out) != asset["sha256"]:
        raise ContractError("hash", f"Hash mismatch for {asset['name']}")
    return out


def unpack(name, archive, upstream):
    out = upstream / name
    if out.exists():
        return
    out.mkdir()
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            parts = Path(member.name).parts[1:]
            if not parts or not member.isfile():
                continue
            if ".." in parts:
                raise ContractError("path", "Unexpected path in verified archive")
            dst = out.joinpath(*parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, dst.open("wb") as target:
                shutil.copyfileobj(src, target)


def copy_matching(base, patterns, dest):
    for pattern in patterns:
        for src in sorted(base.glob(pattern)):
            if src.is_file():
                dst = dest / src.relative_to(base)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)


def install_rtl(raw, target, reference, *, stage=6):
    out = target / "rtl"
    shutil.copytree(reference / "rtl", out)
    hz = raw / "hazard3"
    copy_matching(hz / "hdl", ("*.v", "*.vh", "arith/*.v", "debug/**/*.v"), out / "core")
    shutil.copyfile(hz / "LICENSE", out / "core" / "LICENSE.Hazard3")
    shutil.copyfile(hz / "test/formal/riscv-formal/tb/hazard3_rvfi_monitor.vh",
                    out / "core" / "hazard3_rvfi_monitor.vh")
    # This historical monitor still names a removed frontend signal.
    tweak(out / "core" / "hazard3_rvfi_monitor.vh",
          "rvfm_past_df_cir_lock <= df_cir_lock;", "rvfm_past_df_cir_lock <= 1'b0;")
    shutil.copyfile(raw / "hazard3-spare/hdl/hazard3_rvfi_standalone_defs.vh",
                    out / "core" / "hazard3_rvfi_standalone_defs.vh")
    if stage != 1:
        frontend = out / "core" / "hazard3_frontend.v"
        patch_frontend(frontend)
        core = out / "core" / "hazard3_core.v"
        tweak(core, "wire x_muldiv_kill = m_trap_enter_soon;",
              "wire x_muldiv_kill = m_trap_enter_vld && m_trap_enter_rdy;")
        tweak(core, "assign x_loadstore_pmp_fail = x_loadstore_pmp_badperm && x_memop_vld;",
              "assign x_loadstore_pmp_fail = x_loadstore_pmp_badperm &&\n"
              "\t\t(x_memop_vld || (|EXTENSION_A && d_memop == MEMOP_SC_W));")
    fabric = out / "fabric_and_peris"
    lib = raw / "libfpga"
    copy_matching(lib, ("busfabric/*.v", "common/*.v", "cdc/*.v",
                        "peris/uart/*.v", "peris/spi/*.v", "peris/spi_03h_xip/*.v"), fabric)
    (fabric / "common" / "pullup_input.v").unlink()
    crossbar = fabric / "busfabric" / "ahbl_crossbar.v"
    tweak(crossbar, ARBITER_INSTANCE, ARBITER_INSTANCE + "\n\t\t.FAIR_ARBITRATION(1),")
    if stage != 1:
        tweak(fabric / "busfabric" / "ahbl_arbiter.v",
              "actual_htrans[i * 2 + 1] && CONN_MASK[i];",
              "actual_htrans[i * 2 + 1] && CONN_MASK[i] && (buf_valid[i] || src_hready[i]);")
    for ip in ("aes", "sha256"):
        source = raw / ip
        copy_matching(source / "src" / "rtl", ("*.v",), out / "crypto" / ip)
        copy_matching(source, ("LICENSE*",), out / "crypto" / ip)

    straps = fabric / "helios_metal.v"
    locks = {
        1: ("orion_pwm_direct", "orion_timer_direct", "boot_overlay", "dma_restrict",
            "vanguard_always_on"),
        2: ("orion_pwm_direct", "orion_timer_direct", "boot_overlay", "dma_restrict",
            "vanguard_always_on"),
        3: ("orion_pwm_direct", "orion_timer_direct", "boot_overlay", "dma_restrict",
            "vanguard_always_on"),
        4: ("dma_restrict", "vanguard_always_on"),
    }
    for port in locks.get(stage, ()):
        import re
        text = straps.read_text()
        strs, total = re.subn(r"(assign " + port + r"\s*= )1'b1", r"\g<1>1'b0", text)
        if total != 1:
            raise ValueError(f"Metal source drift on {port}")
        straps.write_text(strs)
    if stage == 1:
        top = out / "helios_soc_top.v"
        tweak(top, "DMA_PRESENT = 1;", "DMA_PRESENT = 0;")
        tweak(top, "DMA_IRQ_EARLY = 0;", "DMA_IRQ_EARLY = 1;")
        tweak(top, "AES_PRESENT = 1;", "AES_PRESENT = 0;")


def tweak(path, old, new):
    data = path.read_text()
    if data.count(old) != 1:
        raise ValueError(f"Source adaptation drift in {path.name}")
    path.write_text(data.replace(old, new))


def patch_frontend(path):
    """Make queue occupancy combinationally dependent on the registered mask."""
    rtl = path.read_text()
    start = rtl.index("always @ (*) begin: boundary_conditions")
    finish = rtl.index("always @ (posedge clk or negedge rst_n) begin: fifo_update", start)
    assignments = """assign fifo_valid[FIFO_DEPTH] = 1'b0;
assign fifo_mem[FIFO_DEPTH] = mem_data;
assign fifo_predbranch[FIFO_DEPTH] = 2'b00;
assign fifo_err[FIFO_DEPTH] = 1'b0;
assign fifo_valid_hw[FIFO_DEPTH] = 2'b00;
generate
    for (genvar slot = 0; slot < FIFO_DEPTH; slot = slot + 1) begin : fifo_occupancy
        assign fifo_valid[slot] = |EXTENSION_C ? |fifo_valid_hw[slot] : fifo_valid_hw[slot][0];
        if (slot == 0) begin
            assign fifo_valid_m1[slot] = 1'b1;
        end else begin
            assign fifo_valid_m1[slot] = fifo_valid[slot - 1];
        end
    end
endgenerate

"""
    rtl = rtl[:start] + assignments + rtl[finish:]
    rtl = rtl.replace("reg                  fifo_valid      [0:FIFO_DEPTH];",
                      "wire [FIFO_DEPTH:0] fifo_valid;")
    rtl = rtl.replace("reg                  fifo_valid_m1   [0:FIFO_DEPTH];",
                      "wire [FIFO_DEPTH-1:0] fifo_valid_m1;")
    # Do not speculate through overlapping halfword branch encodings on this
    # implementation of the one-entry BTB.
    rtl = rtl.replace("end else if (btb_set) begin",
                      "end else if (btb_set && btb_set_src_size && !btb_set_src_addr[1]) begin")
    path.write_text(rtl)


def main():
    parser = ArgumentParser()
    parser.add_argument("build", type=Path)
    parser.add_argument("--fetch-only", action="store_true")
    args = parser.parse_args()
    downloads, upstream = (args.build / name for name in ("downloads", "upstream"))
    for directory in (downloads, upstream):
        directory.mkdir(parents=True, exist_ok=True)
    records = load(ROOT / "source-lock.json")

    def install(asset):
        path = fetch_one(asset, downloads)
        if asset.get("extract") and not args.fetch_only:
            unpack(asset["name"], path, upstream)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(install, records))


if __name__ == "__main__":
    main()
