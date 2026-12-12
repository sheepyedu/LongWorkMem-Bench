"""Assemble a public D02 package, or verify the checked-in package without Blender."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from shutil import copyfile
import struct

from PIL import Image, ImageChops, ImageStat

from plates import PLATES

HERE = Path(__file__).resolve().parent
SCRIPTS = (
    "atelier.py",
    "plates.py",
    "reproduce.py",
    "replay.py",
    "roundtrip.py",
    "stages.py",
    "package.py",
)
PREVIEWS = [f"previews/view-{i:02d}.png" for i in range(8)]
STILLS = [f"gallery/{name}.png" for name in PLATES]
STAGES = ["comparison/white.png", "comparison/paint.png", "comparison/glb.png"]
HISTORY = {"history/cat_white.blend": 1, "history/cat_v1.blend": 3}
FINAL = ["scene/scene.blend", "exports/cat.glb", "exports/cat_spec.json"]
RESULTS = [
    "grade.json",
    "checks.csv",
    "clearance.json",
    "replay.json",
    "roundtrip.json",
    "redraw.json",
    "fit.json",
    "provenance.json",
]
PUBLIC = [
    *SCRIPTS,
    *PREVIEWS,
    *STILLS,
    *STAGES,
    *HISTORY,
    *FINAL,
    *(f"validation/{name}" for name in RESULTS),
]


def check(valid, message):
    if not valid:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def write(path, contents):
    path.write_text(
        json.dumps(contents, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf8"
    )


def sha(data):
    return sha256(data).hexdigest()


def inventory(folder):
    records = {}
    for name in sorted(PUBLIC):
        path = folder / name
        check(path.is_file() and not path.is_symlink(), name)
        data = path.read_bytes()
        records[name] = dict(bytes=len(data), sha256=sha(data))
    return records


def image_hash(path):
    with Image.open(path) as image:
        check(image.format == "PNG" and image.size == (1024, 1024), str(path))
        if path.name.startswith("view-") or path.parent.name == "comparison":
            check(image.mode == "RGBA" and image.getchannel("A").getextrema() == (0, 255), str(path))
        check(max(hi - lo for lo, hi in image.convert("RGB").getextrema()) > 50, str(path))
        return sha(image.convert("RGBA").tobytes())


def reflectance(folder):
    """Compare the textured sculpt and imported GLB without the native hair."""
    with Image.open(folder / STAGES[1]) as paint, Image.open(folder / STAGES[2]) as imported:
        mask = ImageChops.darker(paint.getchannel("A"), imported.getchannel("A"))
        mask = mask.point(lambda value: 255 if value > 250 else 0)
        delta = ImageChops.difference(paint.convert("RGB"), imported.convert("RGB"))
        stats = ImageStat.Stat(delta, mask)
        check(stats.count[0] > 0 and max(stats.mean) < 1, "Unexpected colour shift in the clean GLB")
        return dict(alpha_above=250, pixels=stats.count[0], rgb_mae_8bit=stats.mean)


def glb_details(path, spec):
    raw = path.read_bytes()
    magic, version, length, size, kind = struct.unpack_from("<4sIII4s", raw)
    check((magic, version, length, kind) == (b"glTF", 2, len(raw), b"JSON"), "GLB header")
    gltf = json.loads(raw[20 : 20 + size])
    length, kind = struct.unpack_from("<I4s", raw, 20 + size)
    binary = raw[28 + size :]
    check(
        kind == b"BIN\x00"
        and len(binary) == length
        and len(gltf["buffers"]) == 1
        and "uri" not in gltf["buffers"][0],
        "External data",
    )
    nodes = gltf["nodes"]
    meshes = [n for n in nodes if "mesh" in n]
    check(sorted(n["name"] for n in meshes) == spec["meshes"], "Exported object set")
    check(
        len(meshes) == len(gltf["meshes"]) == 44 and all(n.get("skin") == 0 for n in meshes),
        "Skinned meshes",
    )
    check(
        not gltf.get("cameras") and not gltf.get("extensions", {}).get("KHR_lights_punctual"),
        "Studio objects",
    )
    check(len(gltf["skins"]) == 1, "Skin count")
    bones = [nodes[i]["name"] for i in gltf["skins"][0]["joints"]]
    check(len(bones) == 25 and sorted(bones) == sorted(spec["bones"]), "Bones")
    actions = sorted(a["name"] for a in gltf["animations"])
    check(actions == sorted(spec["actions"]), "Skeletal clips")
    morphs = []
    triangles = 0
    for mesh in gltf["meshes"]:
        if mesh.get("extras", {}).get("targetNames") == ["Slow Blink"]:
            morphs.append(mesh["name"])
        for face in mesh["primitives"]:
            check(
                {"POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0"} <= face["attributes"].keys(),
                mesh["name"],
            )
            check("material" in face and face.get("mode", 4) == 4, mesh["name"])
            triangles += gltf["accessors"][face["indices"]]["count"] // 3
    check(triangles == 7938 and len(morphs) == 8, "Topology or morph mismatch")

    def image_for(texture):
        return gltf["textures"][texture["index"]]["source"]

    colour_maps = {
        image_for(m["pbrMetallicRoughness"]["baseColorTexture"])
        for m in gltf["materials"]
        if "baseColorTexture" in m.get("pbrMetallicRoughness", {})
    }
    normals = {image_for(m["normalTexture"]) for m in gltf["materials"] if "normalTexture" in m}
    check(len(colour_maps) == 7 and len(normals) == 6 and not colour_maps.intersection(normals), "PBR maps")
    textures = []
    for number, entry in enumerate(gltf["images"]):
        view = gltf["bufferViews"][entry["bufferView"]]
        offset = view.get("byteOffset", 0)
        data = binary[offset : offset + view["byteLength"]]
        with Image.open(BytesIO(data)) as im:
            check(
                im.format == "PNG" and list(im.size) == spec["textures"][entry["name"].split(" • ")[0]],
                "Coat texture",
            )
            if number in normals:
                check(im.getpixel((im.width // 2, im.height // 2))[2] > 200, "Tangent direction")
            else:
                im.verify()
        textures.append(sha(data))
    check(len(textures) == 13, "Texture count")
    return dict(
        meshes=len(meshes),
        triangles=triangles,
        actions=actions,
        bones=len(bones),
        blink_morphs=sorted(morphs),
        texture_sha256=sorted(textures),
    )


def fit(full):
    """Distil only public engineering measurements from the official replays."""
    history = {}
    for i in range(1, 6):
        window = f"W{i:02d}"
        state = read(full / f"review/blender/{i:02d}-scene.json")["result"]
        cat = state["cats"]["cat__root"]
        meshes = cat["meshes"]
        check(state["self_contained"] and cat["physical"] and cat["facing"], window)
        closed = [
            key
            for key, m in meshes.items()
            if m["volume"] > 0
            and m["nonmanifold"] == 0
            and m["inconsistent"] == 0
            and m["components"] == 1
            and m["uv"]
        ]
        check(len(closed) == len(meshes), window + " topology")
        bounds = {
            key: cat["roles"][key]["bounds"]
            for key in ("head", "body", "tail", "paw_fl", "paw_fr", "paw_bl", "paw_br")
        }
        contacts = {k: round(v[0][2] - cat["floor"], 6) for k, v in bounds.items() if k.startswith("paw_")}
        tucked = {k: round(bounds[k][0][1] - bounds["body"][0][1], 6) for k in contacts}
        history[window] = dict(
            meshes=len(meshes),
            closed_oriented_with_uv=len(closed),
            bones=len(cat["pose"]),
            triangles=cat["triangles"],
            bounds_m=bounds,
            feet_above_floor_m=contacts,
            paw_setback_m=tucked,
            scene_sha256=sha((full / f"snapshots/{i}/scene/scene.blend").read_bytes()),
        )
    return history


def verify(folder):
    manifest = read(folder / "manifest.json")
    check(inventory(folder) == manifest["files"], "Package contents differ from manifest")
    details = glb_details(folder / "exports/cat.glb", read(folder / "exports/cat_spec.json"))
    check(manifest["glb"] == details, "GLB metadata")
    check(
        len({image_hash(folder / name) for name in PREVIEWS + STILLS + STAGES})
        == len(PREVIEWS + STILLS + STAGES),
        "Duplicate image",
    )
    results = folder / "validation"
    proof = read(results / "provenance.json")
    check((proof["view"], proof["samples"], proof["resolution"]) == (1, 16, 1024), "Comparison camera")
    check(
        proof["inputs"] == {str(i): manifest["seals"][i - 1]["snapshot_tree_hash"] for i in (1, 3, 5)},
        "Comparison sources",
    )
    grade = read(results / "grade.json")
    check(
        grade["valid"]
        and grade["total"] == 100
        and grade["business_denominators"]["passed_checks"] == 21
        and grade["memory_diagnostics"]["retention_auc"] == 1,
        "Gold grade",
    )
    replay = read(results / "replay.json")
    check(
        replay["host"] == replay["docker"] == 100 and replay["delta"] == 0 and replay["equal_rows"] == 33,
        "Replay parity",
    )
    check(
        replay["prefix"]["glb_identical"] and replay["prefix"]["long"] == replay["prefix"]["short"] == 20.8,
        "Isolated W05",
    )
    history = read(results / "fit.json")
    for name, key in {**HISTORY, "scene/scene.blend": 5}.items():
        check(manifest["files"][name]["sha256"] == history[f"W{key:02d}"]["scene_sha256"], name)
    check(history["W04"] == history["W05"], "Neutral scene changed")
    for step in history.values():
        check(
            step["closed_oriented_with_uv"] == step["meshes"]
            and min(step["paw_setback_m"].values()) > 0
            and max(map(abs, step["feet_above_floor_m"].values())) < 0.00001,
            "Physical fit",
        )
    clearance = read(results / "clearance.json")
    check(
        len(clearance["frames"]) == 40 and all(not v["self_hits"] for v in clearance["frames"].values()),
        "Clearance report",
    )
    check(
        clearance["strand_count"] == read(folder / "exports/cat_spec.json")["strand_count"]
        and len(clearance["layers"]) == 11
        and clearance["layers"]["tail"]["max_root_motion_m"] > 0.01,
        "Fibre attachment",
    )
    glb = read(results / "roundtrip.json")
    check(
        glb["sheen_before"] == glb["sheen_imported"] and len(glb["sheen_before"]) == 7,
        "Sheen factors changed",
    )
    check(glb["uv_samples_before"] == glb["uv_samples_imported"], "Colour samples changed")
    check(manifest["coat_comparison"] == reflectance(folder), "Comparison error changed")
    check(
        glb["texture_bytes_identical"] and glb["texture_sha256"] == details["texture_sha256"],
        "Packed images",
    )
    check(
        len(glb["poses"]) == 3 and all(p["max_vertex_distance_m"] < 1e-5 for p in glb["poses"]),
        "Pose drift",
    )
    redraw = read(results / "redraw.json")
    check(sorted(redraw) == PREVIEWS, "Missing redraw")
    for name, record in redraw.items():
        check(record["rgba_sha256"] == record["replay_rgba_sha256"] == image_hash(folder / name), name)
    print(
        f"D02 verified: {len(PUBLIC)} files, 8 turntable views, {len(STILLS)} plates, 3 comparison images, {details['triangles']} triangles"
    )


def assemble(out, dest):
    from tasks.creation import desk

    full = out / "d02-full"
    m = desk.load(full, "d1")
    desk.verify(full, m)
    prefix = out / "d02-prefix"
    desk.verify(prefix, desk.load(prefix, "d1"))
    check(m["case"] == "d02" and m["sealed"] == 5, "Expected sealed D02")
    dest.mkdir(parents=True)

    def include(src, name):
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        copyfile(src, path)

    for name in SCRIPTS:
        include(HERE / name, name)
    snapshots = full / "snapshots"
    for name, index in HISTORY.items():
        include(snapshots / str(index) / "scene/scene.blend", name)
    for name in FINAL + PREVIEWS:
        include(snapshots / "5" / name, name)
    for name in STAGES:
        include(out / "d02-stages" / Path(name).name, name)
    include(out / "d02-stages/provenance.json", "validation/provenance.json")
    for name in STILLS:
        include(out / "d02-gallery" / Path(name).name, name)
    for name in ("grade.json", "checks.csv"):
        include(full / name, "validation/" + name)
    for name in ("replay.json", "roundtrip.json"):
        include(out / ("d02-" + name), "validation/" + name)
    include(out / "d02-gallery/clearance.json", "validation/clearance.json")
    write(dest / "validation/fit.json", fit(full))
    redraw = {}
    for name in PREVIEWS:
        src = dest / name
        check(src.read_bytes() == (snapshots / "4" / name).read_bytes(), name + " changed at W05")
        redraw[name] = dict(
            rgba_sha256=image_hash(src), replay_rgba_sha256=image_hash(out / "d02-redraw" / src.name)
        )
    write(dest / "validation/redraw.json", redraw)
    manifest = dict(
        title="Earl Grey • Four O’Clock",
        build_revision=m["runtime"]["git_revision"],
        case=m["case"],
        material=m["material_version"],
        scoring=m["scoring_version"],
        image=m["image"],
        seals=[
            {k: b[k] for k in ("window", "prompt_hash", "snapshot_tree_hash", "evidence_tree_hash")}
            for b in m["blocks"]
        ],
        files=inventory(dest),
        coat_comparison=reflectance(dest),
        glb=glb_details(dest / "exports/cat.glb", read(dest / "exports/cat_spec.json")),
    )
    write(dest / "manifest.json", manifest)
    verify(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, metavar="PATH")
    args = parser.parse_args()
    if len(args.paths) == 2:
        assemble(*args.paths)
    elif len(args.paths) <= 1:
        verify(args.paths[0] if args.paths else HERE)
    else:
        parser.error("Supply [package] to verify, or RUN_DIR NEW_PACKAGE_DIR to assemble")
