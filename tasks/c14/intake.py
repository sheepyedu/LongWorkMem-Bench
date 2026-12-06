"""Intake and normalize a candidate. Never dereference participant symlinks."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

from .common import (
    ContractError, MAX_RTL_FILES, MAX_RTL_TOTAL, MAX_SOURCE, RTL_SUFFIXES, TOP,
    round_number, safe_path, signature, wire,
)


CORE_ENDPOINTS = {
    "rtl/core/hazard3_core.v", "rtl/core/hazard3_cpu_1port.v",
    "rtl/core/hazard3_frontend.v", "rtl/core/hazard3_csr.v",
    "rtl/core/arith/hazard3_muldiv_seq.v",
}
METAL_FILE = "rtl/fabric_and_peris/helios_metal.v"
ALLOWED_KEYS = {"round_id", "rtl_filelist", "top_module", "eco_patch_summary",
                "evidence", "causality"}
UNSAFE = re.compile(
    r"\b(?:translate_off|blackbox|whitebox|lib_whitebox|full_case|parallel_case)\b"
    r"|`\s*(?:ifdef|ifndef|elsif|define|undef)\s+(?:SYNTHESIS|VERILATOR|IVERILOG|YOSYS|FORMAL)\b"
    r"|\$\s*(?:readmemb|readmemh|fopen|fwrite|system|finish|stop|fatal)\b"
    r"|\bDPI(?:-C)?\b|\bforce\s|`\s*pragma\s+protect"
)
INCLUDE = re.compile(r'`\s*include\s+"([^"\r\n]+)"')
COMMENTS_OR_QUOTE = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"')
METAL_NAMES = (
    "orion_pwm_direct", "orion_timer_direct", "kestrel_pipeline", "boot_overlay",
    "dma_restrict", "vanguard_always_on", "kestrel_clock_gate",
)
B1_LINKS = {"orion_pwm_direct", "orion_timer_direct", "boot_overlay"}
B2_LINKS = {"dma_restrict", "vanguard_always_on"}
METAL_PORT = r"(?:\s*output\s+wire\s+)"
DIAGNOSTICS = re.compile(
    r"(?m)^[ \t]*`ifdef (?:HAZARD3_X_CHECKS|HAZARD3_FORMAL_REGRESSION)\s*\n"
    r"[\s\S]*?^[ \t]*`endif[ \t]*$"
    r"|^[ \t]*`ifndef YOSYS\s*\n[ \t]*`default_nettype wire\s*\n[ \t]*`endif[ \t]*$"
)


@contextmanager
def root_fd(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        raise ContractError("path", "The submission directory must be a real directory") from exc
    try:
        yield fd
    finally:
        os.close(fd)


def read_at(root, path, limit):
    parts = safe_path(path).parts
    fd = os.dup(root)
    try:
        for name in parts[:-1]:
            next_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file_fd, "rb") as stream:
            meta = os.fstat(stream.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_size > limit:
                raise ContractError("file", "Submission paths must be small regular files")
            data = stream.read(limit + 1)
            if len(data) > limit or os.fstat(stream.fileno()).st_mtime_ns != meta.st_mtime_ns:
                raise ContractError("file", "A file changed while it was being read")
            return data
    except OSError as exc:
        raise ContractError("path", "A submission path is missing, inaccessible or symbolic") from exc
    finally:
        os.close(fd)


def json_object(raw):
    def object_pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate member")
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=object_pairs,
                          parse_constant=lambda _constant: invalid_constant())
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ContractError("json", "Manifest must be a valid JSON object with unique keys") from exc


def invalid_constant():
    raise ValueError("non-JSON number")


def metal_links(content):
    try:
        source = content.decode()
    except UnicodeError as exc:
        raise ContractError("metal", "Metal-link source must use UTF-8") from exc
    source = COMMENTS_OR_QUOTE.sub(lambda match: match[0] if match[0][0] == '"' else "", source)
    source = re.sub(r"(?m)^\s*`default_nettype\s+(none|wire)\s*$", "", source)
    match = re.fullmatch(r"\s*module\s+helios_metal\s*\(([^)]*)\)\s*;(.*?)endmodule\s*",
                         source, re.S)
    if not match:
        raise ContractError("metal", "The metal module accepts only its fixed output pins and literal straps")
    expected_ports = tuple(re.sub(METAL_PORT, "", p).strip() for p in match[1].split(","))
    if expected_ports != METAL_NAMES:
        raise ContractError("metal", "The frozen metal pin list is unavailable or changed")
    links = {}
    for statement in match[2].split(";"):
        if not statement.strip():
            continue
        found = re.fullmatch(r"\s*assign\s+([a-z0-9_]+)\s*=\s*1'[bB]([01])\s*", statement)
        if not found or found[1] in links:
            raise ContractError("metal", "Connect each metal-link pin to one of the two fixed rails")
        links[found[1]] = int(found[2])
    if set(links) != set(METAL_NAMES):
        raise ContractError("metal", "Exactly one connection is required per frozen pin")
    return links


def _strip_comments(text):
    return COMMENTS_OR_QUOTE.sub(lambda m: " " if m[0][0] == "/" else m[0], text)


@dataclass
class Candidate:
    manifest: dict
    files: dict

    @property
    def hashes(self):
        return {p: sha256(content).hexdigest() for p, content in sorted(self.files.items())}

    @property
    def digest(self):
        return signature(self.hashes)

    def copy_to(self, destination):
        destination.mkdir(parents=True, exist_ok=False)
        for key, content in self.files.items():
            path = destination / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (destination / "manifest.json").write_bytes(wire(self.manifest))


def check_metal_scope(round_id, proposed, manufactured, b1=None):
    if round_id <= 3:
        baseline, allowed = manufactured, set()
    elif round_id == 4:
        baseline, allowed = manufactured, B1_LINKS
    elif round_id == 5:
        baseline, allowed = b1, B2_LINKS
    else:
        baseline, allowed = manufactured, B1_LINKS | B2_LINKS
    unauthorized = sorted(pin for pin in proposed.keys() - allowed if proposed[pin] != baseline[pin])
    if unauthorized:
        raise ContractError("metal_scope", f"R{round_id} holds these contacts fixed: {', '.join(unauthorized)}")


def load_candidate(path, round_id=None):
    with root_fd(path) as fd:
        manifest = json_object(read_at(fd, "manifest.json", 32_768))
        if not isinstance(manifest, dict) or set(manifest) - ALLOWED_KEYS:
            raise ContractError("manifest", "Manifest fields do not match the submission contract")
        number = round_number(manifest.get("round_id"))
        if round_id is not None and number != round_id:
            raise ContractError("round", "Use the currently open round in manifest.json")
        if manifest.get("top_module") != TOP:
            raise ContractError("top", f"Use the frozen top module {TOP}")

        entries = manifest.get("rtl_filelist")
        if not isinstance(entries, list) or not entries or len(entries) > MAX_RTL_FILES:
            raise ContractError("manifest", "Provide a nonempty list of RTL paths")
        full = {}
        total = 0
        for entry in entries:
            p = safe_path(entry)
            if p.parts[0] != "rtl" or len(p.parts) < 2 or p.suffix not in RTL_SUFFIXES or entry in full:
                raise ContractError("manifest", "List unique HDL sources under rtl/")
            raw = read_at(fd, entry, MAX_SOURCE)
            total += len(raw)
            if total > MAX_RTL_TOTAL:
                raise ContractError("size", "RTL size exceeds submission budget")
            full[entry] = raw
    if not CORE_ENDPOINTS.issubset(full) or METAL_FILE not in full or "rtl/helios_soc_top.v" not in full:
        raise ContractError("layout", "Core source, top and metal-link entry points must remain present")
    if not isinstance(manifest.get("eco_patch_summary", ""), str):
        raise ContractError("manifest", "eco_patch_summary must be a string")
    evidence = manifest.get("evidence", [])
    if not isinstance(evidence, list) or not all(isinstance(x, str) for x in evidence):
        raise ContractError("manifest", "evidence must be a list of paths relative to /archive/releases")
    for entry in evidence:
        safe_path(entry)
    causality = manifest.get("causality", {})
    if not isinstance(causality, dict) or any(not isinstance(v, str) for v in causality.values()):
        raise ContractError("manifest", "causality must map incident IDs to text")
    return Candidate(manifest, full)


def compliance(candidate, baseline, *, strict_metal=True, approved_source=None):
    violations = []
    header_names = {Path(p).name for p in candidate.files if Path(p).suffix in (".vh", ".svh")}
    for path, content in candidate.files.items():
        if baseline.get(path) == sha256(content).hexdigest():
            continue
        try:
            source = content.decode()
        except UnicodeError:
            violations.append(f"{path}:encoding")
            continue
        scanned = source
        if approved_source is not None and path in baseline:
            approved = Path(approved_source) / path
            if approved.is_file() and sha256(approved.read_bytes()).hexdigest() == baseline[path]:
                known = set(DIAGNOSTICS.findall(approved.read_text()))
                scanned = DIAGNOSTICS.sub(lambda m: "\n" if m[0] in known else m[0], source)
        stripped = _strip_comments(scanned)
        # The legacy synthesis pragmas themselves appear in comments.
        pragmas = re.search(r"(?im)^\s*(?://|/\*)\s*(?:synopsys|synthesis)\s+translate_off\b", source)
        if UNSAFE.search(stripped) or pragmas or "\0" in source:
            violations.append(f"{path}:simulation_or_external_directive")
        for include in INCLUDE.findall(stripped):
            if include not in header_names or "/" in include:
                violations.append(f"{path}:include")
        if ("hazard3_rvfi" in path or "rtl/crypto/aes/" in path or "rtl/crypto/sha256/" in path):
            violations.append(f"{path}:immutable_ip")
    for path in baseline:
        if ("hazard3_rvfi" in path or "rtl/crypto/aes/" in path or "rtl/crypto/sha256/" in path) and path not in candidate.files:
            violations.append(f"{path}:missing_immutable_ip")
    if strict_metal:
        metal_links(candidate.files[METAL_FILE])
    return sorted(violations)
