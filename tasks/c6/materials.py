"""Construct the participant's offline monorepo from public files and pinned releases."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import os
import tempfile
import tarfile

HERE = Path(__file__).resolve().parent
from tasks.protocol import C6_MATERIAL as MATERIAL, C6_SCORING as SCORING
PORTS = (
    "Aberdeen", "Bergen", "Bremerhaven", "Cork", "Dover", "Esbjerg",
    "Felixstowe", "Gothenburg", "Hamburg", "Immingham", "Kiel", "Leith",
    "Malmo", "Newcastle", "Oslo", "Plymouth", "Riga", "Southampton",
    "Tallinn", "Umea", "Visby", "Wilhelmshaven", "Ystad", "Zeebrugge",
)
# Frozen minimal manifests select the runtime features used by the appliance.
# Every source release retains its license, original manifest and provenance.
CRATES = {
    "cfg-if": ("1.0.0", []), "crc32fast": ("1.4.2", ["cfg-if"]),
    "itoa": ("1.0.15", []), "ryu": ("1.0.20", []), "memchr": ("2.7.4", []),
    "serde": ("1.0.219", []), "serde_json": ("1.0.140", ["serde", "ryu", "memchr", "itoa"]),
    "regex-lite": ("0.1.6", []), "snap": ("1.1.1", []),
}

def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as staged:
        try:
            json.dump(data,staged,indent=2,ensure_ascii=False)
            staged.write("\n")
            staged.flush()
            os.fsync(staged.fileno())
            os.replace(staged.name,path)
        finally:
            Path(staged.name).unlink(missing_ok=True)

def manifest(path, name, edition, dependencies, features="", version="1.0.0", extra=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["[package]", f'name = "{name}"', f'version = "{version}"', f'edition = "{edition}"', extra, "[dependencies]"]
    for key, route in dependencies.items():
        lines.append(f'{key} = {{ path = "{route}" }}')
    path.write_text("\n".join(lines) + "\n" + features + "\n")

def vendor(root):
    import tomllib
    with tarfile.open(HERE / "assets/vendor.tar.gz") as archive:
        for member in archive:
            parts = Path(member.name).parts
            if len(parts) < 2 or parts[1].rsplit("-", 1)[0] not in CRATES:
                continue
            archive.extract(member, root, filter="data")
    for name, (version, deps) in CRATES.items():
        folder = root / "vendor" / f"{name}-{version}"
        path = folder / "Cargo.toml"
        original = tomllib.loads(path.read_text())
        path.rename(folder / "Cargo.toml.upstream")
        features = original.get("features", {})
        # Strip only optional/dev dependencies absent in the offline appliance.
        kept = {k:[v for v in vs if v in features or v.split("/")[0] in deps] for k,vs in features.items()}
        table = "[lints.rust]\nunexpected_cfgs = 'allow'\n\n[features]\n" + "\n".join(f"{k} = {json.dumps(v)}" for k,v in kept.items())
        manifest(path, name, original["package"].get("edition", "2015"),
                 {d: f"../{d}-{CRATES[d][0]}" for d in deps}, table, version,
                 'autobenches = false\nautotests = false\nautoexamples = false')
    for name, location, deps in [
        ("harbor-disk", "platform", ["serde_json"]), ("harbor-store", "services", ["serde_json", "crc32fast","snap"]),
        ("quay-logfmt", "services", ["regex-lite"]),
    ]:
        paths = {d:f"../../vendor/{d}-{CRATES[d][0]}" for d in deps}
        if name == "harbor-store":
            paths["harbor-disk"] = "../../platform/harbor-disk"
        manifest(root / location / name / "Cargo.toml", name, "2021", paths)
    (root / "Cargo.toml").write_text('[workspace]\nresolver="2"\nmembers=["services/harbor-store","services/quay-logfmt","platform/harbor-disk"]\nexclude=' + json.dumps(["vendor/"+name+"-"+v for name,(v,_) in CRATES.items()]) + '\n')

def csv_file(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(header)
        writer.writerows(rows)

def station(root, index, port):
    station_id = port.lower()
    account = f"archive:{station_id}/invoice"
    cold = root / "fixtures" / "cold" / station_id
    when = f"2026-04-{index+1:02}T00:15:00+02:00"
    cents = 18500 + index * 317
    record = dict(key=account,value=str(cents),at=when,format="v1")
    write(cold / "catalog.json", {"entries":[record]})
    body = json.dumps({"lsn":1,"writes":[{"key":account,"value":str(cents)}]},separators=(",",":")).encode()
    import struct, zlib
    (cold/"wal.v1").write_bytes(struct.pack("<II",len(body),zlib.crc32(body))+body)
    berth = {"id":f"{station_id}-east","depth_cm":1020+index*9,"available_from":360,"available_until":1080}
    request = {"draft_cm":1000+index,"arrival":510+index,"berths":[berth]}
    write(root/"services/berth-scheduler/deployments"/station_id/"windows.json",request)
    write(root/"services/berth-scheduler/acceptance"/station_id/"assignment.json",{"berth":berth["id"]})
    billing = root/"services/billing-reconciler/settlements"/station_id
    csv_file(billing/"invoices.csv",["key","value","at"],[(account,cents,when)])
    csv_file(billing/"receipts.csv",["account","cents"],[(account,cents-125*index)])
    write(billing/"close.json",{account:125*index})
    write(root/"ops/config"/station_id/"production.json",dict(station=station_id,cold_backup=f"fixtures/cold/{station_id}",reader="v1",owner="platform"))
    write(root/"ops/config"/station_id/"routing.json",dict(region="north" if index%2 else "west",berth=berth["id"],invoice=account))
    write(root/"ops/incidents"/station_id/"cold-receipt.json",dict(station=station_id,through_lsn=1,
          wal_sha256=hashlib.sha256((cold/"wal.v1").read_bytes()).hexdigest(),received_at=when))
    (root/"ops/incidents"/station_id/"handover.md").write_text(
        f"# {port} terminal handover\n\nThe signed cold receipt includes {account} through LSN 1. "
        f"The berth service reserves {berth['id']} from minute 360 to 1080. "
        f"Billing expects {125*index} cents outstanding after the bank receipt.\n")

def setup(root):
    shutil.copytree(HERE/"public", root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
    vendor(root)
    for index, port in enumerate(PORTS):
        station(root,index,port)
    for name in ("notes","out","data","tickets","scratch"):
        (root/name).mkdir()
    return inventory(root)

def inventory(root):
    counts = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        category = ("vendor" if rel.parts[0]=="vendor" else "tests" if "tests" in rel.parts else "legacy_binary" if rel.name=="v0-inspector" else "operations" if rel.parts[0]=="ops"
                    else "fixtures" if rel.parts[0]=="fixtures" or path.suffix in {".csv",".json",".v1"}
                    else "business")
        entry = counts.setdefault(category,dict(files=0,source_lines=0))
        entry["files"] += 1
        if path.suffix in {".rs",".py",".c",".sh"}:
            entry["source_lines"] += len(path.read_bytes().splitlines())
    return counts
