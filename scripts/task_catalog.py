"""Browse and validate the versioned task directories without running a model."""

import argparse
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = {
    "work": ("W", "Work", "W12 is archived. W13 links to an external release. W14 is unassigned."),
    "code": ("C", "Code", "C11 identifies two distinct workstations. Select by name when comparing scores."),
    "simulation": ("S", "Simulation", "Use the edition in each run manifest when replaying a historical score."),
    "design": ("D", "3D design", "D01–D17 are public question IDs. The D1–D9 packs supply their runtimes. D09 and pack D9 differ."),
    "game": ("G", "Game development", "Use the task-specific build and display environment in each guide."),
}


def references(row):
    yield row["guide"]
    yield from row["evidence"]
    for item in row.get("related", []):
        yield item["path"]


def load(domain, root=ROOT):
    folder = root / "benchmark" / domain
    data = json.loads((folder / "catalog.json").read_text(encoding="utf-8"))
    keys = set()
    for row in data:
        key = row["key"]
        if not re.fullmatch(DOMAINS[domain][0] + r"[0-9]+(?:-[a-z]+)?", key) or key in keys:
            raise ValueError(f"{domain}: invalid or duplicate key {key}")
        keys.add(key)
        if key.split("-")[0] != row["id"]:
            raise ValueError(f"{key}: task ID mismatch")
        for field in ("title", "version", "summary", "notes"):
            if not row[field].strip():
                raise ValueError(f"{key}: missing {field}")
        if not row["path"].startswith("tasks/") or not row["evidence"]:
            raise ValueError(f"{key}: invalid source or missing evidence")
        for name in (row["path"], *references(row)):
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError(f"{key}: invalid path {name}")
    return data


def markdown(domain, rows):
    _, title, intro = DOMAINS[domain]
    lines = [
        f"# {title}", "", "[All categories](../) · [Version records](catalog.json)", "",
        intro, "", "Open a task name for its guide or an ID for the source directory. "
        "Each version links to the first supporting file in the version record.", "",
        "| ID | Guide | Version or scope | Task and release notes | Further reading |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in rows:
        cells = [
            f"[{item['key']}](../../{item['path']}/)",
            f"[{item['title']}](../../{item['guide']})",
            f"[{item['version']}](../../{item['evidence'][0]})",
            f"{item['summary']} {item['notes']}",
            " · ".join(f"[{ref['title']}](../../{ref['path']})" for ref in item.get("related", [])) or "—",
        ]
        lines.append("| " + " | ".join(cell.replace("|", r"\|") for cell in cells) + " |")
    return "\n".join(lines) + "\n"


def verify(domain, write=False, root=ROOT):
    folder = root / "benchmark" / domain
    rows = load(domain, root)
    expected = {"catalog.json", "README.md", *(r["key"] for r in rows)}
    extra = {p.name for p in folder.iterdir()} - expected
    if extra:
        raise ValueError(f"{domain}: unlisted entries {sorted(extra)}")
    for row in rows:
        key = row["key"]
        source = root / row["path"]
        link = folder / key
        target = os.path.relpath(source, folder)
        if not source.is_dir():
            raise ValueError(f"{key}: missing directory {source}")
        for path in references(row):
            if not (root / path).is_file():
                raise ValueError(f"{key}: missing file {path}")
        if write and not link.is_symlink() and not link.exists():
            link.symlink_to(target, target_is_directory=True)
        if not link.is_symlink() or os.readlink(link) != target:
            raise ValueError(f"{key}: expected a relative link to {target}")
    index = folder / "README.md"
    if write:
        index.write_text(markdown(domain, rows), encoding="utf-8")
    if index.read_text(encoding="utf-8") != markdown(domain, rows):
        raise ValueError(f"{domain}: stale README, run python -m scripts.task_catalog --write")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate all guides, version records and links")
    mode.add_argument("--write", action="store_true", help="generate category guides and missing directory links")
    mode.add_argument("--show", metavar="ID", help="print version records for one ID or exact key")
    mode.add_argument("--category", choices=DOMAINS)
    args = parser.parse_args()
    if args.check or args.write:
        for domain in DOMAINS:
            print(domain, verify(domain, write=args.write))
        return
    rows = [row for d in DOMAINS if not args.category or args.category == d for row in load(d)]
    if args.show:
        found = [row for row in rows if args.show.lower() in (row["id"].lower(), row["key"].lower())]
        if not found:
            parser.error(f"unknown task {args.show}")
        print(json.dumps(found, ensure_ascii=False, indent=2))
        return
    for item in rows:
        print(item["key"], item["title"], item["version"], item["guide"], sep="\t")


if __name__ == "__main__":
    main()
