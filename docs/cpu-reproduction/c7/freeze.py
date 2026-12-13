"""Audit a frozen x86-64 cost lookup against its LLVM 14 disassembly and calibrated weights."""
import argparse
import ctypes as c
import json
from pathlib import Path

from verify import COSTS, digest, require


def decoder():
    llvm = c.CDLL("libLLVM-14.so.1")
    for part in ["TargetInfo", "Target", "TargetMC", "AsmPrinter", "Disassembler"]:
        getattr(llvm, "LLVMInitializeX86" + part)()
    llvm.LLVMCreateDisasm.restype = c.c_void_p
    dc = c.c_void_p(llvm.LLVMCreateDisasm(b"x86_64-linux-gnu", None, 0, None, None))
    require(dc.value, "LLVM failed to initialize")
    llvm.LLVMDisasmInstruction.restype = c.c_size_t

    def decode(raw):
        ins = bytes.fromhex(raw)
        out = c.create_string_buffer(1024)
        n = llvm.LLVMDisasmInstruction(dc, ins, c.c_uint64(len(ins)), c.c_uint64(0), out, c.c_size_t(1024))
        return out.value.decode().strip() if n == len(ins) else ""

    return decode


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("kit", type=Path)
    args = ap.parse_args()
    table = args.kit / "costs.tsv"
    require(digest(table) == COSTS, "wrong cost table")
    weights = json.loads((args.kit / "weights.json").read_text())
    decode = decoder()
    rows = table.read_text().splitlines()
    for row in rows:
        code, op, weight = row.split()
        asm = decode(code)
        require(op == (asm.split()[0] if asm else "unknown") and float(weight) == weights.get(asm, 0),
                "cost lookup mismatch: " + code)
    print(len(rows), "encodings verified")


if __name__ == "__main__":
    main()
