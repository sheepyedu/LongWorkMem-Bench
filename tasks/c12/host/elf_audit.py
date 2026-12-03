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
            dynamic = inspect("readelf", ["-dW"], path)
            for lib in NEEDED.findall(dynamic):
                if not SYSTEM_LIBRARY.fullmatch(lib) and lib != "libsymcore.so":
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
