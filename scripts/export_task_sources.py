"""Group the committed tasks tree into real directories in a host-only ZIP."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from scripts.task_catalog import DOMAINS, ROOT


def destination(name, targets):
    """Use the most specific directory, e.g. C11 OrbitCraft before C11 MetaSolver."""
    path = Path(name)
    for parent in path.parents:
        if parent.as_posix() in targets:
            return (Path(targets[parent.as_posix()]) / path.relative_to(parent)).as_posix()
    return "support/" + name


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def export(output):
    revision = git("rev-parse", "HEAD").decode().strip()
    tree = git("rev-parse", revision + ":tasks").decode().strip()
    targets = {}
    catalogs = {}
    for domain in DOMAINS:
        data = git("show", f"{revision}:benchmark/{domain}/catalog.json")
        catalogs[domain] = data
        for row in json.loads(data):
            target = f"{domain}/{row['key']}"
            if row["path"] in targets or target in targets.values():
                raise ValueError(f"Duplicate task directory for {target}")
            targets[row["path"]] = target

    inventory = []
    counts = Counter()
    raw = git("ls-tree", "-r", "-z", revision, "--", "tasks")
    for entry in raw.rstrip(b"\0").split(b"\0"):
        prefix, name = entry.decode().split("\t", 1)
        mode, kind, oid = prefix.split()
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise ValueError(f"Expected a regular source file at {name}")
        out = destination(name, targets)
        counts["/".join(out.split("/")[:2])] += 1
        inventory.append((name, out, mode, oid))
    missing = set(targets.values()) - counts.keys()
    if missing:
        raise ValueError(f"Empty task folders: {sorted(missing)}")

    manifest = ["sha256\tmode\tarchive_path\trepository_path"]
    # Read only Git objects. Local run data, credentials and uncommitted edits stay out.
    with ZipFile(output, "x", ZIP_DEFLATED) as z:
        with subprocess.Popen(["git", "cat-file", "--batch"], cwd=ROOT,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            for name, out, mode, oid in inventory:
                proc.stdin.write((oid + "\n").encode())
                proc.stdin.flush()
                blob, kind, size = proc.stdout.readline().decode().split()
                if blob != oid or kind != "blob":
                    raise ValueError(f"Missing source for {name}")
                data = proc.stdout.read(int(size))
                if len(data) != int(size) or proc.stdout.read(1) != b"\n":
                    raise ValueError(f"Incomplete source for {name}")
                info = ZipInfo(out)
                info.external_attr = int(mode, 8) << 16
                z.writestr(info, data, compress_type=ZIP_DEFLATED)
                manifest.append(f"{hashlib.sha256(data).hexdigest()}\t{mode}\t{out}\t{name}")
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Reading Git objects failed")
        for domain, data in catalogs.items():
            z.writestr(f"{domain}/catalog.json", data)
        z.writestr("manifest.tsv", "\n".join(manifest) + "\n")
        z.writestr("README.md", f"""# LongWorkMem-Bench task sources

Commit `{revision}` · tasks tree `{tree}`

This host-only reference archive includes graders and reference solutions. Keep it outside participant workspaces.
Each category contains its selected task folders and version records. Shared modules, older editions and auxiliary
files are under `support/tasks/`. The W13 guide points to external artifacts. Paths in guides refer to the original
checkout. Use that checkout for execution, Docker builds and replay. See `manifest.tsv` for original paths and digests.
""")
    print(f"{len(targets)} entries, {len(inventory)} files from {revision}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new ZIP file to create from HEAD")
    export(parser.parse_args().output)
