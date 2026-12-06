"""Fingerprints for an evaluated C14 case and its pipeline."""

from pathlib import Path

from .common import ContractError, ROOT, inventory, load, run, sha_file, signature
from .eda import PDK
from .engine import DOCKER


def code_fingerprint():
    files = {p.relative_to(ROOT).as_posix(): sha_file(p)
             for p in sorted(ROOT.rglob("*"))
             if p.is_file() and (p.suffix in {".py", ".cpp", ".c", ".h", ".S", ".v"}
                                 or p.name in {"Dockerfile", "source-lock.json"})}
    files.update({f"public/{name}": digest for name, digest in inventory(ROOT / "public").items()})
    w10 = ROOT.parent / "w10"
    for path in (*sorted(w10.glob("*.py")), w10 / "participant/relay.py", w10 / "participant/mcp_client.py",
                 ROOT.parent / "protocol.py"):
        files[f"../{path.relative_to(ROOT.parent).as_posix()}"] = sha_file(path)
    return signature(files)


def validate_case(case):
    """Check that all observed inputs still match the built edition."""
    index = case / "BUILD_PROVENANCE.sha256"
    for row in index.read_text().splitlines():
        digest, _, name = row.partition("  ")
        path = Path(name)
        file = case / path
        if (len(digest) != 64 or not name or path.is_absolute() or ".." in path.parts
                or not file.is_file() or sha_file(file) != digest):
            raise ContractError("provenance", f"Built case input differs: {name}")
    manifest = load(case / "case.json")
    for name, digest in manifest.get("private_inputs", {}).items():
        if sha_file(case / name) != digest:
            raise ContractError("provenance", f"Verifier input differs: {name}")
    return {"case_sha256": sha_file(case / "case.json"), "build_sha256": sha_file(index)}


def environment_fingerprint(pdk, image):
    required = (*PDK, "verilog/sky130_fd_sc_hd.v", "verilog/primitives.v",
                "techlef/sky130_fd_sc_hd__nom.tlef", "lef/sky130_fd_sc_hd.lef",
                "rcx_patterns.rules")
    missing = [name for name in required if not (pdk / name).is_file()]
    if missing:
        raise ContractError("pdk", "Use the Sky130 standard cell directory sky130_fd_sc_hd. "
                            f"Missing files {', '.join(missing)}")
    _, identity = run([DOCKER, "image", "inspect", image, "--format", "{{.Id}} {{.Architecture}}"],
                      ROOT, timeout=25)
    return signature({"image": identity.strip(), "pdk": inventory(pdk)})


def matches_seal(case, pdk, image, seal):
    hashes = validate_case(case)
    return (seal.get("accepted") is True and seal.get("schema") == 2
            and all(seal.get(key) == value for key, value in hashes.items())
            and seal.get("code_sha256") == code_fingerprint()
            and seal.get("environment_sha256") == environment_fingerprint(pdk, image))
