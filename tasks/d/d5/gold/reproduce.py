"""Build a separate authored submission with the standard D13 creation desk."""

import argparse
import hashlib
import os
from pathlib import Path
from tasks.creation import desk
from tasks.creation.run import prepare, play, finish
from tasks.d.d1.blender_runtime import execute
from tasks.d.d5.bridge import call_tool, WRITABLE
from tasks.d.d5.tickets import REFS
from tasks.d.d5.grade import evaluate


def construction_source():
    path = Path(os.environ.get("D13_ATELIER", Path(__file__).with_name("atelier.py")))
    if not path.is_file():
        raise FileNotFoundError(
            "Set D13_ATELIER to the authorized Matsuri construction script"
        )
    source = path.read_bytes()
    if (
        hashlib.sha256(source).hexdigest()
        != "4d3cd63c069c85da04aab512c3e61ec6f81b4f216732969f5ad99d7f130b61b9"
    ):
        raise ValueError("Unrecognized Matsuri construction script")
    return source.decode("utf-8")


def assemble(run, prefix=None):
    source = construction_source()
    config = dict(
        case="d13", variant="single", backend="b0", mode="progressive", images=True
    )
    if prefix:
        config.update(mode="isolated-turn", start=6)
    manifest = prepare(
        run, "d5", config, dict(harness="control"), resolve_image=True, prefix=prefix
    )
    cfg = desk.config_of(manifest)

    def action(i, order):
        print(order.splitlines()[-1], flush=True)
        if i == 1:
            for name in REFS:
                assert (
                    call_tool(run, cfg, "read_reference", dict(name=name))["type"]
                    == "image"
                )
        code = f"step={i}\n" + source + "\ncommission()\n"
        reply = execute(
            cfg["image"], run / "work", code, writable=WRITABLE, prefix="d13-gold"
        )
        if reply["status"]:
            raise RuntimeError(reply["output"][-1800:])
        if i == 7:
            for view in range(6):
                reply = call_tool(
                    run, cfg, "render_multiview", dict(view=view, resolution=1024)
                )
                if reply["status"]:
                    raise RuntimeError(reply)
                print(reply, flush=True)

    with desk.lock(run):
        result = finish(run, manifest, play(run, manifest, action))
    print(result["total"], result["observed_points"], flush=True)
    return result


def make_gallery(root):
    from tasks.c1.runstate import mounted_temporary_directory
    from tasks.d.d1.blender_runtime import _run
    from shutil import copyfile

    run = root / "d13-gold"
    image = desk.load(run, "d5")["image"]
    plates = root / "gallery"
    plates.mkdir()
    with mounted_temporary_directory(prefix="d13-gold-studio-") as scripts:
        script = scripts / "plates.py"
        copyfile(Path(__file__).with_name("plates.py"), script)
        reply = _run(
            image,
            run / "snapshots/8",
            script,
            args=("/output",),
            output=plates,
            timeout=900,
            prefix="d13-gold-studio",
        )
        if reply["status"]:
            raise RuntimeError(reply["output"][-1200:])
    for contacts in desk.read(plates / "clearance.json").values():
        assert not any(contacts.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("blender", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    run = root / "d13-gold"
    result = assemble(run)
    assert result["valid"] and result["total"] == 100
    prefix = assemble(root / "d13-prefix", run)
    assert prefix["scope_complete"] and prefix["observed_points"] == 6
    m = desk.load(run, "d5")
    desk.verify(run, m)
    cfg = desk.config_of(m)
    host = evaluate(run, cfg, host=str(args.blender.resolve()))
    docker = evaluate(run, cfg)

    def checks(rows):
        return [(c.window, c.check_id, c.passed, c.weight) for c in rows]

    assert checks(host) == checks(docker) and all(c.passed for c in host)
    desk.write(
        root / "d13-score.json",
        dict(
            host=sum(c.weight for c in host),
            docker=sum(c.weight for c in docker),
            prefix=prefix["observed_points"],
            memory=result["memory_diagnostics"],
            checks=checks(host),
        ),
    )

    make_gallery(root)
