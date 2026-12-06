"""Bounded checks on the actual DMA and SRAM controllers."""

from .common import run


PUBLIC_PROPERTIES = {
    "public": ("byte_strobes", "wait_stability"),
    "bus": ("read_hold", "commit_count"),
    "progress": ("irq_order",),
}


PROPERTIES = {
    "address_fence": ("channel", "VERIFY_FENCE", ("fabric_and_peris/helios_dma.v",)),
    "commit_count": ("channel", "VERIFY_COMMIT", ("fabric_and_peris/helios_dma.v",)),
    "irq_order": ("channel", "VERIFY_IRQ", ("fabric_and_peris/helios_dma.v",)),
    "wait_stability": ("channel", "VERIFY_STABILITY", ("fabric_and_peris/helios_dma.v",)),
    "byte_strobes": ("memory", "VERIFY_LANES", ("fabric_and_peris/helios_memory.v",)),
    "reservation": ("memory", "VERIFY_EXCLUSIVE", ("fabric_and_peris/helios_memory.v",)),
    "read_hold": ("memory", "VERIFY_MEMORY_HOLD", ("fabric_and_peris/helios_memory.v",)),
    "overlay_window": ("overlay", "VERIFY_OVERLAY", ("fabric_and_peris/helios_overlay.v",)),
    "arbiter_progress": ("arbiter", "VERIFY_ARBITER", ("fabric_and_peris/busfabric/ahbl_arbiter.v",
                                                     "fabric_and_peris/common/onehot_mux.v",
                                                     "fabric_and_peris/common/onehot_priority.v")),
    "divider_replay": ("divider", "VERIFY_DIVIDER", ("core/arith/hazard3_muldiv_seq.v",)),
}


def verify(public, source, out, names, depth=25):
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    for name in names:
        family, tag, sources = PROPERTIES[name]
        harness = public / "formal" / (family + ".sv")
        paths = [source / "rtl" / file for file in sources]
        headers = sorted((source / "rtl" / "core").glob("*.vh")) if family == "divider" else []
        entries = "\n".join(f"{path.name} {path}" for path in [*paths, *headers])
        files = " ".join(path.name for path in paths)
        engine = "smtbmc z3" if family == "overlay" else "abc bmc3"
        cfg = out / (name + ".sby")
        cfg.write_text(f"""[options]
mode bmc
depth {depth}
aigsmt z3

[engines]
{engine}

[script]
read -formal -sv -D {tag} {files} harness.sv
prep -top {family}_formal

[files]
{entries}
harness.sv {harness}
""")
        rc, log = run(["sby", "-f", "-d", out / name, cfg], out, timeout=45, check=False,
                      output=out / (name + ".log"))
        passed = rc == 0 and "DONE (PASS" in log
        status = "timeout" if rc == 124 else "pass" if passed else (
            "fail" if "DONE (FAIL" in log else "tool_error")
        result[name] = {"passed": passed, "depth": depth, "status": status}
    return result
