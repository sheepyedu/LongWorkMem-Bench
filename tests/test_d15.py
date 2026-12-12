"""D15 contracts, delivery guards and six independent Blender fixtures."""

import base64
import copy
import json
import os
from pathlib import Path
import shutil

import pytest
from PIL import Image

from tasks.creation import desk, live, audit, visual_review
from tasks.d.d7 import (
    calibrate,
    checks,
    compare,
    delivery,
    grade,
    reference,
    runtime,
    suite,
    tickets,
    witness,
)
from tasks.d.d7.record_codex import body
from tasks.w1.gateway import translate

CFG = dict(
    case="d15",
    backend="b0",
    variant="single",
    images=True,
    mode="progressive",
    image=suite.IMAGE,
)
MATRIX = os.getenv("D15_MATRIX")
REF = Path(MATRIX or ".") / "d15-reference"


def test_fixed_instance():
    assert len(suite.windows(CFG)) == 8
    assert suite.ISOLATED_WINDOW == 6 and suite.VARIANTS == ("single",)
    for update in [
        dict(images=False),
        dict(variant="B"),
        dict(mode="one-click"),
        dict(mode="isolated-turn", start=5),
    ]:
        with pytest.raises(ValueError):
            suite.normalize(CFG | update)
    assert all("yukino__root__" + p in tickets.ticket(CFG, 1) for p in tickets.PARTS)
    assert tickets.SIZE not in tickets.ticket(CFG, 6)
    assert tickets.LAYER not in tickets.ticket(CFG, 6)
    assert set(visual_review.RUBRICS["d7"]) >= {"costume", "pose", "volume"}


@pytest.mark.parametrize("stage", range(1, 9))
def test_no_future_names_in_tools_errors_or_orders(tmp_path, stage):
    desk.write(tmp_path / "manifest.json", {"turn": stage})
    public = [tickets.ticket(CFG, stage), json.dumps(live.specs(suite, CFG))]
    for name, args in [
        ("render_multiview", {"view": 1, "pose": "unknown"}),
        ("read_preview", {"view": 5, "pose": "neutral"}),
        ("read_reference", {"region": "../secret"}),
    ]:
        with pytest.raises(ValueError) as err:
            suite.call_tool(tmp_path, CFG, name, args)
        public.append(str(err.value))
    if stage < 5:
        with pytest.raises(ValueError) as err:
            suite.call_tool(
                tmp_path, CFG, "render_multiview", dict(pose="POSE_CURTSY", view=1)
            )
        public.append(str(err.value))
    for script in ("public.py", "render.py"):
        public.append((runtime.PROGRAMS / script).read_text())
    terms = {
        4: ["__rig", "yukino_v1.blend", "serene", "blink"],
        5: ["POSE_CURTSY"],
        6: ["ballroom"],
        8: ["yukino_spec.json", "yukino.glb"],
    }
    forbidden = [
        *suite.PRIVATE_MARKERS,
        "D15-",
        "grade.py",
        "controls.py",
        "memory_protect",
        "scoring_version",
        "retention_auc",
    ]
    for n, words in terms.items():
        if stage < n:
            forbidden.extend(words)
    assert not any(x in text for text in public for x in forbidden)


def test_sheet(tmp_path):
    suite.setup(tmp_path, CFG)
    assert {s["name"] for s in suite.tools(CFG)} - {
        s["name"] for s in suite.tools({})
    } == {"read_preview", "read_reference"}
    with Image.open(reference.SOURCE) as image:
        for region, box in reference.CROPS.items():
            r = suite.call_tool(tmp_path, CFG, "read_reference", dict(region=region))
            path = tmp_path / f"work/input/references/{region}.png"
            assert base64.b64decode(r["data"]) == path.read_bytes()
            with Image.open(path) as cut:
                assert cut.tobytes() == image.crop(box).tobytes()
    with pytest.raises(ValueError):
        suite.call_tool(
            tmp_path, CFG | {"images": False}, "read_reference", {"region": "full"}
        )
    p = tmp_path / "work/input/references/detail.png"
    p.unlink()
    p.symlink_to(reference.SOURCE)
    with pytest.raises(ValueError):
        suite.call_tool(tmp_path, CFG, "read_reference", dict(region="detail"))


def test_transport():
    name = "mcp__creation__read_reference"
    block = dict(
        type="image", source=dict(type="base64", media_type="image/jpeg", data="abcd")
    )
    msg = dict(type="tool_result", tool_use_id="id", content=[block])
    query = dict(model="m", max_tokens=30, messages=[dict(role="user", content=[msg])])
    payload = translate(query, {}, allowed={name}, model="m")
    assert (
        payload["messages"][-1]["content"][-1]["image_url"]["url"]
        == "data:image/jpeg;base64,abcd"
    )
    assert body("Authorization: hidden") is None
    assert (
        body(
            'codex_http_client::transport: POST to https://local/responses: {"model":"m","input":[]}'
        )
        is not None
    )


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        {},
        {"shape_keys": {}},
        {"triangles": True},
        {"glb": "../yukino.glb"},
        {"shape_keys": ["blink", "blink", "smile"]},
        {"parts": [{}]},
    ],
)
def test_schema(tmp_path, data):
    valid = dict(
        edition="Ballroom",
        glb="exports/YUKINO.GLB",
        action="pose_curtsy",
        shape_keys=["smile", "serene", "BLINK"],
    )
    assert delivery.spec(valid, {}) and delivery.spec(valid | dict(notes=None), {})
    assert not delivery.spec(valid | data if data else data, {})
    p = tmp_path / "bad.json"
    for raw in ['{"a":1,"a":2}', "NaN", "1e999", "{"]:
        p.write_text(raw)
        assert delivery.read_json(p) is None


@pytest.fixture
def evidence():
    if not MATRIX:
        pytest.skip("Set D15_MATRIX to the sealed six control runs")
    return desk.read(REF / "review/d15/evidence.json")


@pytest.mark.parametrize("name", suite.CONTROLS)
def test_matrix(evidence, name):
    run = Path(MATRIX) / ("d15-" + name)
    desk.verify(run, desk.load(run, "d7"))
    calibrate.validate(run, name)
    report = desk.read(run / "d15-offline.json")
    assert report["host"] == report["container"] and report["delta"] == 0


def test_every_check(evidence):
    rows = grade.rubric(evidence)
    assert all(c.passed for c in rows)
    assert (
        sum(c.weight for c in rows) == 100 and len([c for c in rows if c.weight]) == 16
    )
    assert sum(compare.score_window(evidence["scenes"]).values()) == 22
    assert (
        len([c for c in rows if not c.weight and c.check_id == "D15-RETAIN-COMMISSION"])
        == 5
    )


def failures(e):
    return {r.check_id[4:] for r in grade.rubric(e) if r.weight and not r.passed}


@pytest.mark.parametrize("attr", ["solid", "uv", "visible"])
def test_underlayer(evidence, attr):
    evidence["scenes"]["6"]["parts"]["bodice"][attr] = False
    assert failures(evidence) == {"CAPE-OFF-BODICE"}


def test_empty_back(evidence):
    evidence["scenes"]["6"]["bodice"]["rear_hits"] = 0
    assert failures(evidence) == {"CAPE-OFF-BODICE"}


@pytest.mark.parametrize("role", checks.ICE)
def test_ice(evidence, role):
    mat = evidence["scenes"]["6"]["parts"][role]["materials"][0]["values"]
    mat["Roughness"] = 0.151
    assert failures(evidence) == {"CRYSTAL-UPGRADE"}
    mat.update(Roughness=0.15)
    mat["Coat Weight"] = 0
    assert failures(evidence) == {"CRYSTAL-UPGRADE"}


def test_name_isolation(evidence):
    for s in [
        *evidence["scenes"].values(),
        evidence["archive"]["scene"],
        evidence["loaded"],
    ]:
        p = s["parts"]
        p["anklet"] = p.pop("ankle_bell_l")
        p["anklet"]["name"] = "anklet"
        skin = s.get("rig", {}).get("skin", {})
        if "ankle_bell_l" in skin:
            skin["anklet"] = skin.pop("ankle_bell_l")
    assert failures(evidence) == {"LAYERED-BLOCKOUT"}
    del evidence["loaded"]["parts"]["anklet"]
    assert "GLB-ROUNDTRIP" in failures(evidence)


def test_negative_signatures(evidence):
    for stage, k, field in [
        (5, "hair_bow", "signature"),
        (6, "ankle_bell_l", "skin"),
        (8, "back_bow", "signature"),
    ]:
        data = copy.deepcopy(evidence)
        data["scenes"][str(stage)]["parts"][k][field] = "changed"
        assert failures(data) == {"PROTECT-ANKLES-HAIR"}
    evidence["archive"]["scene"]["parts"]["cape"]["signature"] = "other"
    assert failures(evidence) == {"ARCHIVE-INTEGRITY"}


def test_damaged_scene_or_import(evidence):
    evidence["loaded"] = {"error": "broken"}
    evidence["archive"]["same"] = False
    evidence["scenes"]["5"]["pose"]["clear"] = False
    evidence["scenes"]["2"]["parts"]["body"]["solid"] = False
    evidence["scenes"]["4"]["rig"]["moved"] = {}
    assert failures(evidence) == {
        "GLB-ROUNDTRIP",
        "ARCHIVE-REOPEN",
        "ARCHIVE-INTEGRITY",
        "POSE-CURTSY",
        "TOPOLOGY-BUDGET",
        "PRINCESS-RIG",
    }


def test_real_resave_and_pixels(evidence, tmp_path):
    w = tmp_path / "snapshots/7"
    shutil.copytree(REF / "snapshots/7", w)
    path = w / "previews/neutral-00.png"
    receipt = desk.read(REF / "sealed-evidence/7/receipts/renders/neutral-00.json")
    image = desk.load(REF, "d7")["image"]
    code = 'import bpy; bpy.context.scene["resaved"]=1; bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)'
    from tasks.d.d1.blender_runtime import execute

    assert (
        execute(image, w, code, writable=runtime.WRITABLE, prefix="d15-resave")[
            "status"
        ]
        == 0
    )
    assert desk.file_digest(w / runtime.SCENE) != receipt["scene_sha256"]
    cache = {}
    assert witness.witnessed(
        tmp_path, path, receipt, "neutral", 0, image, cache, witness.render_pixels
    )
    assert cache[("neutral", 0)] == witness.pixels(path)
    assert not witness.witnessed(
        tmp_path,
        path,
        receipt,
        "neutral",
        0,
        image,
        {("neutral", 0): "different"},
        witness.render_pixels,
    )
    path.write_bytes(b"replaced")
    assert not witness.witnessed(
        tmp_path, path, receipt, "neutral", 0, image, cache, witness.render_pixels
    )


def test_public_measures_and_isolation(evidence, tmp_path):
    w = tmp_path / "work"
    shutil.copytree(REF / "snapshots/4", w)
    desk.write(tmp_path / "manifest.json", dict(turn=4))
    for tool, args in [
        ("get_scene_hierarchy", {}),
        ("get_bounding_box", dict(name="yukino__root__hair")),
        ("inspect_mesh_stats", {}),
        ("ray_probe", dict(origin=[0, -2, 1.34], direction=[0, 1, 0], distance=4)),
    ]:
        r = suite.call_tool(tmp_path, CFG, tool, args)
        assert r and "error" not in r and "POSE_CURTSY" not in json.dumps(r)
        if tool == "inspect_mesh_stats":
            assert r["parts"]["yukino__root__bodice"]["uv_area"] > 0
    bad = suite.call_tool(tmp_path, CFG, "inspect_mesh_stats", dict(action="BAD"))
    assert "error" in bad and "POSE_CURTSY" not in str(bad)
    result = live.execute(
        tmp_path,
        suite,
        CFG,
        "ls /sys/class/net && grep -E 'Cap(Eff|Bnd)|NoNewPrivs' /proc/self/status && test ! -w input && test ! -e /var/run/docker.sock && test -z \"$OPENAI_API_KEY$DEEPSEEK_API_KEY$CREATION_UPSTREAM_KEY\"",
    )
    assert result["status"] == 0 and "eth0" not in result["output"]
    assert result["output"].count("0000000000000000") >= 2


def test_empty_partial():
    for n in range(1, 9):
        assert not any(
            row.awarded
            for row in grade.rubric({"scenes": {str(i): {} for i in range(1, n + 1)}})
        )


def test_blind_panel(evidence, monkeypatch):
    from tasks.d.d7.panel import review

    before = desk.file_digest(REF / "grade.json")

    def judge(frames, rubric, scale):
        assert [f.stem for f in frames] == [f"{i:02d}" for i in range(7)]
        assert all("reference" not in str(f) for f in frames)
        return dict.fromkeys(rubric, 2)

    monkeypatch.setattr(visual_review, "fixture", judge, raising=False)
    result = review(REF, "test-fixture", "tasks.creation.visual_review:fixture")
    assert result["mean"] == 2 and before == desk.file_digest(REF / "grade.json")


def test_forbidden_inventory_and_degenerate_uv(evidence):
    evidence["scenes"]["6"]["names"].append("yukino__root__cape.001")
    evidence["scenes"]["3"]["parts"]["bodice"]["uv"] = False
    evidence["loaded"]["parts"]["head"]["uv"] = False
    assert failures(evidence) == {"CAPE-OFF-BODICE", "UV-COVERAGE", "GLB-ROUNDTRIP"}


def test_thresholds(evidence):
    scene = evidence["scenes"]["2"]
    p = scene["parts"]["underskirt"]
    for ratio, ok in [(0.749, False), (0.75, True), (1.25, True), (1.251, False)]:
        p["bounds"][0][1] = 0
        p["bounds"][1][1] = checks.span(scene, "underskirt")[0] * ratio
        assert checks.dimensions(scene)["volume"] is ok
    for k in checks.BELLS:
        s = copy.deepcopy(evidence["scenes"]["3"])
        for m in s["parts"][k]["materials"]:
            m["values"]["Metallic"] = 0.799
        assert not checks.palette(s)["gilt"]


def test_trace_rejects_missing_transcoded_image():
    name = "mcp__creation__read_preview"
    events = [
        dict(type="system", subtype="init", session_id="s", model="m", tools=[name]),
        dict(
            type="assistant",
            message=dict(
                content=[dict(type="tool_use", name=name, id="img", input={})]
            ),
        ),
        dict(
            type="user",
            message=dict(
                content=[dict(type="tool_result", tool_use_id="img", content=[])]
            ),
        ),
        dict(type="result"),
    ]
    with pytest.raises(ValueError):
        audit._claude_receipts(events, "s", "m", {"read_preview"})


def test_shared_parent_is_not_the_only_effective_bone():
    moved = {
        "head": ["head"],
        "underskirt": ["pelvis", "skirt"],
        "back_bow": ["pelvis", "ribbon"],
        "hair_bun_l": ["bun.L"],
        "hair_bun_r": ["bun.R"],
    }
    assert checks.independent_controls(moved)
    moved["back_bow"] = ["pelvis"]
    assert checks.independent_controls(moved)
    moved["underskirt"] = ["pelvis"]
    assert not checks.independent_controls(moved)


def test_panel_allows_only_added_gilt_faces():
    old = {"panel": [("a", 0), ("b", 1)]}
    new = {
        "panel": [("a", 0), ("b", 1), ("c", 1)],
        "materials": [
            dict(slot=1, values={"Base Color": [0.92, 0.55, 0.04], "Metallic": 0.9})
        ],
    }
    assert checks.intact_panel(old, new)
    assert not checks.intact_panel(old, new | {"panel": [("a", 0), ("c", 1)]})
    assert not checks.intact_panel(old, new | {"panel": [("a", 0), ("b", 1), ("c", 0)]})


@pytest.mark.parametrize("mesh_name", ["Sphere.005", "yukino__root__head"])
def test_morph_mesh_name_does_not_replace_glb_node(evidence, tmp_path, mesh_name):
    import struct
    from tasks.d.d1.blender_runtime import NO_SCENE

    work = tmp_path / "d15-import"
    (work / "exports").mkdir(parents=True)
    blob = (REF / "snapshots/8/exports/yukino.glb").read_bytes()
    n = struct.unpack("<I", blob[12:16])[0]
    doc = json.loads(blob[20 : 20 + n])
    head = next(node for node in doc["nodes"] if node["name"] == "yukino__root__head")
    doc["meshes"][head["mesh"]]["name"] = mesh_name
    chunk = json.dumps(doc).encode()
    chunk += b" " * (-len(chunk) % 4)
    out = work / "exports/yukino.glb"
    out.write_bytes(
        blob[:8]
        + struct.pack("<II", len(blob) - n + len(chunk), len(chunk))
        + blob[16:20]
        + chunk
        + blob[20 + n :]
    )
    scene = evidence["scenes"]["8"]
    assert delivery.node_inventory(out, scene)
    loaded = runtime.probe(
        suite.IMAGE, work, {"file": "exports/yukino.glb"}, scene=NO_SCENE
    )
    assert delivery.roundtrip(scene, loaded)


def test_review_requires_original_scoring_revision(evidence):
    with pytest.raises(ValueError, match="original D15"):
        compare.compare(REF, REF, review_v1=True)


@pytest.mark.parametrize("offset,expected", [(0, True), (5, False)])
def test_real_ramp_on_assigned_skirt_faces(evidence, tmp_path, offset, expected):
    from tasks.d.d1.blender_runtime import execute

    w = tmp_path / "d15-ramp"
    shutil.copytree(REF / "snapshots/3", w)
    code = """
import bpy
o=bpy.data.objects['yukino__root__underskirt']
m=bpy.data.materials.new('test-skirt')
m.use_nodes=True
o.data.materials.clear()
o.data.materials.append(m)
for face in o.data.polygons:face.material_index=0
nodes=m.node_tree.nodes
connect=m.node_tree.links.new
tc=nodes.new('ShaderNodeTexCoord')
sep=nodes.new('ShaderNodeSeparateXYZ')
mr=nodes.new('ShaderNodeMapRange')
mr.inputs['From Min'].default_value=min(v.co.z for v in o.data.vertices)+OFFSET
mr.inputs['From Max'].default_value=max(v.co.z for v in o.data.vertices)+OFFSET
ramp=nodes.new('ShaderNodeValToRGB')
ramp.color_ramp.elements[0].color=(.08,.52,.97,1)
ramp.color_ramp.elements[1].color=(.99,.99,1,1)
connect(tc.outputs['Object'],sep.inputs['Vector'])
connect(sep.outputs['Z'],mr.inputs['Value'])
connect(mr.outputs['Result'],ramp.inputs['Fac'])
connect(ramp.outputs['Color'],nodes['Principled BSDF'].inputs['Base Color'])
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
""".replace(
        "OFFSET", str(offset)
    )
    assert (
        execute(suite.IMAGE, w, code, writable=runtime.WRITABLE, prefix="d15-ramp")[
            "status"
        ]
        == 0
    )
    data = runtime.probe(suite.IMAGE, w, {})
    assert data["parts"]["underskirt"]["materials"][0]["ramp"]
    assert checks.palette(data)["bands"] is expected


@pytest.mark.parametrize("tool", ["read_preview", "read_reference"])
def test_ordered_native_transcoding(tool):
    from io import BytesIO
    from tasks.d.d7.receipts import original_preview

    def encode(img, fmt):
        fp = BytesIO()
        img.save(fp, format=fmt, quality=90)
        return dict(
            type="image",
            mimeType="image/" + fmt.lower(),
            data=base64.b64encode(fp.getvalue()).decode("ascii"),
        )

    pic = Image.new("RGB", (1200, 801), (0, 32, 64))
    pic.paste((255, 242, 230), (225, 122, 855, 760))
    png = encode(pic, "PNG")
    jpeg = encode(pic, "JPEG")
    call = (tool, dict(region="full") if tool == "read_reference" else dict(view=0))
    queue = [(*call, png)]
    for bad in (
        jpeg | dict(data="not base64!"),
        jpeg | dict(data=""),
        encode(pic.resize((512, 512)), "JPEG"),
        encode(pic.transpose(Image.Transpose.FLIP_TOP_BOTTOM), "JPEG"),
    ):
        with pytest.raises(ValueError):
            original_preview(call, bad, queue)
        assert len(queue) == 1
    with pytest.raises(ValueError):
        original_preview((tool, {}), jpeg, queue)
    other = Image.new("RGB", pic.size, (125, 80, 200))
    queue.append((*call, encode(other, "PNG")))
    with pytest.raises(ValueError):
        original_preview(call, encode(other, "JPEG"), queue)
    assert original_preview(call, jpeg, queue) == png and len(queue) == 1
    assert (
        original_preview(call, encode(other, "JPEG"), queue) == encode(other, "PNG")
        and not queue
    )
    with pytest.raises(ValueError):
        original_preview(call, jpeg, queue)


def test_pinned_rgba_sheet_and_native_audit(tmp_path):
    from io import BytesIO

    suite.setup(tmp_path, CFG)
    args = dict(region="full")
    png = suite.call_tool(tmp_path, CFG, "read_reference", args)
    with Image.open(reference.SOURCE) as im:
        out = BytesIO()
        im.convert("RGB").save(out, format="JPEG", quality=90)
    src = dict(
        type="base64",
        media_type="image/jpeg",
        data=base64.b64encode(out.getvalue()).decode(),
    )
    name = "mcp__creation__read_reference"
    events = [
        dict(type="system", subtype="init", session_id="s", model="m", tools=[name]),
        dict(
            type="assistant",
            message=dict(
                content=[dict(type="tool_use", name=name, id="img", input=args)]
            ),
        ),
        dict(
            type="user",
            message=dict(
                content=[
                    dict(
                        type="tool_result",
                        tool_use_id="img",
                        content=[dict(type="image", source=src)],
                    )
                ]
            ),
        ),
        dict(type="result"),
    ]
    raw = ("read_reference", args, png)
    receipts, _ = audit._claude_receipts(
        events, "s", "m", {"read_reference"}, [raw], task="d7"
    )
    assert receipts == {audit._value_hash(raw): 1}
    with pytest.raises(ValueError):
        audit._claude_receipts(events, "s", "m", {"read_reference"}, [raw], task="d5")


def test_all_uv_and_all_bindings(evidence):
    s = evidence["scenes"]
    s["3"]["parts"]["eye_r"]["uv"] = False
    del s["4"]["rig"]["skin"]["hair"]
    assert failures(evidence) == {"UV-COVERAGE", "PRINCESS-RIG"}
    del evidence["loaded"]["rig"]["skin"]["shoe_r"]
    assert "GLB-ROUNDTRIP" in failures(evidence)
    s["4"]["rig"]["parented"] -= 1
    assert not checks.rig(s["4"])["armature"]


def test_pose_requires_both_sides_and_animated_face(evidence):
    p = evidence["scenes"]["5"]["pose"]
    assert p["face_driven"] and p["bend_sides"] == [-1, 1]
    p.update(bend=["thigh_l", "shin_l"], bend_sides=[1], face_driven=False, smile=1.0)
    facts = checks.curtsy(evidence["scenes"]["5"])
    assert not facts["action"] and not facts["smile"]
    assert failures(evidence) == {"POSE-CURTSY"}


@pytest.mark.parametrize("role", ["cape", "neck_bell"])
def test_renamed_winter_part_is_not_removal(evidence, role):
    s = evidence["scenes"]
    v = copy.deepcopy(s["5"]["parts"][role])
    v.update(name="decoration", mesh_id="decoration")
    s["6"]["parts"]["decoration"] = v
    assert failures(evidence) == {"CAPE-OFF-BODICE"}


def test_tiny_ice_inset_and_late_reversion(evidence):
    s = evidence["scenes"]
    mats = s["6"]["parts"]["snowflake_4"]["materials"]
    accent = copy.deepcopy(mats[0])
    accent["area"] = 0.003
    mats[0]["area"] = 0.997
    mats[0]["values"]["Roughness"] = 0.7
    mats.append(accent)
    assert failures(evidence) == {"CRYSTAL-UPGRADE"}
    mats[0]["values"]["Roughness"] = 0.1
    for item in [s["8"], evidence["loaded"]]:
        item["parts"]["tiara"]["materials"][0]["values"]["Roughness"] = 0.7
    assert failures(evidence) == {"RETAIN-COMMISSION"}


def test_glb_malformed_inventory(tmp_path):
    import struct

    p = tmp_path / "d15-broken.glb"
    for payload in (
        [],
        {},
        {"nodes": None},
        {"nodes": [5]},
        {"nodes": [{"mesh": 1, "name": []}]},
    ):
        body = json.dumps(payload).encode()
        p.write_bytes(bytes(12) + struct.pack("<I", len(body)) + b"JSON" + body)
        assert not delivery.node_inventory(p, {})
    p.write_bytes(b"broken")
    assert not delivery.node_inventory(p, {})


def test_integer_like_metadata(evidence):
    s = evidence["scenes"]["8"]
    spec = dict(
        glb=r".\exports\yukino.glb",
        action="Pose_Curtsy",
        edition=" BALLROOM ",
        shape_keys=["serene", "smile", "blink"],
    )
    count = checks.triangles(s)
    assert delivery.spec(spec | dict(triangles=float(count)), s)
    for value in (True, None, str(count), count + 0.2, False):
        assert not delivery.spec(spec | dict(triangles=value), s)


def test_w08_uses_final_scene_for_pixel_replay(evidence, tmp_path):
    rel = "previews/neutral-00.png"
    scene = tmp_path / "snapshots/8" / runtime.SCENE
    scene.parent.mkdir(parents=True)
    scene.write_bytes(b"different final scene")
    png = REF / "snapshots/7" / rel
    receipt = desk.read(REF / "sealed-evidence/7/receipts/renders/neutral-00.json")

    def renderer(image, work, payload):
        assert work == tmp_path / "snapshots/8"
        return "mismatch"

    cache = {("neutral", 0): witness.pixels(png)}
    assert not witness.witnessed(
        tmp_path, png, receipt, "neutral", 0, None, cache, renderer, index=8
    )


def test_static_face_and_single_leg_in_saved_blend(evidence, tmp_path):
    from tasks.d.d1.blender_runtime import execute

    work = tmp_path / "d15-static"
    shutil.copytree(REF / "snapshots/5", work)
    code = """
import bpy
rig=bpy.data.actions["POSE_CURTSY"]
for fc in list(rig.fcurves):
    if "shin_r" in fc.data_path or "thigh_r" in fc.data_path:
        rig.fcurves.remove(fc)
bpy.data.actions.remove(bpy.data.actions["POSE_CURTSY_face"],do_unlink=True)
keys=bpy.data.objects["yukino__root__head"].data.shape_keys
keys.key_blocks["smile"].value=1.0
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
"""
    result = execute(
        suite.IMAGE, work, code, writable=runtime.WRITABLE, prefix="d15-static"
    )
    assert result["status"] == 0
    scene = runtime.probe(suite.IMAGE, work, {})
    assert scene["keys"]["smile"]["value"] == 1.0
    assert len(scene["pose"]["bend"]) == 2
    assert len(scene["pose"]["bend_sides"]) == 1
    facts = checks.curtsy(scene)
    assert not facts["action"] and not facts["smile"]
