"""Deterministic checks on retired opcodes and documented bus handshakes."""

from collections import defaultdict
import csv
from pathlib import Path

from ..common import ContractError


MASK = (1 << 32) - 1


def signed(x):
    return x if x < (1 << 31) else x - (1 << 32)


def div(x, y):
    if not y:
        return -1
    return (abs(x) // abs(y)) * (-1 if (x < 0) != (y < 0) else 1)


def expected_alu(insn, a, b, pc):
    opcode = insn & 0x7f
    f3 = (insn >> 12) & 7
    f7 = insn >> 25
    if opcode == 0x37:
        return insn & 0xfffff000
    if opcode == 0x17:
        return pc + (insn & 0xfffff000)
    if opcode in (0x67, 0x6f):
        return pc + 4
    if opcode == 0x13:
        b = signed(insn) >> 20
        if f3 not in (1, 5):
            f7 = 0
    elif opcode != 0x33:
        return None
    if f7 == 1 and opcode == 0x33:
        s1, s2 = signed(a), signed(b)
        if f3 < 4:
            return (a * b, (s1 * s2) >> 32, (s1 * b) >> 32, (a * b) >> 32)[f3]
        if f3 == 4:
            return div(s1, s2)
        if f3 == 5:
            return div(a, b)
        if f3 == 6:
            return s1 - div(s1, s2) * s2
        return a - div(a, b) * b
    if f7 not in (0, 0x20) or (f7 == 0x20 and f3 not in (0, 5)):
        return None
    if f3 == 0:
        return a + b if f7 == 0 else a - b
    if f3 == 1:
        return a << (b & 31)
    if f3 == 2:
        return int(signed(a) < signed(b & MASK))
    if f3 == 3:
        return int(a < (b & MASK))
    if f3 == 4:
        return a ^ b
    if f3 == 5:
        return (signed(a) if f7 == 0x20 else a) >> (b & 31)
    if f3 == 6:
        return a | b
    return a & b


def decode_hex(path):
    return b"".join(int(word, 16).to_bytes(4, "little") for word in Path(path).read_text().split())


def compare_retire(trace, image, span, *, max_details=6):
    memory = decode_hex(image)
    isa_checks = wrong_results = checked_fetch = wrong_fetch = 0
    find = []
    with Path(trace).open() as stream:
        for line, row in enumerate(csv.DictReader(stream), 2):
            if None in row or None in row.values():
                raise ContractError("simulation_trace", f"Incomplete retirement record at line {line}")
            pc = int(row["pc"], 16)
            if not 0x20000000 <= pc <= 0x20000000 + span - 2 or int(row["trap"]):
                continue
            hart = int(row["hart"])
            insn = int(row["insn"], 16)
            width = 4 if insn & 3 == 3 else 2
            offset = pc - 0x20000000
            observed = int.from_bytes(memory[offset:offset + width], "little")
            checked_fetch += 1
            if observed != (insn & ((1 << (8 * width)) - 1)):
                wrong_fetch += 1
                if len(find) < max_details:
                    find.append({"hart": hart, "pc": row["pc"], "kind": "opcode"})
            rd = int(row["rd"])
            if width == 4 and rd and "r1data" in row:
                want = expected_alu(insn, int(row["r1data"], 16), int(row["r2data"], 16), pc)
                if want is not None:
                    isa_checks += 1
                    if int(row["data"], 16) != want & MASK:
                        wrong_results += 1
                        if len(find) < max_details:
                            find.append({"hart": hart, "pc": row["pc"], "kind": "writeback"})
    return {"fetch_checked": checked_fetch, "bad_fetch": wrong_fetch, "isa_checked": isa_checks,
            "bad_writeback": wrong_results, "findings": find}


def bus_timing(trace):
    bins = defaultdict(list)
    with Path(trace).open() as stream:
        for row in csv.DictReader(stream):
            if row["phase"] != "control_complete":
                continue
            offset = int(row["address"], 16) & 0xfff
            key = f"{row['master']}:{offset:03x}"
            bins[key].append(int(row["cycle"]) - int(row["address_cycle"]))
    return {key: {"count": len(values), "min": min(values), "max": max(values)}
            for key, values in sorted(bins.items())}
