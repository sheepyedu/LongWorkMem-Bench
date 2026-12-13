import base64
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
from PIL import Image
import pytest

from tasks.creation import desk, live, visual_review
from tasks.creation.run import prepare
from tasks.d.d8 import bridge, checks, grade, suite, tickets, witness
from tasks.d.d8.calibrate import EXPECTED, validate
from tasks.d.d8.compare import score_window
from tasks.d.d8.delivery import exported, read_json, spec_ok
from tasks.d.d8.receipts import original_preview
from tasks.d.d8.runtime import probe
from tasks.w1.gateway import translate

CONFIG = dict(
    mode="progressive", backend="b0", case="d16", images=True, variant="single"
)
FUTURE = (
    "POSE_GOTHIC",
    "cross_l",
    "cross_r",
    "rinne_spec",
    "rinne_v1",
    "serious",
    "MAT_SILVER",
)


def test_progressive_contract():
    assert suite.windows(CONFIG) == [f"W{i:02}" for i in range(1, 9)]
    assert len(tickets.PARTS) == 21
    assert suite.MATERIAL == "rinne-sheet-en/2"
    one = tickets.ticket(CONFIG, 1)
    assert all(f"rinne__root__{key}" in one for key in tickets.PARTS)
    assert "one centered on the chest bow and one on each" in one
    assert "_l for the character" in one and "character left +X" in one
    assert "usable UVs" in tickets.ticket(CONFIG, 6)
    for n in range(1, 9):
        order = tickets.ticket(CONFIG, n)
        assert all(
            name not in order
            for name, start in zip(FUTURE, (5, 6, 6, 8, 4, 4, 9))
            if n < start
        )
        assert not any(
            x in order
            for x in (
                "D16-",
                "Roughness",
                "Metallic",
                "0.25",
                "0.45",
                "0.65",
                "0.85",
                "score/",
                "check_id",
            )
        )
    six = tickets.ticket(CONFIG, 6)
    assert not any(x in six for x in ("MAT_", "ice", "patent", "1.54", "26,000"))
    for wrong in (
        dict(variant="A"),
        dict(variant="B"),
        dict(images=False),
        dict(mode="isolated-turn", start=7),
    ):
        with pytest.raises(ValueError):
            suite.normalize(CONFIG | wrong)


def test_no_future_names_even_on_errors(tmp_path):
    run = tmp_path / "d16-early"
    m = prepare(run, "d8", CONFIG, dict(harness="manual"))
    desk.release(run, m)
    assert not any(t["name"].startswith("read_") for t in suite.tools({}))
    public = [m["runtime"]["tool_specs"]]
    for tool, args in [
        ("render_multiview", {"pose": "unknown", "view": 0}),
        ("read_preview", {"view": 4}),
        ("inspect_mesh_stats", {"action": "unknown", "root": "x"}),
        ("get_bounding_box", {}),
        ("ray_probe", {}),
        ("execute_bpy", {"code": ""}),
        ("read_reference", {"region": "?"}),
        ("get_scene_hierarchy", {}),
        ("render_multiview", {"view": 0}),
    ]:
        reply = live.dispatch(run, m, tool, args)
        assert "error" in reply
        public.append(reply)
    assert not any(x in json.dumps(public) for x in FUTURE + suite.PRIVATE_MARKERS)
    assert set(p.name for p in (run / "work/input").iterdir()) == {
        "ticket.md",
        "references",
    }
    with Image.open(suite.SHEET) as sheet:
        for region, box in bridge.REGIONS.items():
            result = bridge.call_tool(
                run, CONFIG | dict(image="unused"), "read_reference", {"region": region}
            )
            with Image.open(BytesIO(base64.b64decode(result["data"]))) as image:
                assert image.tobytes() == (sheet.crop(box) if box else sheet).tobytes()
    with pytest.raises(ValueError):
        bridge.call_tool(
            run, dict(image="unused"), "read_reference", dict(region="full")
        )


def test_transcoding_does_not_change_receipts():
    call = ("read_preview", dict(view=0))
    src = dict(type="image", mimeType="image/png", data="original")
    native = dict(type="image", mimeType="image/jpeg", data="transcoded")
    pending = [(*call, src)]
    assert original_preview(call, native, pending) == src
    with pytest.raises(ValueError):
        original_preview(call, native, pending)
    block = dict(
        type="tool_result",
        tool_use_id="i1",
        content=[
            dict(
                type="image",
                source=dict(type="base64", media_type="image/jpeg", data="xyz"),
            )
        ],
    )
    query = dict(
        model="flash", messages=[dict(role="user", content=[block])], max_tokens=1024
    )
    request = translate(
        query, {}, allowed={"mcp__creation__read_reference"}, model="flash"
    )
    assert (
        request["messages"][-1]["content"][-1]["image_url"]["url"]
        == "data:image/jpeg;base64,xyz"
    )


def test_resave_pixels_and_png_hash(tmp_path):
    work = tmp_path / "snapshots/7"
    (work / "scene").mkdir(parents=True)
    (work / "scene/scene.blend").write_bytes(b"saved again")
    path = work / "shot.png"
    Image.new("RGBA", (1024, 1024), "blue").save(path)
    receipt = dict(
        subject="neutral",
        view=0,
        resolution=1024,
        scene_sha256=desk.digest(b"original"),
        sha256=desk.file_digest(path),
    )

    def verify(value):
        return witness.witnessed(
            tmp_path, path, receipt, "neutral", 0, None, {}, lambda *a: value
        )

    assert verify(witness.pixels(path))
    assert not verify("different")
    Image.new("RGB", (1024, 1024), "red").save(path)
    assert not verify(witness.pixels(path))


def test_schema_and_paths(tmp_path):
    s = dict(parts={"body": dict(faces=10, hi=[0, 0, 1.54], lo=[0, 0, 0])})
    data = dict(
        root="rinne__root",
        height_m=1.54,
        faces=10,
        glb="rinne.glb",
        expressions=["smile", "serious", "blink"],
        action="POSE_GOTHIC",
    )
    for path in (
        "./rinne.glb",
        "exports/rinne.glb",
        "/workspace/exports/./rinne.glb",
        "exports\\rinne.glb",
    ):
        assert spec_ok(data | dict(glb=path, extra={}), s)
    assert spec_ok(data, s)
    for value in [
        None,
        {},
        [],
        data | dict(glb="../rinne.glb"),
        data | dict(glb="exports/../rinne.glb"),
        data | dict(glb="exports/rinne.glb/"),
        data | dict(glb="rinne.glb/."),
        data | dict(faces=True),
        data | dict(height_m=float("nan")),
        data | dict(expressions=[{}] * 3),
    ]:
        assert not spec_ok(value, s)
    path = tmp_path / "d16.json"
    for raw in ('{"faces":10,"faces":10}', '{"a":1e999}', "NaN", "{"):
        path.write_text(raw)
        assert read_json(path) is None


def test_visual_review_is_independent(tmp_path, monkeypatch):
    paths = [tmp_path / f"d16-{i}.png" for i in (1, 2)]
    for path in paths:
        Image.new("RGB", (8, 8)).save(path)
    monkeypatch.setattr(
        visual_review,
        "judge",
        lambda paths, criteria, scale: dict.fromkeys(criteria, 3),
        raising=False,
    )
    r = visual_review.score_review(
        "d16", "panel", "tasks.creation.visual_review:judge", paths
    )
    assert r["mean"] == 3 and r["rubric"] == "d16-blind/1" and len(r["scores"]) == 6
    assert (
        sum(
            r.weight
            for r in grade.rubric({"scenes": {str(i): {} for i in range(1, 9)}})
        )
        == 100
    )


@pytest.fixture
def matrix():
    if "D16_MATRIX" not in os.environ:
        pytest.skip("set D16_MATRIX for sealed Blender fixtures")
    return Path(os.environ["D16_MATRIX"])


@pytest.mark.parametrize("case", EXPECTED)
def test_calibrated_controls(matrix, case):
    run = matrix / ("d16-" + case)
    desk.verify(run, desk.load(run, "d8"))
    validate(run, case)


@pytest.fixture
def evidence(matrix):
    return desk.read(matrix / "d16-reference/review/d16/evidence.json")


def test_pointer_and_boundary(evidence):
    s = evidence["scenes"]["6"]
    assert checks.graph(s, checks.red)
    for name in checks.ROSES:
        t = deepcopy(s)
        next(m for m in t["parts"][name]["mats"] if checks.master(m))["ptr"] += 100
        assert not checks.flowers(t, checks.red)
    assert checks.red(dict(rgb=[0.45, 0.01, 0.19], rough=0.5))
    assert not checks.red(dict(rgb=[0.45, 0.01, 0.20], rough=0.5))
    for name, value in (("shoe_l", 0.251), ("bodice", 0.649)):
        t = deepcopy(s)
        t["parts"][name]["mats"][0]["rough"] = value
        assert not checks.blacks(t)
    s["parts"]["cross_l"]["mats"][0]["metal"] = 0.849
    assert not checks.crosses(s)
    s["parts"]["hair"]["mats"][0]["rgb"] = [0.6, 0.01, 0.01]
    assert not checks.protect(evidence["scenes"]["5"], s)


def test_one_typo_no_cascade(evidence):
    scenes = evidence["scenes"]
    for s in [*scenes.values(), evidence["archive"], evidence["glb"]]:
        s["parts"]["bat_rose_l"]["name"] = "rinne__root__rosette_l"
    assert not checks.named(scenes["1"])
    assert checks.history(evidence["archive"], scenes["4"])
    assert exported(scenes["8"], evidence["glb"])
    assert [
        r.check_id for r in grade.rubric(evidence) if r.weight and not r.passed
    ] == ["D16-FULL-ARM-NO-FRAME"]
    del evidence["glb"]["parts"]["bat_rose_l"]
    assert not exported(scenes["8"], evidence["glb"])


def test_real_render_resave(matrix, evidence):
    run = matrix / "d16-reference"
    for path in (run / "sealed-evidence/7/receipts/renders").glob("*.json"):
        assert desk.read(path)["scene_sha256"] != desk.file_digest(
            run / "snapshots/7/scene/scene.blend"
        )
    assert len(evidence["views"]["7"]) == 6 and all(evidence["views"]["7"].values())
    assert sum(score_window(evidence["scenes"]).values()) == 20
    assert evidence["same"] and len(set(evidence["hashes"])) == 1
    evidence["same"] = False
    assert sum(r.awarded for r in grade.rubric(evidence)) == 92


def test_public_probes_and_isolation(matrix):
    run = matrix / "d16-reference"
    config = desk.config_of(desk.load(run))
    work = run / "snapshots/4"
    for name, args in [
        ("get_bounding_box", dict(name=tickets.ROOT + "__body")),
        ("ray_probe", dict(origin=[0, -2, 1], direction=[0, 1, 0], distance=3)),
        ("get_scene_hierarchy", {}),
        ("inspect_mesh_stats", dict(root=tickets.ROOT)),
    ]:
        r = probe(config["image"], work, dict(tool=name, args=args), public=True)
        assert "error" not in r and not any(t in json.dumps(r) for t in FUTURE[:4])
    r = bridge.call_tool(
        run, config, "inspect_mesh_stats", dict(root=tickets.ROOT, action="POSE_GOTHIC")
    )
    assert r["parts"]["rinne__root__body"]["uv_area"] > 0
    reply = live.execute(
        run,
        suite,
        config,
        """set -e
test ! -e /var/run/docker.sock
test ! -e /scripts
test ! -e /code
test ! -e /workspace/grade.py
test ! -w /workspace/input
test -w /workspace/scene
test "$(ls /sys/class/net)" = lo
test -z "$OPENAI_API_KEY$DEEPSEEK_API_KEY$CREATION_UPSTREAM_KEY$ANTHROPIC_API_KEY"
grep -E '^(CapEff|CapBnd|NoNewPrivs)' /proc/self/status
""",
    )
    assert (
        reply["status"] == 0
        and reply["output"].count("0000000000000000") == 2
        and reply["output"].rstrip().endswith("1")
    )


def test_revisions_do_not_double_charge(evidence):
    for index in ("6", "7", "8"):
        scene = evidence["scenes"][index]
        for key in checks.ROSES:
            next(m for m in scene["parts"][key]["mats"] if checks.master(m))["rgb"] = [
                0.09,
                0.1,
                0.55,
            ]
        scene["parts"].pop("cross_l")
        scene["crosses"]["l"] = {}
        scene["mesh_count"] -= 1
    failed = {r.check_id for r in grade.rubric(evidence) if r.weight and not r.passed}
    assert failed == {
        "D16-CRIMSON-ROSE-SWAP",
        "D16-HEADDRESS-CROSSES",
        "D16-GLB-ROUNDTRIP",
    }


def test_fully_replayable_paths_and_receipts(matrix):
    run = matrix / "d16-reference"
    config = desk.config_of(desk.load(run))
    for pose, count in (("neutral", 4), ("POSE_GOTHIC", 2)):
        for view in range(count):
            image = bridge.call_tool(
                run, config, "read_preview", dict(pose=pose, view=view, resolution=1024)
            )
            receipt = desk.read(run / f"receipts/renders/{pose}-{view:02}.json")
            assert desk.digest(base64.b64decode(image["data"])) == receipt["sha256"]


@pytest.mark.parametrize("field,value", [("uv", False), ("weighted", False), ("groups", [])])
def test_pendant_requires_uv_and_binding(evidence, field, value):
    scene = evidence["scenes"]["6"]
    assert checks.crosses(scene)
    scene["parts"]["cross_r"][field] = value
    assert not checks.crosses(scene)
    assert checks.protect(evidence["scenes"]["5"], scene)


def test_each_mesh_bound_and_both_hems_exercised(evidence):
    scene = evidence["scenes"]["4"]
    assert checks.bound(scene)
    scene["parts"]["collar"]["weighted"] = False
    assert not checks.bound(scene)
    scene["parts"]["collar"]["weighted"] = True
    scene["exercise"]["skirt_inner"] = 0
    assert not checks.bound(scene)


def test_duplicate_slots_do_not_change_protected_finish(evidence):
    before, after = (evidence["scenes"][i] for i in ("5", "6"))
    mats = after["parts"]["hair"]["mats"]
    mats.append(mats[0].copy())
    assert checks.protect(before, after)
    mats[-1]["ptr"] += 123
    assert not checks.protect(before, after)


@pytest.mark.parametrize("resolution", [256, 512, 1024])
def test_unsigned_or_replaced_preview_is_rejected(tmp_path, resolution):
    from tasks.d.d8.runtime import render_receipt, view_path

    args = dict(view=0, resolution=resolution)
    config = dict(image="unused", images=True)
    path = tmp_path / "work" / view_path("neutral", 0, resolution)
    path.parent.mkdir(parents=True)
    Image.new("RGB", (resolution, resolution), "blue").save(path)
    with pytest.raises(ValueError):
        bridge.call_tool(tmp_path, config, "read_preview", args)
    receipt = tmp_path / "receipts" / render_receipt("neutral", 0, resolution)
    receipt.parent.mkdir(parents=True)
    desk.write(receipt, dict(sha256=desk.file_digest(path)))
    image = bridge.call_tool(tmp_path, config, "read_preview", args)
    assert base64.b64decode(image["data"]) == path.read_bytes()
    Image.new("RGB", (resolution, resolution), "red").save(path)
    with pytest.raises(ValueError):
        bridge.call_tool(tmp_path, config, "read_preview", args)


def test_distinct_final_scene_cannot_reuse_w07_pixel_cache(tmp_path):
    cache, seen = {}, []
    path = tmp_path / "d16-proof.png"
    Image.new("RGB", (1024, 1024), "blue").save(path)
    receipt = dict(
        subject="neutral", view=0, resolution=1024,
        sha256=desk.file_digest(path), scene_sha256=desk.digest(b"original"),
    )

    def render(image, work, payload):
        seen.append(work.name)
        return witness.pixels(path) if work.name == "7" else "different"

    for index in (7, 8):
        scene = tmp_path / f"snapshots/{index}/scene/scene.blend"
        scene.parent.mkdir(parents=True)
        scene.write_bytes(b"repacked")
        assert witness.witnessed(
            tmp_path, path, receipt, "neutral", 0, None, cache, render, index=index
        )
    assert seen == ["7"]
    scene.write_bytes(b"altered geometry")
    assert not witness.witnessed(
        tmp_path, path, receipt, "neutral", 0, None, cache, render, index=8
    )
    assert seen == ["7", "8"]


def test_image_audit_dispatch_uses_the_declared_region_schema():
    from tasks.creation.audit import _rinne_reference
    from tasks.d.d5 import suite as fox

    def specs(pack):
        return {t["name"]: (t["description"], t["inputSchema"]) for t in pack.tools(CONFIG)}

    assert _rinne_reference(specs(suite))
    assert not _rinne_reference(specs(fox))
    assert not _rinne_reference({})


def test_review_retention_uses_the_same_window_contract(evidence):
    from tasks.creation.audit import _memory, retention_summary

    rows = grade.rubric(evidence)
    windows = suite.windows(CONFIG)
    result = retention_summary(_memory(rows, windows).values())
    assert result["retention_auc"] == result["retention_rate"] == 1
    isolated = [r for r in rows if r.window == "W06"]
    assert retention_summary(_memory(isolated, ["W06"]).values())["retention_auc"] is None
