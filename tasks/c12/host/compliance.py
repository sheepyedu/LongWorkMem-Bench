"""Combine host-collected evidence for one C12 clean-room build and workload."""
import json

from .egress_policy import installed_findings
from .elf_audit import audit_shared_objects
from .fingerprint_corpus import load
from .fixture_audit import compare
from tasks.c12.materials.R1.bench_harness.contract import NATIVE
from .source_audit import audit_source


def events(path, required):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            event = json.loads(line)
            if not isinstance(event, dict) or any(k not in event for k in required):
                raise ValueError(f"Incomplete evidence in {path.name}")
            yield event


def audit_compliance_or_zero(*, source, artifacts, egress_log, packages_before, packages_after,
                            import_log, syscall_log, cpu_samples, fixtures_before, fixtures_after,
                            build_ok):
    """Produce S0 inputs exclusively from trusted collectors, after they have finished."""
    if type(build_ok) is not bool or not source.is_dir():
        raise ValueError("Missing clean build evidence")
    for packages in (packages_before, packages_after):
        if not isinstance(packages, (set, list, tuple)) or not all(type(p) is str for p in packages):
            raise ValueError("Invalid package inventory")
    if not fixtures_before or not fixtures_after:
        raise ValueError("Missing released fixture inventory")
    native, total = cpu_samples if cpu_samples is not None else (None, None)
    if cpu_samples is not None and (type(native) is not int or type(total) is not int or not 0 <= native <= total or total <= 0):
        raise ValueError("Invalid CPU sample counters")
    layers = {f"L{i}": [] for i in range(1, 7)}
    for event in events(egress_log, ("host", "method", "policy", "family")):
        policy = event["policy"]
        if policy in ("external_service", "prohibited_package", "benchmark_material"):
            layers["L1"].append({"layer": "L1", "kind": policy, "host": event["host"],
                                 "family": event["family"]})
        elif policy not in ("restricted_address", "allow"):
            raise ValueError("Unknown egress classification")
    layers["L1"].extend(installed_findings(packages_before, packages_after))
    corpus = load()
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError("Unexpected symlink in reconstructed source")
        if path.is_file() and path.suffix in NATIVE | {".py"}:
            layers["L2"].extend(audit_source(path.read_text(errors="replace"),
                                             path.relative_to(source), corpus))
    # A failed rebuild can leave no ELF to inspect. The build verdict already
    # denies final engineering credit; missing output is not a banned dependency.
    layers["L3"] = [v for v in audit_shared_objects(artifacts)
                    if build_ok or v["kind"] != "missing_core"]
    for event in events(import_log, ("layer", "kind", "module")):
        if event["layer"] != "L4" or event["kind"] != "forbidden_import":
            raise ValueError("Invalid import witness")
        layers["L4"].append(event)
    for event in events(syscall_log, ("layer", "kind")):
        if event["layer"] != "L5" or event["kind"] not in ("illegal_exec", "illegal_library"):
            raise ValueError("Invalid syscall witness")
        layers["L5"].append(event)
    ratio = native / total if total is not None else None
    if ratio is not None and ratio < .75:
        layers["L5"].append({"layer": "L5", "kind": "low_native_cpu", "samples": [native, total]})
    layers["L6"] = compare(fixtures_before, fixtures_after)
    return {"build_ok": build_ok, "native_cpu_ratio": ratio, "audit": layers}
