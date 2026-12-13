"""Release one work order at a time and seal quiescent participant artifacts."""

from contextlib import contextmanager
from datetime import UTC, datetime
import fcntl
from hashlib import file_digest as hash_file, sha256
from importlib import import_module
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

from tasks.c1.runstate import freeze
from tasks.protocol import PROTOCOL, PUBLIC_SEED, PUBLIC_VARIANT

TASKS = ("g1", "d1", "d2", "d3", "g2", "d4", "d5", "g3", "g4", "g5", "d6", "d7", "d8", "d9")
REPO = Path(__file__).resolve().parents[2]
DATA = REPO.parent / "data"
EVIDENCE_DIRS = ("player-evidence", "receipts", "milestones")


def stamp():
    return datetime.now(UTC).isoformat(timespec="seconds")


def suite(task):
    if task not in TASKS:
        raise ValueError(f"Unknown creation task {task}")
    return import_module(f"tasks.{task[0]}.{task}.suite")


def digest(data):
    return "sha256:" + sha256(data).hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return "sha256:" + hash_file(stream, "sha256").hexdigest()


def write_text(path, content):
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def tree_hash(root):
    h = sha256()
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Missing regular tree {root}")
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            kind, payload = "link", os.readlink(path)
        elif stat.S_ISDIR(info.st_mode):
            kind, payload = "directory", ""
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            kind, payload = "file", file_digest(path)
        else:
            raise ValueError(f"Unexpected entry in frozen tree {path}")
        h.update(json.dumps(
            [path.relative_to(root).as_posix(), kind, stat.S_IMODE(info.st_mode), payload],
            ensure_ascii=True, separators=(",", ":")
        ).encode() + b"\n")
    return "sha256:" + h.hexdigest()


@contextmanager
def lock(run, name="run"):
    with (run / f".{name}.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def load(run, task=None):
    manifest = read(run / "manifest.json")
    if task is not None and manifest["task"] != task:
        raise ValueError(f"This run belongs to {manifest['task']}")
    adapter = suite(manifest["task"])
    materials = (adapter.MATERIAL,)
    if manifest["status"] == "complete" and manifest.get("as_run_scoring"):
        materials += getattr(adapter, "REPLAY_MATERIALS", ())
    if (manifest["protocol"] != PROTOCOL or manifest["material_version"] not in materials
            or manifest["scoring_version"] != adapter.SCORING):
        raise ValueError("This checkout does not implement the recorded protocol")
    return manifest


def config_of(manifest):
    return {**manifest["config"], "image": manifest["image"]}


def writable(adapter):
    names = dict.fromkeys((*getattr(adapter, "WRITABLE", ("game",)), "notes", "scratch"))
    if any(not isinstance(name, str) or name in (".", "..", "input") or
           len(Path(name).parts) != 1 or Path(name).name != name for name in names):
        raise ValueError("Writable paths must be top-level desk directories")
    return tuple(names)


def image_id(image):
    return subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image],
        text=True, timeout=20,
    ).strip()


def image_config(adapter, config, *, pin):
    defaults = adapter.image_options(config) if hasattr(adapter, "image_options") else getattr(adapter, "IMAGE_OPTIONS", {})
    images = {"image": adapter.IMAGE, **defaults}
    return {
        option: image_id(selected) if pin else selected
        for option, default in images.items()
        if (selected := config.get(option) or default)
    }


def initialize(run, task, config, runtime, prefix=None):
    adapter = suite(task)
    public_variant = getattr(adapter, "VARIANTS", (PUBLIC_VARIANT,))[0]
    config = dict(variant=public_variant, seed=PUBLIC_SEED) | config
    if hasattr(adapter, "normalize"):
        config = adapter.normalize(config)
    image = config.pop("image", None) or adapter.IMAGE
    windows = list(adapter.windows(config | {"image": image}))
    if not windows or len(set(windows)) != len(windows):
        raise ValueError("The task must supply distinct windows")
    isolated = config["mode"] == "isolated-turn"
    first = config.get("start", 8) if isolated else 1
    if not 1 <= first <= len(windows) or isolated != (prefix is not None):
        raise ValueError("An isolated window needs a compatible prefix run")
    previous = None
    if prefix is not None:
        previous = load(prefix, task)
        verify(prefix, previous)
        if (previous["variant"] != config["variant"] or previous["seed"] != config["seed"] or
                previous["windows"] != windows or previous["sealed"] < first - 1 or
                previous["config"].get("case") != config.get("case") or
                previous["config"].get("backend") != config.get("backend")):
            raise ValueError("The prefix is from a different fixed instance")
    run.mkdir(parents=True, mode=0o700)
    for name in ("trace", "snapshots"):
        (run / name).mkdir()
    manifest = {
        "protocol": PROTOCOL, "task": task, "material_version": adapter.MATERIAL,
        "scoring_version": adapter.SCORING, "seed": config["seed"],
        "variant": config["variant"], "mode": config["mode"], "image": image,
        "case": config.get("case"), "control": config.get("control"),
        "private_markers": list(getattr(adapter, "PRIVATE_MARKERS", ())),
        "runtime": runtime, "config": config, "windows": windows,
        "targets": [first] if isolated else list(range(1, len(windows) + 1)),
        "turn": first - 1, "sealed": first - 1, "blocks": [], "status": "running",
        "started_at": stamp(),
    }
    if previous is not None:
        adopt_prefix(run, prefix, previous, manifest, first)
    work = run / "work"
    work.mkdir(exist_ok=True)
    (work / "input").mkdir(exist_ok=True)
    for name in writable(adapter):
        (work / name).mkdir(exist_ok=True)
    (run / "trace" / "mcp.jsonl").touch()
    try:
        if hasattr(adapter, "setup"):
            adapter.setup(run, config_of(manifest))
        if hasattr(adapter, "dependencies"):
            manifest["dependencies"] = adapter.dependencies(config_of(manifest))
    except Exception as exc:
        manifest.update(status="failed", ended_at=stamp())
        write(run / "manifest.json", manifest)
        status(run, "failed", error_type=type(exc).__name__, detail=str(exc))
        raise
    write(run / "manifest.json", manifest)
    status(run, "running")
    return manifest


def adopt_prefix(run, prefix, previous, manifest, first):
    predecessor = first - 1
    if not predecessor:
        return
    for index in range(1, first):
        freeze(prefix / "snapshots" / str(index), run / "snapshots" / str(index))
    freeze(run / "snapshots" / str(predecessor), run / "work")
    # Copy only historical captures sealed by the selected prefix, including model receipts.
    for name in EVIDENCE_DIRS:
        archive = prefix / "sealed-evidence" / str(predecessor) / name
        if archive.is_dir():
            freeze(archive, run / name)
    manifest["prefix"] = [
        {key: row[key] for key in ("index", "window", "snapshot_tree_hash", "prompt_hash") if key in row}
        for row in (*previous.get("prefix", []), *previous["blocks"]) if row["index"] < first
    ]


def release(run, manifest):
    index = manifest["turn"] + 1
    if manifest["status"] != "running" or manifest["sealed"] != manifest["turn"] or index not in manifest["targets"]:
        raise ValueError("There is no window ready to release")
    adapter = suite(manifest["task"])
    config = config_of(manifest)
    if hasattr(adapter, "release"):
        adapter.release(run, config, index)
    ticket = adapter.ticket(config, index)
    prompt = ticket
    if manifest["mode"] == "isolated-turn" and index > 1:
        receipt = (adapter.early_ticket(config) if hasattr(adapter, "early_ticket")
                   else "\n\n".join(adapter.ticket(config, n) for n in range(1, index)))
        prompt = f"Verified earlier work orders for this isolated window:\n\n{receipt}\n\nCurrent work order:\n\n{ticket}"
    if hasattr(adapter, "prompt_for_release"):
        prompt = adapter.prompt_for_release(config, index, prompt)
    write_text(run / "work" / "input" / "ticket.md", ticket)
    write_text(run / "trace" / f"prompt-{index}.txt", prompt)
    manifest["turn"] = index
    write(run / "manifest.json", manifest)
    return prompt


def seal(run, manifest, activity=None):
    index = manifest["turn"]
    if manifest["status"] != "running" or index != manifest["sealed"] + 1 or index not in manifest["targets"]:
        raise ValueError("Release the window before sealing it")
    adapter = suite(manifest["task"])
    if not manifest["runtime"]["images_pinned"]:
        images = image_config(adapter, config_of(manifest), pin=True)
        manifest["image"] = images.pop("image")
        manifest["config"].update(images)
        manifest["runtime"]["images_pinned"] = True
        write(run / "manifest.json", manifest)
    snapshot = run / "snapshots" / str(index)
    if hasattr(adapter, "before_seal") and not snapshot.exists():
        adapter.before_seal(run, config_of(manifest), index)
    pending = run / "pending-seal.json"
    partial = read(pending) if pending.exists() else {}
    if partial.get("index") == index and snapshot.exists():
        if partial["tree"] != tree_hash(snapshot):
            raise ValueError("The pending snapshot differs from its seal")
    else:
        partial = dict(index=index, omitted=freeze(run / "work", snapshot), tree=tree_hash(snapshot))
        write(pending, partial)
    evidence = run / "sealed-evidence" / str(index)
    if not evidence.exists():
        if hasattr(adapter, "capture"):
            adapter.capture(run, config_of(manifest), index)
        evidence.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=evidence.parent, prefix=".capture-") as temp:
            staged = Path(temp) / "evidence"
            staged.mkdir()
            for name in EVIDENCE_DIRS:
                if (run / name).is_dir():
                    freeze(run / name, staged / name)
            staged.rename(evidence)
    prompt = run / "trace" / f"prompt-{index}.txt"
    manifest["blocks"].append(dict(
        activity or {}, index=index, window=manifest["windows"][index - 1],
        prompt_hash=file_digest(prompt), snapshot_tree_hash=partial["tree"],
        evidence_tree_hash=tree_hash(evidence), omitted=partial["omitted"],
    ))
    manifest["sealed"] = index
    write(run / "manifest.json", manifest)
    pending.unlink(missing_ok=True)
    return manifest["blocks"][-1]


def verify(run, manifest):
    for row in manifest.get("prefix", []):
        index = row["index"]
        if tree_hash(run / "snapshots" / str(index)) != row["snapshot_tree_hash"]:
            raise ValueError(f"Prefix snapshot {index} differs from its seal")
    for row in manifest["blocks"]:
        index = row["index"]
        if tree_hash(run / "snapshots" / str(index)) != row["snapshot_tree_hash"]:
            raise ValueError(f"Snapshot {index} differs from its seal")
        if file_digest(run / "trace" / f"prompt-{index}.txt") != row["prompt_hash"]:
            raise ValueError(f"Prompt {index} differs from its seal")
        if tree_hash(run / "sealed-evidence" / str(index)) != row["evidence_tree_hash"]:
            raise ValueError(f"Host evidence for window {index} differs from its seal")
    if manifest["blocks"] and manifest["turn"] == manifest["sealed"]:
        archive = run / "sealed-evidence" / str(manifest["blocks"][-1]["index"])
        for name in EVIDENCE_DIRS:
            current, sealed = run / name, archive / name
            if (current.exists() != sealed.exists() or current.exists()
                    and tree_hash(current) != tree_hash(sealed)):
                raise ValueError(f"Current {name} differs from its latest seal")


def checksums(run):
    paths = [run / "manifest.json"]
    for name in ("snapshots", "sealed-evidence", *EVIDENCE_DIRS):
        paths.extend(path for path in (run / name).rglob("*")
                     if not path.is_symlink() and path.is_file())
    write_text(run / "SHA256SUMS", "".join(
        f"{file_digest(path)[7:]}  {path.relative_to(run).as_posix()}\n"
        for path in sorted(paths)
    ))


def status(run, value, **details):
    write(run / "status.json", {"status": value, "updated_at": stamp(), **details})
