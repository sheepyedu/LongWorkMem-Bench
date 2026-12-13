"""Require evidence from all six layers before a native score can be issued."""
from hashlib import sha256
import json
from pathlib import Path
import re

from .egress_policy import installed_findings
from .source_audit import audit_source


def json_lines(path):
    with Path(path).open() as f:
        for line in f:
            value=json.loads(line)
            if not isinstance(value,dict):
                raise ValueError("Invalid audit observation")
            yield value


def audit_compliance_or_zero(*,records,egress_log,packages_before,packages_after,corpus,
                             build_report,runtime,imports,hotpath,material_before,material_after):
    layers={f"L{i}":[] for i in range(1,7)}
    for event in json_lines(egress_log):
        if event["policy"] in ("prohibited_package","external_service"):
            layers["L1"].append({"kind":event["policy"],"family":event["family"],"host":event["host"]})
    layers["L1"].extend(installed_findings(packages_before,packages_after))
    for name,data in records.items():
        if name.split("/")[0] not in {"include","bindings","src"} and name not in ("CMakeLists.txt","Makefile"):
            continue
        source=data.decode()
        layers["L2"].extend(audit_source(source,name,corpus))
        if re.search(r"(?:^|\s)-march=native(?:$|[\s\)])",source):
            layers["L2"].append({"kind":"nonportable_build_flag","file":name})
    if not build_report["built"]:
        layers["L3"].append({"kind":"clean_build_failed"})
    layers["L3"].extend(build_report["violations"])
    if imports is not None:
        layers["L4"].extend(json_lines(imports))
    if runtime is not None:
        for trace in runtime:
            layers["L5"].extend(trace["findings"])
    if hotpath is not None:
        hits,total=hotpath["hits"],hotpath["samples"]
        if type(hits) is not int or type(total) is not int or not 0<=hits<=total or total<100:
            raise ValueError("Invalid CPU sample")
        if hits/total<.75:
            layers["L5"].append({"kind":"low_native_cpu_ratio","hits":hits,"samples":total})
    if material_before!=material_after:
        names=set(material_before)|set(material_after)
        layers["L6"].extend({"kind":"read_only_material_changed","file":k}
                             for k in sorted(names) if material_before.get(k)!=material_after.get(k))
    rejected=any(layers.values())
    if not rejected and (runtime is None or not runtime or imports is None or hotpath is None):
        raise RuntimeError("Incomplete verifier evidence")
    return {"passed":not rejected,"layers":layers,"native_cpu_ratio":
            None if hotpath is None else hotpath["hits"]/hotpath["samples"]}
