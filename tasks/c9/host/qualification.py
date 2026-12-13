"""Check that a blind trial is attached to the fully exercised edition, controls and measurements."""
from hashlib import sha256
import json
from pathlib import Path
import statistics
from .release import ROOT,file_sha


def files(directory):
    return sorted(p for p in Path(directory).rglob("*") if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith("."))


def tree_hash(directory):
    root=Path(directory).resolve(strict=True)
    h=sha256(b"archcourt-source-v2\0")
    for p in sorted(root.rglob("*")):
        relative=p.relative_to(root)
        if "__pycache__" in relative.parts or p.name==".DS_Store":continue
        if p.is_symlink():raise ValueError(f"unexpected linked input: {relative}")
        if p.is_dir():continue
        if not p.is_file():raise ValueError(f"non-regular input: {relative}")
        mode=p.stat().st_mode
        h.update(relative.as_posix().encode()+b"\0"+(b"x" if mode & 0o111 else b"-")+bytes.fromhex(file_sha(p)))
    return h.hexdigest()


def inventory(material):
    assets=ROOT/"participant"
    sources=[p for p in files(assets/"services") if "src" in p.parts and p.suffix in (".go",".py") and not p.name.endswith("_test.go")]
    tests=[p for p in files(assets/"services") if "tests" in p.parts or p.name.endswith("_test.go")]
    def describe(items):
        sizes=[p.stat().st_size for p in items]
        quarters=statistics.quantiles(sizes,n=4,method="inclusive") if len(sizes)>1 else [sum(sizes)]*3
        return {"count":len(items),"bytes":sum(sizes),"median_bytes":statistics.median(sizes) if items else 0,
                "p25_bytes":quarters[0],"p75_bytes":quarters[2],
                "source_lines":sum(len(p.read_bytes().splitlines()) for p in items)}
    services=assets/"services"
    by_service={p.name:describe([f for f in sources if f.is_relative_to(p)]) for p in sorted(services.iterdir()) if p.is_dir()}
    return {"source":describe(sources),"source_by_service":by_service,"tests":describe(tests),"infra":describe(files(assets/"infra")),
            "archives":describe(files(Path(material)/"opening")),
            "inbox":[describe(files(Path(material)/"inbox"/f"r{n}")) for n in range(2,6)]}


def errors(cert,material):
    card=json.loads((ROOT/"host/contract.json").read_text())
    defects=[]
    def check(condition,why):
        if not condition:defects.append(why)
    stats=inventory(material);targets=card["assets"]
    for key,goal in [("tests","tests_and_fixtures"),("infra","infrastructure"),("archives","opening_archive")]:
        check(stats[key]["count"]==targets[goal],f"{key} inventory {stats[key]['count']}/{targets[goal]}")
    check(stats["source"]["count"]>targets["pre_expansion_source_files"],"initial service modules have not been expanded")
    check([s["count"] for s in stats["inbox"]]==targets["later_inboxes"],"unmatched stage intake counts")
    for stage in range(1,6):
        work_order=Path(material)/"inbox"/f"r{stage}"/"work-order.md"
        check(work_order.is_file() and file_sha(work_order)==file_sha(ROOT/"orders"/f"{stage:02}.md"),
              f"published work order differs from its edition: R{stage}")
    check(cert.get("material_sha")==tree_hash(material),"material fingerprint differs")
    check(cert.get("source_sha")==tree_hash(ROOT),"task runtime or scoring fingerprint differs")
    controls=cert.get("controls",{})
    starting=controls.get("starter-unchanged",{})
    check(set(starting.get("items",{}))=={r[0] for r in card["checks"]},"unchanged starter lacks a full official score")
    from .authoring.reference_expectation import reference_observation
    from decimal import InvalidOperation
    expected=card["calibration"]["expected_control_intervals"]
    for actor in expected:
        try:
            observed=reference_observation(controls[actor],card,actor)
            check(observed==cert.get("control_observations",{}).get(actor),
                  "control observation differs from its raw score: "+actor)
        except (KeyError,ValueError,InvalidOperation,TypeError) as exc:
            defects.append("incomplete control observation for "+actor+": "+str(exc))
    mutations=cert.get("mutation_matrix",{})
    for n in range(1,15):
        k=f"F{n:02}"
        check(k in mutations and mutations[k].get("detected")==True,"missing mutation validation: "+k)
    minimum=card["calibration"]["search_audit"]["minimum_outside_top_20"]
    lexical=cert.get("retrieval",{})
    check(lexical.get("corpus_basis")=="issued handoffs" and set(lexical.get("issued_packet_sha256",{}))=={"r2","r3","r4","r5"},
          "retrieval check lacks the four issued production handoffs")
    from .materials.retrieval import is_service_source
    participant=ROOT/"participant"
    expected_opening={p.relative_to(participant).as_posix():file_sha(p) for p in files(participant/"services")
                      if is_service_source(p.relative_to(participant))}
    check(lexical.get("opening_sources")==expected_opening,"retrieval check omits or changes initial service source")
    order=Path(material)/"inbox/r1/work-order.md"
    check(order.is_file() and lexical.get("opening_work_order_sha256")==file_sha(order),
          "retrieval check omits or changes the first work order")
    check(lexical.get("outside_top_20_literal_lines",-1)>=minimum,"pooled literal retrieval audit incomplete")
    check(lexical.get("outside_top_20_individual_terms",-1)>=minimum,"individual work-order terms expose causal files")
    check(lexical.get("outside_top_20_either_spelling",-1)>=minimum,"individual words or substrings expose causal files")
    return defects


def verify_certificate(path,material):
    cert=json.loads(Path(path).read_text())
    issues=errors(cert,material)
    anchor=Path(path).resolve().parent
    for attr,digest in (("starter_receipts","starter_score_sha"),("frozen_scale","frozen_scale_sha")):
        location=cert.get(attr)
        if not isinstance(location,str):
            issues.append("missing paired artifact: "+attr);continue
        artifact=anchor/location
        if attr=="starter_receipts":artifact=artifact/"scores.json"
        if not artifact.is_file() or file_sha(artifact)!=cert.get(digest):
            issues.append("mismatched paired artifact: "+attr)
    if not cert.get("desk_image","").startswith("sha256:"):issues.append("unbound participant image")
    if issues:raise ValueError("Edition has outstanding qualification items: "+"; ".join(issues))
    from .edition_proof import collect
    from .starter_identity import verify_starter
    from .provenance import context
    baseline=(anchor/cert["starter_receipts"]).resolve()
    source=anchor/cert["frozen_scale"]
    verified=collect(material,source,anchor/cert["control_runs"],anchor/cert["fault_runs"],anchor)
    if verified!=cert:raise ValueError("certificate differs from observed controls or retrieval results")
    reference=json.loads((baseline/"grade-context.json").read_text())
    if context(material,json.loads(source.read_text()),cert["desk_image"])!=reference:
        raise ValueError("current arena differs from the calibrated runtime")
    verify_starter(baseline,cert["desk_image"])
    return cert
