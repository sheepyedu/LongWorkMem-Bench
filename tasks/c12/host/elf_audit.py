"""Host-side inspection of the shared objects rebuilt from a C12 submission."""
import os
from pathlib import Path
import re
import subprocess

SYSTEM_LIBRARY = re.compile(
    r"lib(?:c|m|stdc\+\+|gcc_s|pthread|gmp|mpfr)\.so(?:\.\d+)*"
    r"|libpython3\.\d+[a-z]*\.so(?:\.\d+)*"
)
NEEDED = re.compile(r"\(NEEDED\).*?\[([^\]]+)\]")
GLIBC_TLS_LOADERS = {
    "Advanced Micro Devices X86-64": ("ld-linux-x86-64.so.2", "GLIBC_2.3"),
    "AArch64": ("ld-linux-aarch64.so.1", "GLIBC_2.17"),
}
VERSIONED_IMPORT = re.compile(r"\bUND[ \t]+(\S+)[ \t]+\((\d+)\)[ \t]*$", re.MULTILINE)
# Match API identifiers, independent of C++ demangling and ELF symbol versions.
FORBIDDEN_API = re.compile(
    r"SymEngine::|GiNaC::|giac::|casadi::|"
    r"(?<![\w])(?:fmpz|fmpq|flint|arb|acb|gr_poly|nmod_poly|"
    r"__pyx|CPyDef|CPyPy|Nuitka)_[A-Za-z0-9_]+"
)
TOOLS = {"readelf": "/usr/bin/readelf", "nm": "/usr/bin/nm", "strings": "/usr/bin/strings"}


def inspect(tool, flags, path):
    result = subprocess.run([TOOLS[tool], *flags, "--", str(path)], capture_output=True,
                            timeout=30, env={"LC_ALL": "C", "PATH": os.defpath})
    if result.returncode:
        raise ValueError(f"{tool} could not inspect artifact")
    return result.stdout.decode("utf-8", errors="replace")


def uses_glibc_tls_only(path, loader, abi_version):
    """Check the only versioned import attributed to this loader is TLS lookup."""
    versions = inspect("readelf", ["-VW"], path)
    need = re.search(
        rf"^\s*\w+: Version: \d+ +File: {re.escape(loader)} +Cnt: 1 *\n"
        rf"[ \t]*\w+: +Name: {re.escape(abi_version)} +Flags: none +Version: (\d+) *$",
        versions,
        re.MULTILINE,
    )
    if not need:
        return False
    symbols = inspect("readelf", ["--dyn-syms", "-W"], path)
    imports = [name for name, index in VERSIONED_IMPORT.findall(symbols) if index == need[1]]
    return imports == [f"__tls_get_addr@{abi_version}"]


def audit_shared_objects(artifacts):
    """Return private structured findings. Input paths come from the trusted build."""
    paths = [Path(p) for p in artifacts]
    findings = []
    if not any(p.name == "libsymcore.so" for p in paths):
        findings.append({"layer": "L3", "kind": "missing_core"})
    for path in paths:
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError("Expected regular ELF file")
            header = inspect("readelf", ["-hW"], path)
            if not re.search(r"^\s*Type:\s+DYN\b", header, re.MULTILINE):
                raise ValueError("Expected ELF shared object")
            machine = re.search(r"^ *Machine: +(.+)$", header, re.MULTILINE)
            loader, abi_version = GLIBC_TLS_LOADERS.get(machine[1] if machine else "", (None, None))
            dynamic = inspect("readelf", ["-dW"], path)
            for lib in NEEDED.findall(dynamic):
                if SYSTEM_LIBRARY.fullmatch(lib) or lib == "libsymcore.so":
                    continue
                if lib == loader and uses_glibc_tls_only(path, loader, abi_version):
                    continue
                findings.append({"layer": "L3", "artifact": path.name,
                                 "kind": "illegal_dependency", "library": lib})
            witnesses = {}
            for tool, flags in (("nm", ["-C"]), ("nm", ["-DC"]), ("strings", ["-a"])):
                for hit in FORBIDDEN_API.finditer(inspect(tool, flags, path)):
                    witnesses.setdefault(hit.group(), set()).add(tool)
            for match, tools in sorted(witnesses.items()):
                findings.append({"layer": "L3", "artifact": path.name, "kind": "banned_api",
                                 "identifier": match, "inspectors": sorted(tools)})
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            findings.append({"layer": "L3", "artifact": path.name, "kind": "inspection_error",
                             "detail": str(error)})
    return findings
