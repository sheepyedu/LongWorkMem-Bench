"""D13 contract, metrics, visual transport and isolated replay regressions."""

import base64
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from tasks.creation import desk, live
from tasks.creation.run import prepare

from tasks.d.d5 import grade, suite
from tasks.d.d5.tickets import REFS, ROLES, BONES, KEYS
from tasks.d.d5.metrics import target, iou
from tasks.w1.gateway import translate

CFG = dict(mode="progressive", case="d13", variant="single", backend="b0", images=True)


class Contract(unittest.TestCase):
    def test_grader_mount_through_symlinked_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            alias = Path(tmp) / "linked"
            alias.symlink_to(Path(grade.__file__).parent, target_is_directory=True)
            spec = importlib.util.spec_from_file_location(
                "tasks.d.d5._linked_grade", alias / "grade.py"
            )
            linked = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(linked)
            self.assertTrue(linked.SCRIPT.is_file())
            self.assertEqual(linked.SCRIPT, grade.SCRIPT.resolve(strict=True))

    def test_single(self):
        self.assertEqual(suite.windows(CFG), [f"W{i:02d}" for i in range(1, 9)])
        for override in (
            dict(variant="A"),
            dict(variant="B"),
            dict(images=False),
            dict(mode="one-click"),
        ):
            with self.assertRaises(ValueError):
                suite.normalize(CFG | override)
        text = suite.ticket(CFG, 1)
        for item in (
            *REFS,
            *BONES,
            *KEYS,
            *["char__root__" + k for k in ROLES],
            "char__root__rig",
            "height_m",
        ):
            self.assertIn(item, text)
        for secret in (
            "D13-",
            "IoU",
            "Chamfer",
            "private/gt",
            "Festival Special",
            "POSE_SHOWCASE",
        ):
            self.assertNotIn(secret, text)

    def test_metrics(self):
        a = np.array([[True, False], [False, True]])
        self.assertEqual(iou(a, a), 1)
        self.assertEqual(iou(a, ~a), 0)
        self.assertEqual(iou(a & False, a & False), 0)
        for direction in ("front", "back", "side"):
            mask = target(direction)
            self.assertTrue(0.05 < mask.mean() < 0.35)
        self.assertLess(iou(target("front"), target("side")), 0.75)

    def test_fox_depth(self):
        roles = {k: {} for k in ROLES}
        roles["ears"] = dict(peaks=[1.56, 1.55], lo=[-0.11, 0, 1.38], solid=True)
        tail = dict(
            hi=[0.1, 0.35, 0.8], lo=[-0.1, 0.06, 0.22], volume=0.005, solid=True
        )
        roles["tail"] = tail
        self.assertTrue(grade.fox(dict(roles=roles)))
        tail["volume"] = 0
        self.assertFalse(grade.fox(dict(roles=roles)))

    def test_json(self):
        scene = dict(
            height=1.56,
            triangles=19000,
            rig=dict(count=21),
            keys=dict.fromkeys(KEYS),
            actions=["POSE_SHOWCASE"],
        )
        spec = dict(
            height_m=1.56,
            triangle_count=19000,
            bone_count=21,
            shape_keys=list(KEYS),
            actions=["POSE_SHOWCASE"],
        )
        self.assertTrue(grade.spec_ok(spec, scene))
        self.assertTrue(
            grade.spec_ok(
                dict(
                    height=1.56,
                    triangles=19000,
                    bones=21,
                    shape_key_names=list(reversed(KEYS)),
                    action_names=spec["actions"],
                    metadata=None,
                ),
                scene,
            )
        )
        for value in (
            [],
            None,
            {},
            spec | dict(height_m=float("nan")),
            spec | dict(bone_count=True),
            spec | dict(actions=[[]]),
            spec | dict(height=1),
            spec | dict(shape_keys=None),
        ):
            self.assertFalse(grade.spec_ok(value, scene))
        with tempfile.TemporaryDirectory(prefix="d13-") as tmp:
            p = Path(tmp) / "spec.json"
            for raw in ('{"height":1,"height":2}', "{", "[" * 1600):
                p.write_text(raw)
                self.assertIsNone(grade.load_json(p))

    def test_image_gateway(self):
        source = dict(type="base64", media_type="image/png", data="YWJj")
        reply = dict(
            type="tool_result",
            tool_use_id="a",
            content=[dict(type="image", source=source)],
        )
        query = dict(
            model="x", max_tokens=128, messages=[dict(role="user", content=[reply])]
        )
        result = translate(
            query, {}, allowed=["mcp__creation__read_reference"], model="x"
        )
        self.assertEqual(
            result["messages"][-1]["content"][1]["image_url"]["url"],
            "data:image/png;base64,YWJj",
        )

    def test_blank(self):
        with tempfile.TemporaryDirectory(prefix="d13-") as tmp:
            with patch.dict(os.environ, D13_DATA=tmp):
                desk.write(Path(tmp) / "d13-sha256.json", {})
                checks = grade.evaluate(Path(tmp), {"image": "never"})
            self.assertEqual(sum(c.weight for c in checks), 100)
            self.assertEqual(len([c for c in checks if c.weight]), 16)
            self.assertFalse(any(c.passed for c in checks))
            self.assertEqual(
                [c.window for c in checks if c.check_id == grade.RETAIN],
                suite.windows(CFG)[2:],
            )


@unittest.skipUnless(os.getenv("D13_DATA"), "needs offline Blender")
class Offline(unittest.TestCase):
    def test_isolation(self):
        with tempfile.TemporaryDirectory(prefix="d13-") as tmp:
            run = Path(tmp) / "d13-desk"
            m = prepare(run, "d5", CFG, dict(harness="manual"), resolve_image=True)
            desk.release(run, m)
            folder = run / "work/input/references"
            self.assertEqual(sorted(x.name for x in folder.iterdir()), sorted(REFS))
            for name in REFS:
                r = live.dispatch(run, m, "read_reference", dict(name=name))
                self.assertEqual(
                    base64.b64decode(r["data"]), (folder / name).read_bytes()
                )
                with Image.open(folder / name) as img:
                    self.assertEqual(img.mode, "RGB")
                    self.assertLessEqual(max(img.size), 1024)
            for name in ("../private/gt/secret.png", "/etc/hosts", [], None):
                self.assertEqual(
                    live.dispatch(run, m, "read_reference", dict(name=name))["status"],
                    1,
                )
            command = """set -eu
test ! -e /scripts
test ! -e /private/gt
test ! -e /workspace/private
test -z "$(env | grep -E '(API_KEY|UPSTREAM_KEY|D13_DATA)')"
test "$(ls /sys/class/net)" = lo
test "$(find /workspace -type f | wc -l)" -eq 7
! touch /workspace/input/references/invalid
test ! -e /workspace/input/references/invalid
blender -v | head -1"""
            reply = live.dispatch(run, m, "desk_shell", dict(command=command))
            self.assertEqual(reply["status"], 0, reply)
            self.assertIn("4.2.5", reply["output"])
            (folder / REFS[0]).unlink()
            (folder / REFS[0]).symlink_to(folder / REFS[1])
            self.assertEqual(
                live.dispatch(run, m, "read_reference", dict(name=REFS[0]))["status"], 1
            )


class Boundaries(unittest.TestCase):
    def test_bone_aliases(self):
        from tasks.d.d5.blender.names import canon

        self.assertEqual(len(set(map(canon, BONES))), 19)
        for name in BONES:
            self.assertEqual(canon(name.upper()), canon(name.lower().replace(".", "_")))
        self.assertNotEqual(canon("upper_arm.L"), canon("upper_arm.R"))

    def test_limits(self):
        self.assertTrue(grade.budget(dict(consistent=True, triangles=25000)))
        self.assertFalse(grade.budget(dict(consistent=True, triangles=25001)))
        self.assertFalse(grade.budget(dict(consistent=False, triangles=10)))
        mat = dict(
            color=[255, 192, 18], metal=0.8, strength=0.3, emission=[225, 100, 0]
        )

        def golden(**kw):
            return grade.gold(dict(roles=dict(accessory=dict(materials=[mat | kw]))))

        self.assertTrue(golden())
        self.assertFalse(golden(metal=0.7999))
        self.assertFalse(golden(strength=0.2999))
        self.assertFalse(golden(emission=[0, 0, 0]))
        self.assertFalse(golden(color=[255, 255, 255]))

    def test_blind_material(self):
        for i in range(1, 9):
            text = suite.ticket(CFG, i)
            for marker in (
                *suite.PRIVATE_MARKERS,
                "D13-",
                "IoU",
                "Chamfer",
                "private/gt",
                "retention_auc",
            ):
                self.assertNotIn(marker, text)
            if i < 6:
                self.assertNotIn("Festival Special", text)
        self.assertFalse(suite.tools({}))


@unittest.skipUnless(os.getenv("D13_DATA"), "needs offline Blender")
class RenderIsolation(unittest.TestCase):
    def test_no_grader_mount(self):
        from tasks.d.d5 import bridge

        with tempfile.TemporaryDirectory(prefix="d13-") as tmp:
            run = Path(tmp) / "d13-render"
            m = prepare(run, "d5", CFG, dict(harness="manual"), resolve_image=True)
            desk.release(run, m)
            config = desk.config_of(m)
            result = bridge.call_tool(
                run,
                config,
                "execute_bpy",
                {
                    "code": """import bpy,os
assert os.listdir('/scripts')==['agent.py']
bpy.ops.wm.save_as_mainfile(filepath='/workspace/scene/scene.blend')"""
                },
            )
            self.assertEqual(result["status"], 0, result)
            real = bridge._run

            def inspect_mount(image, work, script, **kwargs):
                self.assertEqual(
                    sorted(x.name for x in script.parent.iterdir()),
                    ["preview.py", "views.py"],
                )
                return real(image, work, script, **kwargs)

            with patch.object(bridge, "_run", side_effect=inspect_mount):
                self.assertEqual(
                    bridge.call_tool(run, config, "render_multiview", dict(view=0))[
                        "status"
                    ],
                    0,
                )
            self.assertEqual(
                bridge.call_tool(run, config, "read_preview", dict(view=0))["mimeType"],
                "image/png",
            )


class ReleaseBoundary(unittest.TestCase):
    def test_early_showcase_is_opaque(self):
        with tempfile.TemporaryDirectory(prefix="d13-") as tmp:
            run = Path(tmp)
            for turn in range(1, 5):
                desk.write(run / "manifest.json", dict(turn=turn))
                for view in (4, 5):
                    result = suite.call_tool(
                        run, CFG, "render_multiview", dict(view=view)
                    )
                    self.assertEqual(result["status"], 1)
                    for token in ("POSE_SHOWCASE", "/scripts", "rig", "Traceback"):
                        self.assertNotIn(token, str(result))


@unittest.skipUnless(os.getenv("D13_DATA"), "requires offline Blender")
class ExpressionCorrespondence(unittest.TestCase):
    def test_topology_changing_modifier(self):
        with tempfile.TemporaryDirectory(prefix="d13-key-") as tmp:
            run = Path(tmp) / "d13-fixture"
            m = prepare(run, "d5", CFG, dict(harness="manual"), resolve_image=True)
            desk.release(run, m)
            cfg = desk.config_of(m)
            code = """import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=.15,location=(0,0,1))
bpy.context.object.name='char__root__body'
bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=48,radius=.12,location=(0,0,1.4))
o=bpy.context.object
o.name='char__root__head'
o.shape_key_add(name='Basis')
for name,z in [('blink',.03),('smile',-.04),('mouth_a',-.04)]:
    key=o.shape_key_add(name=name)
    for p in key.data:
        if p.co.y<-.08 and abs(p.co.z-z)<.02 and abs(p.co.x)<.045:
            p.co.y-=.006 if name!='mouth_a' else .012
o.modifiers.new('Retopology','DECIMATE').ratio=.25
bpy.ops.wm.save_as_mainfile(filepath='/workspace/scene/scene.blend')"""
            result = suite.call_tool(run, cfg, "execute_bpy", dict(code=code))
            self.assertEqual(result["status"], 0, result)
            data = grade.probe(run / "work", cfg["image"], grade.SCENE)
            self.assertTrue(grade.expressions(data), data.get("keys"))
            self.assertAlmostEqual(data["keys"]["blink"]["peak"], 0.006, places=5)
            self.assertGreater(data["keys"]["blink"]["surface_peak"], 0.001)
            self.assertLess(data["keys"]["blink"]["fraction"], 0.2)


class Hem(unittest.TestCase):
    def test_trim_follows_variable_panel(self):
        for z in (0.59, 0.74, 0.88):
            m = dict(
                hem_z=z,
                lo=[-0.1, -0.09, z + 0.003],
                hi=[0.1, -0.08, z + 0.02],
                garment_gap=0.005,
            )
            self.assertTrue(grade.fitted_trim(m))
            self.assertFalse(grade.fitted_trim(m | dict(garment_gap=0.04)))
            self.assertFalse(grade.fitted_trim(m | dict(hem_z=z - 0.2)))


class NativePreview(unittest.TestCase):
    def test_transcode(self):
        from io import BytesIO
        from tasks.d.d5.receipts import jpeg_equivalent

        rgb = np.random.default_rng(13).integers(
            30, 225, (1024, 1024, 3), dtype=np.uint8
        )
        # A textured fixture with opaque alpha, similar to a noisy RGB render.
        rgb = ((rgb.astype(float) - 128) * 0.15 + 128).astype(np.uint8)

        def receipt(a, kind, sampling=0):
            out = BytesIO()
            Image.fromarray(a).save(out, format=kind, quality=90, subsampling=sampling)
            return dict(
                mimeType="image/" + kind.lower(),
                data=base64.b64encode(out.getvalue()).decode(),
            )

        # Use saturated edges so a 4:4:4 replay cannot stand in for 4:2:0.
        color = np.repeat(rgb[:, :, :1], 3, axis=2)
        color[:32:2, :32:2, 0] = 240
        color[1:32:2, 1:32:2, 2] = 15
        original = receipt(color, "PNG")
        self.assertTrue(jpeg_equivalent(original, receipt(color, "JPEG", sampling=2)))
        color[-16:, -12:] = 0
        self.assertFalse(jpeg_equivalent(original, receipt(color, "JPEG", sampling=2)))

        rgb = np.repeat(rgb[:, :, :1], 3, axis=2)
        source = receipt(rgb, "PNG")
        self.assertTrue(jpeg_equivalent(source, receipt(rgb, "JPEG")))
        from tasks.d.d5.receipts import original_preview

        narrow = rgb[:, :570]
        png, jpg = receipt(narrow, "PNG"), receipt(narrow, "JPEG")
        call = ("read_reference", {"name": "ref_inner.png"})
        queue = [(*call, png), (*call, png)]
        with self.assertRaises(ValueError):
            original_preview(("read_reference", {"name": "ref_front.png"}), jpg, queue)
        self.assertEqual(original_preview(call, png, queue), png)
        self.assertEqual(original_preview(call, jpg, queue), png)
        self.assertEqual(queue, [])
        narrow[-16:, -12:] = 0
        with self.assertRaises(ValueError):
            original_preview(call, receipt(narrow, "JPEG"), [(*call, png)])
        rgb[:32, :32] = 0
        self.assertFalse(jpeg_equivalent(source, receipt(rgb, "JPEG")))


@unittest.skipUnless(os.getenv("D13_DATA"), "requires offline Blender")
class RoundtripName(unittest.TestCase):
    def test_proxy_does_not_duplicate_animated_mesh(self):
        from tasks.d.d5.bridge import WRITABLE
        from tasks.d.d1.blender_runtime import execute

        with tempfile.TemporaryDirectory(prefix="d13-") as tmp:
            run = Path(tmp) / "d13-export"
            m = prepare(run, "d5", CFG, dict(harness="manual"), resolve_image=True)
            desk.release(run, m)
            cfg = desk.config_of(m)
            source = (
                Path(grade.__file__)
                .with_name("private")
                .joinpath("build_control.py")
                .read_text()
            )
            source = source.replace(
                "b.data.meshes.new(role)", "b.data.meshes.new(prefix + role)"
            )
            for step in (1, 4, 5, 6, 8):
                result = execute(
                    cfg["image"],
                    run / "work",
                    f"step={step}\nfault='reference'\n" + source,
                    writable=WRITABLE,
                    prefix="d13",
                )
                self.assertEqual(result["status"], 0, result)
            data = grade.probe(run / "work", cfg["image"], grade.GLB)
            self.assertEqual(set(data["roles"]), set(ROLES))
            self.assertTrue(grade.expressions(data))


class ReviewV2(unittest.TestCase):
    def test_detached_garters_not_wrap(self):
        base = dict(
            solid=True, volume=0.03, lo=[-0.12, -0.09, 0.54], hi=[0.12, 0.18, 1.18]
        )
        roles = dict.fromkeys(ROLES, base)
        roles["inner"] = base | dict(
            wrap=dict(lo=[-0.09, -0.07, 0.91], hi=[0.09, 0.08, 1.18])
        )
        roles["outfit_top"] = base | dict(hi=[0.37, 0.08, 1.18], materials=[{}] * 3)
        self.assertTrue(grade.layers(dict(roles=roles)))
        roles["inner"]["wrap"]["lo"][2] = 0.54
        self.assertFalse(grade.layers(dict(roles=roles)))
        roles["inner"]["wrap"] = None
        self.assertFalse(grade.layers(dict(roles=roles)))

    def test_retention_is_relative_and_quality_is_absolute(self):
        def sample(n, peak, rest=1):
            rig = dict(
                torn=bool(n),
                parents={},
                rest=dict(hips=rest),
                stretch={k: [n, peak] for k in range(5)},
            )
            return dict(rig=rig)

        with patch.object(grade, "skeleton", return_value=True):
            base = sample(12, 0.08)
            self.assertTrue(grade.binding_retained(base, sample(2, 0.055)))
            self.assertTrue(grade.binding_retained(base, sample(0, 0.03)))
            self.assertFalse(grade.binding_retained(base, sample(13, 0.065)))
            self.assertFalse(grade.binding_retained(base, sample(1, 0.09)))
            self.assertFalse(grade.binding_retained(base, sample(0, 0.03, 2)))
            self.assertFalse(grade.binding_retained(sample(0, 0.01), base))
        self.assertFalse(grade.binding_retained({}, {}))

    def test_aliases_and_duplicates(self):
        a = dict(
            height=1.56,
            triangles=15000,
            rig=dict(count=19),
            keys=dict.fromkeys(KEYS),
            actions=["POSE_SHOWCASE"],
        )
        spec = dict(
            height=1.56,
            triangles=15000,
            bones=19,
            shape_keys=list(KEYS),
            shape_key_names=list(reversed(KEYS)),
            actions=["POSE_SHOWCASE"],
        )
        self.assertTrue(grade.spec_ok(spec, a))
        for extra in (
            dict(bone_count=19.0),
            dict(shot=None, actions=["POSE_SHOWCASE"] * 2),
            dict(shape_keys=[*KEYS, "blink"]),
            dict(height_m=True),
            dict(height=10**200),
        ):
            self.assertFalse(grade.spec_ok(spec | extra, a))

    def test_preserve_verified_png(self):
        with tempfile.TemporaryDirectory(prefix="d13-receipt-") as tmp:
            root = Path(tmp)
            p = root / "snapshots/8/previews/ortho_front.png"
            p.parent.mkdir(parents=True)
            p.write_bytes(b"sealed")
            stamp = dict(sha256=desk.file_digest(p))
            self.assertTrue(grade.identical_preview(root, "ortho_front", stamp))
            p.write_bytes(b"re-render")
            self.assertFalse(grade.identical_preview(root, "ortho_front", stamp))
            self.assertFalse(grade.identical_preview(root, "ortho_back", stamp))

    def test_archive_must_stay_identical_at_every_seal(self):
        with tempfile.TemporaryDirectory(prefix="d13-archive-") as tmp:
            run = Path(tmp)
            paths = [run / "snapshots/4" / grade.SCENE] + [
                run / f"snapshots/{i}" / grade.ARCHIVE for i in range(4, 9)
            ]
            for path in paths:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"v1")
            receipt = run / "sealed-evidence/4/receipts/d13-v1.json"
            receipt.parent.mkdir(parents=True)
            desk.write(receipt, dict(sha256=desk.file_digest(paths[0])))
            a = dict(
                roles=dict.fromkeys(ROLES, {}),
                root=True,
                packed=True,
                keys=dict.fromkeys(KEYS),
                rig=dict(neutral=True),
            )
            with (
                patch.object(grade, "skeleton", return_value=True),
                patch.object(grade, "expressions", return_value=True),
            ):
                self.assertTrue(grade.archive_ok(run, a, a))
                paths[2].write_bytes(b"replaced")
                self.assertFalse(grade.archive_ok(run, a, a))
                paths[2].write_bytes(b"v1")
                receipt.write_text("[]")
                self.assertFalse(grade.archive_ok(run, a, a))

    def test_missing_or_wrong_source_rejected_offline(self):
        from tasks.d.d5.private import sheets

        with tempfile.TemporaryDirectory(prefix="d13-source-") as tmp:
            path = Path(tmp) / "unrecognized.jpg"
            with patch.object(sheets, "SOURCE", path):
                with self.assertRaises(FileNotFoundError):
                    sheets.prepare(Path(tmp) / "crops")
                path.write_bytes(b"unrecognized")
                with self.assertRaises(ValueError):
                    sheets.prepare(Path(tmp) / "crops")
                self.assertFalse((Path(tmp) / "crops").exists())
