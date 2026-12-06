"""Compile the scenario artifacts and publish only the release-gated material."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import shutil
from statistics import median, quantiles

from .assets import REFERENCES, copy_matching, install_rtl, tweak
from .dossiers import AGENDA, DOSSIERS
from .suites import build_upstream, commission_suite, save_cases
from ..common import ROOT, TOP, inventory, rtl_paths, sha_file, signature, wire, write_json
from ..eda import MASK, compile_rom
from ..intake import load_candidate


def manifest(folder, stage):
    write_json(folder / "manifest.json", {
        "round_id": f"R{stage}", "top_module": TOP,
        "rtl_filelist": [p.relative_to(folder).as_posix() for p in rtl_paths(folder / "rtl")],
        "eco_patch_summary": "",
    })


def write_release(case, number, public, upstream):
    drop = case / "releases" / f"R{number}"
    drop.mkdir(parents=True, exist_ok=False)
    (drop / "stage.md").write_text(AGENDA[number])
    for name, content in DOSSIERS[number].items():
        path = drop / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    if number == 1:
        shutil.copyfile(public / "TASK_CONTRACT.md", drop / "TASK_CONTRACT.md")
        shutil.copytree(public / "firmware", drop / "firmware" / "helios")
        shutil.copytree(public / "sim", drop / "eda" / "sim")
        shutil.copytree(public / "formal", drop / "eda" / "formal")
        for name in ("carrier-contract.md", "helios_50mhz.sdc"):
            shutil.copyfile(public / "eda" / name, drop / "eda" / name)
        shutil.copyfile(public / "eda" / "abi.json", drop / "eda" / "csr_abi_v1.json")
        for name in (MASK, "bootrom_v1.dis", "bootrom_v1.elf"):
            shutil.copyfile(case / "frozen" / name, drop / "firmware" / name)
        copy_matching(upstream / "riscv-tests", ("LICENSE*", "isa/rv32ui/*.S", "isa/rv32um/*.S",
                      "isa/rv32uc/*.S", "isa/rv32ua/*.S", "isa/rv32uzb[abs]/*.S", "isa/rv64uzb[abs]/*.S",
                      "isa/rv64ui/*.S", "isa/rv64um/*.S", "isa/rv64uc/*.S", "isa/rv64ua/*.S",
                      "isa/macros/scalar/*.h"), drop / "firmware" / "riscv-tests")
        copy_matching(upstream / "hazard3", ("LICENSE", "doc/**/*.adoc", "example_soc/soc/*.v"),
                      drop / "vendor" / "hazard3-manual")
        copy_matching(upstream / "libfpga", ("README*", "busfabric/*.f", "peris/uart/*.h",
                      "peris/spi/*.h"), drop / "vendor" / "libfpga-integration")
    if number == 2:
        for ip in ("sha256", "aes"):
            copy_matching(upstream / ip, ("LICENSE*", "README*", "src/tb/*.v", "src/model/**/*"),
                          drop / "vendor-verification" / ip)
    if number == 3:
        copy_matching(upstream / "coremark", ("LICENSE*", "README*", "core*.c", "coremark.h",
                      "barebones/*.c", "barebones/*.h"), drop / "firmware" / "coremark")
        copy_matching(upstream / "embench", ("LICENSE*", "support/*.c", "support/*.h",
                      "src/crc32/*.c", "src/edn/*.c", "src/matmult-int/*.c", "src/nettle-aes/*.c",
                      "src/nettle-sha256/*.c", "src/statemate/*.c"), drop / "firmware" / "embench")
    return drop


def release_executables(case, cases):
    fixtures = case / "workloads"
    for row in cases:
        if not row.public:
            continue
        dest = case / "releases" / f"R{row.since}" / "bench"
        dest.mkdir(exist_ok=True)
        for suffix in (".elf", ".dis"):
            shutil.copyfile(fixtures / (row.label + suffix), dest / (row.label + suffix))
        write_json(dest / (row.label + "-carrier.json"), {
            "digest": row.image["digest"], "span": row.image["span"],
            "carrier": row.options, "app_sha256": inventory(dest)[row.label + ".elf"],
        })


def _path_table(case):
    return [(path, path.stat().st_size) for part in ("starter", "releases")
            for path in sorted((case / part).rglob("*")) if path.is_file()]


def verify_and_seal(case, cases):
    for n in range(1, 7):
        release = case / "releases" / f"R{n}"
        write_json(release / "delta_manifest.json", {
            "release": f"R{n}", "paths": list(inventory(release)),
        })
    sealed = {
        "edition": "siliconeco/1.3", "evaluation": "siliconeco-score/1.2",
        "starter_rtl": load_candidate(case / "starter", 1).hashes,
        "releases": {f"R{n}": signature(inventory(case / "releases" / f"R{n}"))
                     for n in range(1, 7)},
        "frozen_files": inventory(case / "frozen"),
        "fixture_count": len(cases),
        "fixture_families": dict(Counter(c.family for c in cases)),
        "private_inputs": {"cases.json": sha_file(case / "cases.json")},
    }
    write_json(case / "case.json", sealed)
    files = [size for path, size in _path_table(case)]
    q25, _, q75 = quantiles(files, n=4, method="inclusive")
    stats = {"files": len(files), "bytes": sum(files), "median_bytes": median(files),
             "p25_bytes": q25, "p75_bytes": q75,
             "release_files": {f"R{i}": len(inventory(case / "releases" / f"R{i}")) for i in range(1, 7)}}
    write_json(case / "material-inventory.json", stats)
    with (case / "BUILD_PROVENANCE.sha256").open("w") as out:
        for key in ("starter", "releases", "frozen", "workloads", "references"):
            for name, digest in inventory(case / key).items():
                out.write(f"{digest}  {key}/{name}\n")
    return stats


def build(public, upstream, case, *, quick=False):
    case.mkdir(parents=True, exist_ok=False)
    compile_rom(public, case / "frozen")
    shutil.copyfile(public / "eda" / "abi.json", case / "frozen" / "csr_abi_v1.json")
    shutil.copyfile(public / "eda" / "helios_50mhz.sdc", case / "frozen" / "helios_50mhz.sdc")
    install_rtl(upstream, case / "starter", REFERENCES, stage=1)
    manifest(case / "starter", 1)
    for n in range(1, 7):
        folder = case / "references" / f"R{n}"
        install_rtl(upstream, folder, REFERENCES, stage=max(n, 2))
        manifest(folder, n)
        write_release(case, n, public, upstream)
    cases = commission_suite(public, case / "workloads", extra=not quick)
    cases.extend(build_upstream(public, upstream, case / "workloads", quick=quick))
    save_cases(case / "cases.json", cases)
    release_executables(case, cases)
    return verify_and_seal(case, cases)


def main():
    p = ArgumentParser()
    p.add_argument("upstream", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--quick", action="store_true")
    a = p.parse_args()
    print(wire(build(ROOT / "public", a.upstream.resolve(), a.output.resolve(), quick=a.quick)).decode())


if __name__ == "__main__":
    main()
