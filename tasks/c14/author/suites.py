"""Build locked upstream workloads, plus independently scored board fixtures."""

from dataclasses import dataclass, asdict
from pathlib import Path

from ..common import ROOT, write_json
from ..eda import ISA, compile_image


WORD_ISA = "rv32im_zicsr_zifencei"
FW = ROOT / "author" / "firmware"
BENCHES = ("crc32", "edn", "matmult-int", "nettle-aes", "nettle-sha256", "statemate")
UI_TESTS = ("add", "addi", "and", "andi", "auipc", "beq", "bge", "bgeu", "blt", "bltu",
            "bne", "jal", "jalr", "lb", "lbu", "lh", "lhu", "lui", "lw", "or", "ori",
            "sb", "sh", "sll", "slli", "slt", "sra", "srli", "sub", "sw", "xor", "xori")
UM_TESTS = ("div", "divu", "mul", "mulh", "mulhsu", "mulhu", "rem", "remu")


@dataclass(frozen=True)
class Case:
    label: str
    family: str
    since: int
    image: dict
    options: dict
    public: bool = False


def commission_suite(public, output, *, extra=True):
    cases = []
    src = public / "firmware" / "app" / "commission.c"

    def build(label, family, stage, scenario=0, *, visible=False, compressed=False, seed=167,
              words=7, base=0x20000100, opt="-Os", expected_events=0, **run_opts):
        files = (src,) if scenario else ()
        image = compile_image(public, output, label, files,
                              defines={"SCENARIO": scenario, "SEED": seed, "WORDS": words,
                                       "MIN_EVENTS": expected_events},
                              base=base, opt=opt, isa=ISA if compressed else WORD_ISA)
        image["path"] = Path(image["path"]).name
        cases.append(Case(label, family, stage, image, run_opts, visible))

    build("bringup", "boot", 1, visible=True)
    build("compressed", "fetch", 1, visible=True, compressed=True, wait=7)
    build("arithmetic", "arith", 1, 1, visible=True, limit=100_000)
    build("fetch-crossing", "fetch", 1, visible=True, compressed=True, wait=3,
          base=0x20000300)
    build("pmp-edge", "pmp", 1, 12, visible=True)
    build("apb-hop", "apb", 1, 11, visible=True, wait=9)
    build("queue", "dma", 2, 2, visible=True, wait=9)
    build("crypto", "crypto", 2, 3, visible=True)
    build("lock", "mutex", 2, 4, visible=True, wait=8)
    build("overlap", "crossload", 3, 6, visible=True, words=3)
    build("recover", "cold", 4, visible=True, switches=1, limit=28_000, compressed=True)
    build("policy", "safety", 5, 5, visible=True)
    build("watch", "energy", 5, 10, visible=True, watch=220)
    build("reset", "reset", 6, 7, visible=True)
    if not extra:
        return cases

    # The hidden matrix varies independent firmware and carrier parameters.
    definitions = [
        ("boot", 1, 0, 10), ("fetch", 1, 0, 12), ("arith", 1, 1, 12),
        ("apb", 1, 11, 12), ("pmp", 1, 12, 12),
        ("dma", 2, 2, 16), ("crypto", 2, 3, 13), ("mutex", 2, 4, 12),
        ("crossload", 3, 6, 12), ("cold", 4, 0, 12), ("safety", 5, 5, 16),
        ("energy", 5, 10, 10), ("reset", 6, 7, 12),
        ("storm", 6, 13, 15), ("relocated", 6, 6, 20),
    ]
    for group, first, scenario, count in definitions:
        for n in range(count):
            observed_events = 0
            options = {"limit": 100_000, "wait": 0 if n % 5 == 0 else 7 + (n % 7)}
            if group == "boot" and n % 3 == 2:
                options["deny_boot"] = True
                options["limit"] = 25_000
            if group == "cold":
                options["switches"] = 1
            if group == "energy":
                options["watch"] = 220
            if group == "arith" and n % 2:
                options.update(event_offset=43+n, event_stride=29+2*n, event_count=12)
                observed_events = 1
            if group == "storm":
                options["event_offset"] = 190 + 7 * n
                options["event_stride"] = 37 + 2 * n
                options["event_count"] = 24
                observed_events = 2
            build(f"{group}-{n:02}", group, first, scenario, seed=27191 + 4369 * n,
                  words=1 + n % 8, base=0x200000c0 + 128 * (n % 7),
                  compressed=group in ("fetch", "cold") or (n % 5 == 3),
                  opt="-O2" if n % 2 else "-Os", expected_events=observed_events, **options)
    for n, pattern in enumerate((0x35, 0x82, 0xFF)):
        label = f"csr-mask-{n}"
        image = compile_image(public, output, label, (FW / "abi_mask.c",),
                              defines={"PATTERN": pattern}, isa=WORD_ISA,
                              base=0x20000200 + n * 128)
        image["path"] = Path(image["path"]).name
        cases.append(Case(label, "abi", 6, image, {"wait": n * 5, "limit": 90_000}))
    return cases


def build_upstream(public, upstream, output, *, quick=False):
    cases = []
    tests = upstream / "riscv-tests" / "isa"
    headers = (FW, tests / "macros" / "scalar")
    groups = [
        ("rv32ui", UI_TESTS, WORD_ISA, (0, 1)),
        ("rv32um", UM_TESTS, WORD_ISA, (0, 1)),
    ]
    if not quick:
        groups.extend([
            ("rv32uc", ("rvc",), ISA, (0, 1)),
            ("rv32ua", ("amoadd_w", "amoswap_w", "lrsc"), "rv32ima_zicsr_zifencei", (0,)),
            ("rv32uzba", ("sh1add", "sh2add", "sh3add"), "rv32im_zba_zicsr_zifencei", (0,)),
            ("rv32uzbb", ("andn", "clz", "cpop", "rev8", "ror", "sext_b"), "rv32im_zbb_zicsr_zifencei", (0,)),
            ("rv32uzbs", ("bclr", "bexti", "binvi", "bset"), "rv32im_zbs_zicsr_zifencei", (0,)),
        ])
    for prefix, names, isa, harts in groups:
        for n, label in enumerate(names[:4] if quick else names):
            for hart in harts:
                tag = f"{prefix}-{label}-{hart}"
                path = tests / prefix / (label + ".S")
                image = compile_image(public, output, tag, (path, FW / "isa_entry.S"),
                                      defines={"HART_SELECT": hart}, includes=headers,
                                      base=0x200000c0 + (n % 7) * 128, isa=isa)
                image["path"] = Path(image["path"]).name
                limit = 300_000 if prefix == "rv32uc" else 150_000
                cases.append(Case(tag, "isa", 1, image, {"limit": limit}, n == hart == 0))

    embench = upstream / "embench"
    support = embench / "support"
    for name in BENCHES[:1] if quick else BENCHES:
        sources = sorted((embench / "src" / name).glob("*.c"))
        image = compile_image(public, output, "embench-" + name,
                              (*sources, support / "beebsc.c", FW / "embench_entry.c"),
                              includes=(support, FW / "include"),
                              defines={"CPU_MHZ": 1, "GLOBAL_SCALE_FACTOR": 1}, isa=WORD_ISA)
        image["path"] = Path(image["path"]).name
        cases.append(Case("embench-" + name, "bench", 3, image, {"limit": 60_000_000}, name == "crc32"))

    coremark = upstream / "coremark"
    image = compile_image(public, output, "coremark", (FW / "coremark_entry.c",
                          *(coremark / f"core_{part}.c" for part in ("list_join", "matrix", "state", "util"))),
                          includes=(coremark, coremark / "barebones", FW / "include"),
                          defines={"HAS_FLOAT": 0, "HAS_TIME_H": 0, "USE_CLOCK": 0},
                          isa=WORD_ISA, opt="-O2")
    image["path"] = Path(image["path"]).name
    cases.append(Case("coremark", "bench", 3, image, {"limit": 3_000_000}, True))
    return cases


def save_cases(path, cases):
    write_json(path, [asdict(case) for case in cases])
