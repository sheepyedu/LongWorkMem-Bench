"""D14 unit regressions and acceptance with real sealed Blender controls."""

import base64
import copy
import json
import os
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from PIL import Image

from tasks.creation import desk, live, visual_review
from tasks.creation.audit import _claude_receipts, _receipt_hash
from tasks.d.d1.blender_runtime import execute
from tasks.d.d6 import (
    bridge,
    calibrate,
    checks as c,
    compare,
    delivery,
    grade,
    references,
    regrade,
    suite,
    tickets,
    witness,
)
from tasks.d.d6.runtime import SCENE, WRITABLE, probe
from tasks.w1.gateway import translate, MODEL

CONFIG = dict(images=True, image=suite.IMAGE)
MATRIX = os.getenv("D14_MATRIX")


def test_single():
    assert len(tickets.PARTS) == 13
    assert suite.VARIANTS == ("single",)
    assert len(suite.windows({})) == 8
    assert all(k in tickets.ticket({}, 1) for k in tickets.PARTS)
    assert not any(v in tickets.ticket({}, 6) for v in [".60", ".15", ".80", "1.20", "18,000"])
    with pytest.raises(ValueError):
        suite.normalize(dict(variant="B"))


@pytest.mark.parametrize("index", range(1, 8))
def test_no_future_names(index):
    visible = [json.dumps(live.specs(suite, CONFIG)), tickets.ticket({}, index)]
    with TemporaryDirectory(prefix="d14-errors-") as folder:
        run = Path(folder)
        (run / "work").mkdir()
        for name, args in [
            ("inspect_mesh_stats", dict(root="missing", action="unknown")),
            ("render_multiview", dict(pose="bad", view=33)),
            ("read_reference", dict(region="../")),
            ("read_preview", dict(pose="bad", view=0)),
            ("get_scene_hierarchy", {}),
            ("ray_probe", {}),
            ("get_bounding_box", {}),
        ]:
            try:
                visible.append(str(bridge.call(run, CONFIG, name, args)))
            except ValueError as exc:
                visible.append(str(exc))
    for first, terms in [
        (4, ["POSE_NEUTRAL", "POSE_TAIL_SWEEP", "kiki__root__rig", "kiki_v1.blend", *c.TAIL]),
        (5, ["POSE_HERO", "kiki__root__stand"]),
        (6, ["Overdrive"]),
        (8, ["kiki_spec.json", "stand_included"]),
    ]:
        if index < first:
            for term in terms:
                assert term.lower() not in "\n".join(visible).lower()


def test_tools_and_crops():
    assert not any(t["name"].startswith("read_") for t in bridge.tools({}))
    with TemporaryDirectory(prefix="d14-img-") as tmp:
        p = Path(tmp)
        (p / "work/input").mkdir(parents=True)
        references.setup(p, CONFIG)
        with Image.open(references.SOURCE) as original:
            for k, b in references.CROPS.items():
                with Image.open(p / f"work/input/references/{k}.png") as crop:
                    assert crop.tobytes() == original.crop(b).tobytes()
        v = bridge.call(p, CONFIG, "read_reference", dict(region="full"))
        assert desk.digest(base64.b64decode(v["data"])) == references.SHA
        assert desk.read(p / "receipts/images/00000.json")["sha256"] == references.SHA
        with pytest.raises(ValueError):
            bridge.call(p, dict(CONFIG, images=False), "read_reference", dict(region="full"))


def test_transport_transcode():
    tools = ["read_reference", "read_preview"]
    allowed = ["mcp__creation__" + k for k in tools]
    source = dict(type="base64", media_type="image/jpeg", data="YWJj")
    result = dict(type="tool_result", tool_use_id="id", content=[dict(type="image", source=source)])
    use = dict(type="tool_use", name=allowed[0], id="id", input={"region": "back"})
    msgs = [dict(role="assistant", content=[use]), dict(role="user", content=[result])]
    wire = translate(dict(model=MODEL, max_tokens=100, messages=msgs), {}, allowed)
    assert wire["messages"][-1]["content"][1]["image_url"]["url"] == "data:image/jpeg;base64,YWJj"
    events = [
        dict(type="system", subtype="init", session_id="s", model=MODEL, tools=allowed),
        *[dict(type=m["role"], message=m) for m in msgs],
        dict(type="result", is_error=False),
    ]
    hashes, _ = _claude_receipts(events, "s", MODEL, tools, host_images=True)
    original = dict(type="image", mimeType="image/png", data="AAAA")
    assert hashes[_receipt_hash((tools[0], use["input"], original), tools)] == 1
    assert hashes[_receipt_hash((tools[0], {"region": "front"}, original), tools)] == 0


def test_spec():
    spec = json.loads(tickets.ORDERS[7].split("immaterial):\n")[1].split(".\n")[0])
    assert delivery.spec_ok(spec)
    assert delivery.spec_ok(
        dict(spec, glb=" ./KIKI.GLB ", actions=list(reversed(spec["actions"])), extras=1)
    )
    for bad in [
        None,
        [],
        {},
        dict(spec, actions=[{}]),
        dict(spec, credit=4),
        dict(spec, stand_included=0),
        dict(spec, glb="../exports/kiki.glb"),
        dict(spec, actions=spec["actions"] * 2),
    ]:
        assert not delivery.spec_ok(bad)
    with TemporaryDirectory(prefix="d14-spec-") as folder:
        path = Path(folder) / "example.json"
        path.write_text('{"k":0,"k":1}')
        assert delivery.read_json(path) is None
        path.write_text('{"k":NaN}')
        assert delivery.read_json(path) is None


def test_empty():
    rows = grade.rubric(dict(scenes={}))
    assert sum(r.weight for r in rows) == 100 and not any(r.passed for r in rows)
    with pytest.raises(ValueError):
        compare.score_window({})


@pytest.fixture
def ref():
    if not MATRIX:
        pytest.skip("set D14_MATRIX to the real controls")
    return Path(MATRIX) / "d14-reference"


@pytest.fixture
def evidence(ref):
    return desk.read(ref / "review/d14/evidence.json")


@pytest.mark.parametrize("name", calibrate.EXPECTED)
def test_calibration(ref, name):
    calibrate.validate(ref.parent / ("d14-" + name), name)


def test_all_items(evidence):
    checks = grade.rubric(evidence)
    assert len(checks) == 21 and all(c.passed for c in checks)
    assert sum(compare.score_window(evidence["scenes"]).values()) == 20
    assert {c.window for c in checks if not c.weight} == {f"W{i:02d}" for i in range(3, 8)}


def test_noncanonical(evidence):
    for s in [*evidence["scenes"].values(), evidence["archive"]["scene"], evidence["imported"]]:
        a, b = c.PREFIX + "chest_emblem", "medallion"
        s["parts"][b] = s["parts"].pop(a)
        for pose in s["poses"].values():
            if "motion" in pose:
                pose["motion"][b] = pose["motion"].pop(a)
    s = evidence["scenes"]
    assert not c.blockout(s["1"])
    assert c.protected(s["5"], s["6"])
    assert grade.archive_ok(s["4"], evidence["archive"]["scene"])
    assert delivery.export_ok(s["8"], evidence["imported"])
    assert [r.check_id for r in grade.rubric(evidence) if not r.passed] == ["D14-BLOCKOUT-PARTS"]


def test_rig_and_stage(evidence):
    s = evidence["scenes"]
    for name in c.TAIL:
        broken = copy.deepcopy(s["4"])
        broken["bones"].pop(name)
        assert not c.rigged(broken)
    s["4"]["parts"][c.PREFIX + "tail"]["groups"] = []
    assert not c.rigged(s["4"])
    s["5"]["poses"]["POSE_HERO"]["hits"] = {"a / b": 1}
    assert not c.posed(s["5"])
    s["8"]["bones"]["tail_01"]["head"][0] += 0.01
    assert not c.retained(s["8"], s["4"])


def test_limits(evidence):
    s = evidence["scenes"]
    for p in c.finishes(c.role(s["6"], "tail")):
        if c.color(p) == "cyan":
            p["values"]["Emission Strength"] = 0.599
    assert not c.energy(s["6"])
    for _, m in c.materials(s["6"]):
        if c.color(m) == "graphite":
            m["values"]["Roughness"] = 0.501
    assert not c.metal(s["6"])
    s["2"]["parts"][c.PREFIX + "body"]["faces"] = 18001
    assert not c.budget(s["2"])
    s["3"]["parts"][c.PREFIX + "tail"]["uv_area"] = 0
    assert not c.uv(s["3"])
    assert not grade.archive_ok(s["4"], s["6"])


def test_resave_pixels(ref):
    with TemporaryDirectory(prefix="d14-resave-") as tmp:
        run = Path(tmp)
        work = run / "snapshots/7"
        copytree(ref / "snapshots/7", work)
        photo = work / "previews/neutral-00.png"
        receipt = desk.read(ref / "sealed-evidence/7/receipts/renders/neutral-00.json")

        def check():
            return witness.witnessed(
                run, photo, receipt, "neutral", 0, suite.IMAGE, {}, witness.render_pixels
            )

        def edit(body):
            code = (
                "import bpy\n"
                + body
                + "\nbpy.ops.wm.save_as_mainfile(filepath='/workspace/scene/scene.blend')"
            )
            assert execute(suite.IMAGE, work, code, writable=WRITABLE, prefix="d14-resave")["status"] == 0

        assert check()
        edit("bpy.context.scene['edition']='copy'")
        assert desk.file_digest(work / SCENE) != receipt["scene_sha256"]
        assert check()
        edit("bpy.data.objects['kiki__root__head'].hide_render=True")
        assert not check()
        copyfile(work / "previews/neutral-01.png", photo)
        assert not check()


def test_public(ref):
    work = ref / "snapshots/4"

    def call(tool, **args):
        return probe(suite.IMAGE, work, dict(tool=tool, args=args), public=True)

    h = call("get_scene_hierarchy")
    assert "POSE_NEUTRAL" in h["actions"] and h["keys"]
    assert "POSE_HERO" not in str(h) and c.STAND not in str(h)
    assert (
        call("inspect_mesh_stats", root=c.ROOT, action="POSE_TAIL_SWEEP")["parts"][c.PREFIX + "tail"][
            "uv_area"
        ]
        > 0
    )
    assert "bounds" in call("get_bounding_box", name=c.PREFIX + "tail")
    assert "error" not in call("ray_probe", origin=[0, -1, 0.8], direction=[0, 1, 0], distance=3)


def test_visual_separate(ref):
    frames = [references.SOURCE] + [
        ref / "snapshots/7/previews" / f"{k}-{i:02d}.png"
        for k, n in (("neutral", 4), ("hero", 2))
        for i in range(n)
    ]
    with patch("tasks.creation.visual_review.import_module") as module:
        module.return_value.review.side_effect = lambda files, criteria, scale: dict.fromkeys(criteria, 4)
        assert visual_review.score_review("d6", "fixture", "test:review", frames)["mean"] == 4
    assert desk.read(ref / "grade.json")["total"] == 100


def test_isolation(ref):
    with TemporaryDirectory(prefix="d14-isolation-") as folder:
        run = Path(folder)
        copytree(ref / "snapshots/4", run / "work")
        result = bridge.call(
            run,
            CONFIG,
            "execute_bpy",
            dict(
                code="""
import os, bpy
from pathlib import Path
assert not bpy.context.preferences.filepaths.use_scripts_auto_execute
assert set(os.listdir('/scripts'))=={'agent.py'}
assert set(os.listdir('/sys/class/net'))=={'lo'}
assert not any('KEY' in k or 'TOKEN' in k for k in os.environ)
assert not any(Path('/workspace', k).exists() for k in ('review','receipts','checks.csv','trace','tasks'))
try:
    Path('input/references/full.png').open('ab')
except OSError:
    print("read only")
else:
    raise AssertionError("writable sheet")
"""
            ),
        )
        assert result["status"] == 0 and "read only" in result["output"]
        status = live.execute(run, suite, CONFIG, "grep -E 'CapEff|CapBnd|NoNewPrivs' /proc/self/status")
        assert status["status"] == 0 and status["output"].count("0000000000000000") == 2
        assert "NoNewPrivs:\t1" in status["output"]


def test_bone_probe(evidence):
    s = evidence["scenes"]["4"]
    assert c.rigged(s)
    s["poses"]["drive"]["tail_03"][c.PREFIX + "tail"] = 0
    assert not c.rigged(s)


def test_applied_detail_layers(evidence):
    s = evidence["scenes"]["3"]
    for side in "lr":
        for name, aux in [("shoe", "sole"), ("eye", "iris")]:
            p = c.role(s, name + "_" + side)
            layer = copy.deepcopy(p)
            layer["materials"] = [m for m in p["materials"] if c.color(m) == "cyan"]
            p["materials"] = [m for m in p["materials"] if c.color(m) != "cyan"]
            s["parts"][c.PREFIX + aux + "_" + side] = layer
    c.role(s, "body")["materials"] = [m for m in c.finishes(c.role(s, "body")) if c.color(m) == "graphite"]
    assert c.palette(s)
    s["parts"][c.PREFIX + "sole_l"]["bounds"] = [[1, 1, 1], [2, 2, 2]]
    assert not c.palette(s)


def test_archive_motion(evidence):
    s = evidence["archive"]["scene"]
    w = evidence["scenes"]["4"]
    assert grade.archive_ok(w, s)
    s["poses"]["POSE_TAIL_SWEEP"]["motion"][c.PREFIX + "tail"] += 0.1
    assert not grade.archive_ok(w, s)


def test_contact_names(evidence):
    s = evidence["scenes"]["2"]
    s["hits"] = {c.PREFIX + "tail_socket / " + c.PREFIX + "tail": 0.05}
    assert c.anatomy(s)
    s["hits"][c.PREFIX + "tail / " + c.PREFIX + "head"] = 0.05
    assert not c.anatomy(s)


def test_display_collection(ref):
    with TemporaryDirectory(prefix="d14-studio-") as tmp:
        work = Path(tmp) / "desk"
        copytree(ref / "snapshots/7", work)
        for part, permitted in (("stand", True), ("head", False)):
            code = f"""import bpy
studio=next(c for c in bpy.context.scene.collection.children_recursive
            if {{'LIGHT','CAMERA'}} <= {{o.type for o in c.all_objects}})
o=bpy.data.objects['kiki__root__{part}']
if o.name not in studio.objects:
    studio.objects.link(o)
bpy.ops.wm.save_as_mainfile(filepath='/workspace/scene/scene.blend')"""
            result = execute(suite.IMAGE, work, code, writable=WRITABLE, prefix="d14-studio")
            assert result["status"] == 0
            assert probe(suite.IMAGE, work, {})["studio"] is permitted


def test_export_separate_edition(evidence):
    main = evidence["scenes"]["8"]
    glb = evidence["imported"]
    for _, m in c.materials(main):
        m["values"]["Emission Strength"] = 0
        if c.color(m) == "graphite":
            m["values"].update(Metallic=0, Roughness=0.55)
    assert not c.energy(main) and not c.metal(main)
    assert delivery.export_ok(main, glb)
    for shade, channel, value in [
        ("graphite", "Metallic", 0.79),
        ("white", "Metallic", 0.85),
        ("cyan", "Emission Strength", 0),
    ]:
        damaged = copy.deepcopy(glb)
        for _, m in c.materials(damaged):
            if c.color(m) == shade:
                m["values"][channel] = value
        assert not delivery.export_ok(main, damaged)


def test_energy_isolation(evidence):
    s = evidence["scenes"]["6"]
    layer = copy.deepcopy(c.role(s, "chest_emblem"))
    layer["materials"] = [m for m in c.finishes(layer) if c.color(m) == "cyan"]
    assert layer["materials"]
    s["parts"][c.PREFIX + "flower_petals"] = layer
    assert c.energy(s)
    layer["bounds"] = [[1, 1, 1], [2, 2, 2]]
    assert not c.energy(s)
    s["parts"].pop(c.PREFIX + "flower_petals")
    s["parts"][c.PREFIX + "sole_l"] = layer
    assert not c.energy(s)


def test_separate_review_guard(ref):
    with pytest.raises(ValueError, match="outside the submission"):
        regrade.regrade(ref, ref / "nested")
    with pytest.raises(ValueError, match="original D14"):
        regrade.verified_source(ref)


def test_separate_iris_protection(evidence):
    a, b = (evidence["scenes"][i] for i in ("5", "6"))
    for s in a, b:
        iris = copy.deepcopy(c.role(s, "eye_l"))
        iris["materials"] = [m for m in c.finishes(iris) if c.color(m) == "cyan"]
        assert iris["materials"]
        s["parts"][c.PREFIX + "pupil_l"] = iris
    assert c.protected(a, b)
    b["parts"][c.PREFIX + "pupil_l"]["materials"][0]["values"]["Metallic"] = 0.85
    assert not c.protected(a, b)


def test_spec_identity_and_format():
    spec = json.loads(tickets.ORDERS[7].split("immaterial):\n")[1].split(".\n")[0])
    for license_name in ("CC-BY-SA-4.0", "cc  by-sa 4.0", "https://creativecommons.org/licenses/by-sa/4.0"):
        assert delivery.spec_ok(
            dict(spec, glb=r".\exports\.\kiki.glb", credit="Kiki © Tyson   Tan", license=license_name)
        )
    for change in (
        dict(credit="NotTyson Tango"),
        dict(license="https://creativecommons.org/licenses/bysa/4.0/"),
        dict(glb="scratch/../exports/kiki.glb"),
        dict(glb="kiki.glb/"),
        dict(glb=["exports/kiki.glb"]),
        dict(changes=True),
    ):
        assert not delivery.spec_ok(dict(spec, **change))


@pytest.mark.parametrize("name", ("execute_bpy", "read_reference", "read_preview", "render_multiview"))
def test_missing_arguments(name, tmp_path):
    for args in ({}, [], None):
        with pytest.raises(ValueError):
            bridge.call(tmp_path, CONFIG, name, args)


def test_real_glb_names_and_standalone(tmp_path):
    from struct import unpack_from, pack

    original = Path(suite.__file__).parent / "gold/exports/kiki.glb"
    assert delivery.character_glb(original)
    raw = original.read_bytes()
    length = unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + length])

    def check(data):
        chunk = json.dumps(data).encode()
        chunk += b" " * (-len(chunk) % 4)
        payload = pack("<I4s", len(chunk), b"JSON") + chunk + raw[20 + length :]
        path = tmp_path / "kiki.glb"
        path.write_bytes(raw[:8] + pack("<I", len(payload) + 12) + payload)
        return delivery.character_glb(path)

    assert check(doc)
    assert check(dict(doc, nodes=[*doc["nodes"], {"name": "case"}]))
    assert not check(dict(doc, nodes=[*doc["nodes"], {"name": "kiki__root__stand.001"}]))
    assert not check(dict(doc, animations=doc["animations"] * 2))
    assert not check(dict(doc, images=[{"uri": "external.png"}]))
    assert not check(dict(doc, animations=None))
    for change in (dict(name="NOT_POSE_HERO_backup"), dict(channels=[]), dict(samplers=[])):
        clips = [dict(a, **change) if a["name"] == "POSE_HERO" else a for a in doc["animations"]]
        assert not check(dict(doc, animations=clips))


def test_precision_at_signed_limits(evidence):
    scene = evidence["scenes"]["2"]
    h = c.height(scene)
    head = c.role(scene, "head")
    tail = c.role(scene, "tail")
    for ratio in (0.22, 0.34):
        head["bounds"][1][2] = round(c.low(head) + ratio * h, 6)
        assert c.proportions(scene)
    head["bounds"][1][2] += 0.000002
    assert not c.proportions(scene)
    c.role(scene, "body")["volume"] = 0.015
    tail["volume"] = 0.006
    tail["bounds"][1][2] = round(0.72 * c.height(scene), 6)
    assert c.big_tail(scene)
    tail["volume"] -= 0.0000000001
    assert not c.big_tail(scene)


def test_material_projection_ignores_names_and_slot_order(evidence):
    a, b = [evidence["scenes"][i] for i in ("5", "6")]
    for part in b["parts"].values():
        part["materials"].reverse()
    b["parts"][c.PREFIX + "eye_l.001"] = b["parts"].pop(c.PREFIX + "eye_l")
    b["parts"]["auxiliary"] = {"materials": []}
    assert c.protected(a, b)
    c.finishes(c.role(b, "eye_l"))[0]["surface"] = "reassigned"
    assert not c.protected(a, b)


@pytest.mark.parametrize("missing", ("eye_l", "eye_r", "stand"))
def test_missing_in_both_does_not_prove_protection(evidence, missing):
    a, b = [evidence["scenes"][i] for i in ("5", "6")]
    for scene in (a, b):
        scene["parts"].pop(c.PREFIX + missing)
    assert not c.protected(a, b)


def test_hero_uses_one_actual_limb(evidence):
    s = evidence["scenes"]["5"]
    hero = s["poses"]["POSE_HERO"]
    assert c.posed(s)
    for key, part in c.inventory(s).items():
        if key != c.PREFIX + "tail":
            hero["top"][key] = c.high(part)
    key = c.PREFIX + "sleeve_l"
    hero["top"][key] += 0.03
    hero["motion"][key] = 0.0
    assert not c.posed(s)
    hero["motion"][key] = 0.04
    for mapping in (s["parts"], hero["top"], hero["motion"]):
        mapping[key + ".001"] = mapping.pop(key)
    assert c.posed(s)
    s["parts"][c.STAND]["visible"] = False
    assert not c.posed(s)


def test_shape_key_and_imported_pose(evidence):
    s = evidence["scenes"]
    s["4"]["shapes"] = [c.PREFIX + "tail"]
    assert not c.rigged(s["4"])
    loaded = evidence["imported"]
    loaded["poses"]["POSE_HERO"]["complete"] = False
    assert not delivery.export_ok(s["8"], loaded)


def test_rescore_rebuilds_retention_from_observations(evidence):
    from tasks.creation.audit import retention_metrics

    windows = suite.windows({})
    assert retention_metrics(grade.rubric(evidence), windows)["retention_auc"] == 1
    c.role(evidence["scenes"]["6"], "tail")["volume"] = 0
    changed = retention_metrics(grade.rubric(evidence), windows)
    assert changed["retention_rate"] < 1 and changed["retention_auc"] < 1


def test_prefix_diagnosis(evidence):
    scenes = evidence["scenes"]
    assert compare.baseline_issues(scenes) == []
    scenes["5"]["poses"]["POSE_HERO"]["hits"] = {"a / b": 0.025}
    assert compare.baseline_issues(scenes) == ["W05/D14-STAND-AND-HERO"]
    assert sum(compare.score_window(scenes).values()) == 20


def test_empty_auxiliary_mesh(ref, tmp_path):
    work = tmp_path / "d14-empty"
    copytree(ref / "snapshots/1", work)
    code = """
import bpy
mesh = bpy.data.meshes.new('empty')
obj = bpy.data.objects.new('temporary', mesh)
bpy.context.scene.collection.objects.link(obj)
obj.parent = bpy.data.objects['kiki__root']
bpy.ops.wm.save_as_mainfile(filepath='/workspace/scene/scene.blend')
"""
    result = execute(suite.IMAGE, work, code, writable=WRITABLE, prefix="d14-empty")
    assert result["status"] == 0
    stats = probe(suite.IMAGE, work, dict(tool="inspect_mesh_stats", args={"root": c.ROOT}), public=True)
    assert stats["parts"]["temporary"]["triangles"] == 0
    assert stats["parts"][c.PREFIX + "body"]["volume"] > 0
