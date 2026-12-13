"""D17 contract, deterministic replay, native image handling and sealed calibration."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from tasks.creation import desk, live, visual_review
from tasks.creation.audit import _receipt_hash
from tasks.d.d9 import canvas, checks, grade, sheet, suite, witness
from tasks.d.d9.controls import drawing
from tasks.d.d9.tickets import BASE, ticket
from tasks.w1.gateway import translate, MODEL


def reference():
    ops = []
    for w in range(1, 6):
        drawing(w, "reference", lambda tool, **args: ops.append([w, tool, args]))
    return ops


class D17(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = reference()
        cls.board = canvas.replay(cls.ops)

    def test_phases_and_future_terms(self):
        for i in range(1, 11):
            config = dict(turn=i, images=True)
            specs = live.specs(suite, config)
            text = ticket(config, i) + json.dumps(specs)
            self.assertNotIn("desk_shell", text)
            self.assertNotRegex(text, r"D17-|controls\.py|grade\.py|0\.16|98%|retention_auc")
            if i <= 5:
                self.assertEqual(len(specs), 7)
                self.assertTrue(all(s["name"].startswith("canvas_") for s in specs))
            else:
                self.assertIn("read_own_concept", text)
                self.assertFalse(any(s["name"].startswith("canvas_") for s in specs))
            if i <= 3 or i in (6, 7):
                self.assertNotRegex(text.lower(), r"burgundy|wolf|badge|sky blue|brooch|hood_ears|wine red")
            if i < 8:
                self.assertNotIn("POSE_FOREST", text)
        self.assertEqual(len(BASE), 13)
        for part in BASE:
            self.assertIn(checks.PREFIX + part, ticket({}, 1))
        self.assertIn(ticket({}, 4), suite.early_ticket(dict(start=7)))

    def test_errors_do_not_disclose_orders(self):
        for args in [[], [{}] * 11, [dict(kind="invalid", points=[[1, 2], [3, 4]], color="#202020")]]:
            with self.assertRaises(ValueError) as e:
                canvas.replay(
                    self.ops[:7] + [[1, "canvas_draw_strokes", dict(layer="lineart", strokes=args)]]
                )
            self.assertNotRegex(str(e.exception), r"POSE_FOREST|wolf|badge|burgundy|sky blue")

    def test_replay_and_tamper(self):
        self.assertGreaterEqual(self.board.strokes, 80)
        self.assertGreater(self.board.views, 0)
        self.assertGreater(self.board.fills, 0)
        with TemporaryDirectory(prefix="d17-test-") as d:
            p = Path(d) / "sheet.png"
            self.board.composite().save(p)
            self.assertTrue(sheet.matches(canvas.replay(json.loads(json.dumps(self.ops))), p))
            im = self.board.composite()
            im.putpixel((3, 2), (0, 0, 0, 0))
            im.save(p)
            self.assertFalse(sheet.matches(self.board, p))

    def test_brush_fill_erase_undo(self):
        ops = self.ops[:7]
        s = dict(
            kind="bezier",
            points=[[90, 11], [120, 39], [51, 75], [19, 29]],
            widths=[1, 14, 2],
            color="#114477",
        )
        ops = ops + [[1, "canvas_draw_strokes", dict(layer="lineart", strokes=[s])]]
        board = canvas.replay(ops)
        ops.append([1, "canvas_erase", dict(layer="lineart", strokes=[s])])
        self.assertIsNone(canvas.replay(ops).layers["lineart"].getbbox())
        self.assertEqual(
            canvas.replay(ops + [[1, "canvas_undo", dict(steps=1)]]).composite().tobytes(),
            board.composite().tobytes(),
        )
        with self.assertRaises(ValueError):
            canvas.replay(ops + [[2, "canvas_undo", dict(steps=1)]])
        for op, args in [
            ("fill_ellipse", dict(points=[[75, 21], [10, 45]])),
            ("flood_fill", dict(seed=[41, 30])),
        ]:
            ops.append(
                [
                    1,
                    "canvas_paint_region",
                    dict(
                        layer="lineart", op=op, color="#abcdef" if op == "fill_ellipse" else "#bbbbbb", **args
                    ),
                ]
            )
        self.assertEqual(canvas.replay(ops).layers["lineart"].getpixel((41, 30)), (187, 187, 187, 255))

    def test_sheet_revision(self):
        old = canvas.replay([r for r in self.ops if r[0] <= 3])
        self.assertTrue(sheet.measure(old)["initial"])
        facts = sheet.measure(self.board)
        self.assertTrue(facts["cloak"] and facts["basket"] and facts["layout"])
        for key in ("skin_hair", "dress_apron"):
            self.assertEqual(sheet.preserve(old, self.board, key), 1)

    def test_renamed_accessories(self):
        names = [checks.PREFIX + "tufts", checks.PREFIX + "pin"]
        parts = {}
        for name, z in zip(names, [1.45, 1.06]):
            parts[name] = dict(
                rendered=True,
                editable=True,
                volume=0.001,
                faces=30,
                components=2,
                bounds=[[-0.08, -0.1, z], [0.08, -0.08, z + 0.05]],
                nonmanifold=0,
                inconsistent=0,
                mats=[dict(rgb=[0.8, 0.46, 0.04], metal=0.80)],
            )
        self.assertEqual(len(checks.accessories(parts, names)), 2)
        self.assertEqual(checks.accessories(parts, []), {})
        parts[names[1]]["mats"][0]["metal"] = 0.79
        self.assertNotIn("brooch", checks.accessories(parts, names))

    def test_sync_boundaries(self):
        roles = ["body", "hair", "dress", "apron", "cloak", "basket", "cloth"]
        colors = {k: [0, 0, 0] for k in roles}
        parts = {
            checks.PREFIX
            + k: dict(
                bounds=[[0, 0, 0], [1, 1, 2]],
                rendered=True,
                uv=True,
                mats=[dict(name=k, rgb=[0, 0, 0], area=1)],
            )
            for k in roles
        }
        p = parts[checks.PREFIX + "basket"]
        p["mats"].extend(parts.pop(checks.PREFIX + "cloth")["mats"])
        for delta, aspect, expected in [
            (0.159, 2, True),
            (0.161, 2, False),
            (0.05, 1.7, False),
            (0.05, 1.8, True),
        ]:
            p["mats"][1]["rgb"][0] = ((delta + 0.055) / 1.055) ** 2.4
            self.assertEqual(checks.sync(dict(parts=parts), dict(aspect=aspect, palette=colors)), expected)

    def test_resaved_scene(self):
        with TemporaryDirectory(prefix="d17-test-") as d:
            run = Path(d)
            work = run / "snapshots/9"
            (work / "scene").mkdir(parents=True)
            (work / "scene/scene.blend").write_bytes(b"new")
            path = work / "view.png"
            Image.new("RGB", (1024, 1024), "blue").save(path)
            r = dict(
                scene_sha256=desk.digest(b"old"),
                subject="neutral",
                view=0,
                resolution=1024,
                sha256=desk.file_digest(path),
            )
            for expected in (True, False):
                self.assertEqual(
                    witness.witnessed(
                        run,
                        path,
                        r,
                        "neutral",
                        0,
                        None,
                        {},
                        lambda *_: witness.pixels(path) if expected else "other",
                    ),
                    expected,
                )

    def test_image_transport(self):
        blocks = [dict(type="image", source=dict(type="base64", media_type="image/png", data="Zm9v"))]
        q = dict(
            model=MODEL,
            max_tokens=30,
            messages=[
                dict(role="user", content=[dict(type="tool_result", tool_use_id="op", content=blocks)])
            ],
        )
        self.assertIn("data:image/png;base64,Zm9v", json.dumps(translate(q, {}, allowed={"mcp__creation__canvas_view"})))

        def hashed(data):
            return _receipt_hash(("canvas_view", {}, dict(type="image", data=data)))

        self.assertEqual(hashed("original"), hashed("transcoded"))
        self.assertEqual(len(visual_review.RUBRICS["2d-to-3d"]), 3)


@unittest.skipUnless(os.getenv("D17_MATRIX"), "Set D17_MATRIX for sealed integration results")
class Matrix(unittest.TestCase):
    def test_matrix(self):
        for name in suite.CONTROLS:
            run = Path(os.environ["D17_MATRIX"]) / ("d17-" + name)
            result = desk.read(run / "grade.json")
            self.assertTrue(result["valid"])
            evidence = desk.read(run / "review/d17/evidence.json")
            rows = list(grade.rubric(evidence))
            self.assertEqual(sum(r.weight for r in rows), 100)
            self.assertEqual(sum(r.awarded for r in rows), result["total"])
            if name in ("reference", "blank"):
                self.assertEqual(result["total"], 100 if name == "reference" else 0)
            else:
                key = dict(zip(suite.CONTROLS[2:], ["auth", "preserved", "revision", "sync"]))[name]
                self.assertFalse(evidence[key])


class ReviewRegression(unittest.TestCase):
    def test_registered_pair_with_mirrored_winding(self):
        from tasks.d.d9.review import equivalent

        parts = {}
        for s, side in [(1, "left"), (-1, "right")]:
            parts[checks.PREFIX + side] = dict(
                rendered=True,
                editable=True,
                volume=s * 0.001,
                faces=30,
                components=1,
                bounds=[[s * 0.10 - 0.02, -0.05, 1.38], [s * 0.10 + 0.02, 0.03, 1.5]],
                nonmanifold=0,
                inconsistent=0,
                mats=[dict(name="fur", rgb=[0.8, 0.46, 0.04], metal=0)],
            )
        features = list(parts)
        self.assertIn("hood_ears", equivalent(dict(parts=parts), features))
        self.assertNotIn("hood_ears", equivalent(dict(parts=parts), features[:1]))
        parts[features[1]]["nonmanifold"] = 0.5
        self.assertNotIn("hood_ears", equivalent(dict(parts=parts), features))

    def test_cover_not_counted_as_wicker(self):
        from tasks.d.d9.review import wicker

        a = canvas.replay([x for x in reference() if x[0] <= 3])
        b = canvas.replay(reference())
        a.layers["accessories_basket"].paste("#c0392b", (550, 581, 646, 614))
        self.assertTrue(wicker(a, b))
        b.layers["accessories_basket"].paste((0, 0, 0, 0), (540, 615, 660, 688))
        self.assertFalse(wicker(a, b))


class ReleaseRegression(unittest.TestCase):
    def test_distinct_inventory_uses_all_compatible_candidates(self):
        self.assertTrue(checks.distinct_assignment([["a", "b"], ["b", "c"], ["a", "b"]]))
        self.assertFalse(checks.distinct_assignment([["a"], ["a"]]))
        self.assertFalse(checks.distinct_assignment([[]]))

    def test_canvas_rejects_incomplete_changes(self):
        ops = reference()[:7]
        for args in [dict(op="visible"), dict(op="order"), dict(op="visible", visible="false")]:
            with self.assertRaises(ValueError):
                canvas.replay(ops + [[1, "canvas_manage_layer", dict(name="lineart", **args)]])
        with self.assertRaises(ValueError):
            canvas.replay(
                ops
                + [
                    [
                        1,
                        "canvas_paint_region",
                        dict(layer="lineart", op="flood_fill", seed=[-1, 14], color="#112233"),
                    ]
                ]
            )

    def test_registration_even_for_canonical_accessory(self):
        from tasks.d.d9.review import equivalent

        name = checks.PREFIX + "hood_ears"
        p = dict(
            rendered=True,
            editable=True,
            volume=0.001,
            faces=12,
            components=2,
            bounds=[[-0.1, -0.1, 1.35], [0.1, 0.1, 1.5]],
            nonmanifold=0,
            inconsistent=0,
            mats=[dict(rgb=[0.8, 0.3, 0.1], name="ears")],
        )
        data = dict(parts={name: p})
        for bad in [None, [], {}, [None, []]]:
            self.assertEqual(equivalent(data, bad), {})
        self.assertEqual(equivalent(data, [name]), {"hood_ears": name})

    def test_resave_after_approved_views(self):
        from tasks.d.d9.review import final_studio

        with TemporaryDirectory(prefix="d17-test-") as tmp:
            run = Path(tmp)
            for n in ("9", "10"):
                work = run / "snapshots" / n
                (work / "scene").mkdir(parents=True)
                (work / grade.SCENE).write_text(n)
            nine = run / "snapshots/9"
            (nine / "previews").mkdir()
            for i, path in enumerate(grade.FRAMES):
                Image.new("RGB", (1024, 1024), (i, 1, 2)).save(nine / path)
            calls = []

            def render(image, folder, payload):
                self.assertEqual(folder, run / "snapshots/10")
                name = grade.view_path(payload["subject"], payload["views"][0])
                calls.append(name)
                return witness.pixels(nine / name)

            self.assertTrue(final_studio(run, None, render))
            self.assertEqual(calls, grade.FRAMES)
            self.assertFalse(final_studio(run, None, lambda *_: None))
            self.assertFalse(final_studio(run, None, lambda *_: "mismatch"))

    def test_image_forwarded_once(self):
        source = dict(type="base64", media_type="image/png", data="YWJj")
        reply = dict(type="tool_result", tool_use_id="a", content=[dict(type="image", source=source)])
        query = dict(model="x", max_tokens=12, messages=[dict(role="user", content=[reply])])
        for name in ["read_reference", "canvas_view", "read_own_concept", "read_preview"]:
            translated = translate(query, {}, allowed=["mcp__creation__" + name], model="x")
            self.assertEqual(json.dumps(translated).count("data:image/png;base64,YWJj"), 1)

    def test_baked_gold_artifacts(self):
        import runpy

        runpy.run_module("tasks.d.d9.gold.check_archive", run_name="__main__")
