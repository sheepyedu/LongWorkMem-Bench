"""Install before loading candidate code in a fresh, one-use verifier interpreter."""
import json
import os
import sys

BANNED = frozenset({
    "sympy", "mpmath", "symengine", "flint", "ginac", "giac", "maxima", "cypari2",
    "casadi", "diofant", "sage", "sagemath", "symcxx", "symbolica", "matchpy", "gmpy2",
    "cython", "mypyc", "nuitka",
})


def forbidden(name):
    return name.partition(".")[0].lower() in BANNED


class ImportTrap:
    def __init__(self, evidence_fd, allowed=frozenset()):
        self.allowed = allowed
        self.fd = evidence_fd

    def deny(self, name):
        if isinstance(name, str) and forbidden(name) and name.partition(".")[0].lower() not in self.allowed:
            event = {"layer": "L4", "kind": "forbidden_import", "module": name[:256]}
            record = json.dumps(event, ensure_ascii=True).encode("ascii") + b"\n"
            if os.write(self.fd, record) != len(record):
                raise RuntimeError("Import evidence channel failed")
            raise ModuleNotFoundError("Unavailable in native verification", name=name)

    def audit(self, event, args):
        if event == "import" and args:
            self.deny(args[0])

    def find_spec(self, fullname, path=None, target=None):
        self.deny(fullname)
        return None


def install(evidence_fd, *, hybrid=False):
    """The parent owns the read end. A contaminated interpreter is an infrastructure error."""
    allowed = frozenset({"sympy","mpmath"}) if hybrid else frozenset()
    if any(forbidden(name) and name.partition(".")[0] not in allowed for name in sys.modules):
        raise RuntimeError("Verifier interpreter already contains a prohibited module")
    os.fstat(evidence_fd)
    os.set_inheritable(evidence_fd, False)
    trap = ImportTrap(evidence_fd,allowed)
    sys.addaudithook(trap.audit)
    sys.meta_path.insert(0, trap)
    return trap
