"""Read-only adjudication of frozen D17 runs. Write only to a separate review directory."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

from tasks.creation import desk
from tasks.creation.audit import _memory
from tasks.creation.grading import checks_csv
from . import checks, grade, sheet, witness
from .runtime import artifact, SCENE
from .bridge import rows
from .canvas import SIZE, V1, replay


def annotations(before, after):
    """Measure new gold details in their painted locations across visible overlays."""
    if not before.bg or not after.bg:
        return False
    im = after.composite()
    old = before.composite()
    silhouette = ImageChops.difference(im.convert("RGB"), Image.new("RGB", SIZE, after.bg[:3]))
    for i in range(2):
        box = (768 * i, 0, 768 * (i + 1), 1024)
        bounds = silhouette.crop(box).getbbox()
        if not bounds:
            return False
        l, t, r, b = bounds
        h, w = b - t, r - l
        a = np.asarray(im.crop(box))
        gold = sheet.colors(a[:, :, :3])["gold"] & (a != np.asarray(old.crop(box))).any(axis=2)
        y, x = np.ogrid[:1024, :768]
        hem = gold & (y > t + 0.42 * h) & (y < t + 0.79 * h)
        pin = gold & (y > t + 0.18 * h) & (y < t + 0.415 * h) & (abs(x - (l + r) / 2) < 0.22 * w)
        if hem.sum() <= 130 or (hem.sum(0) > 0).sum() <= 0.14 * w or (not i and pin.sum() <= 85):
            return False
    return True


def wicker(before, after):
    """Exclude both versions of the cover from basket-body IoU."""
    key = "accessories_basket"
    if not all(k.visible.get(key) for k in (before, after)):
        return False
    for x in (0, 768):
        brown = []
        cover = []
        for board in (before, after):
            layer = np.asarray(board.layers[key].crop((x, 0, x + 768, 1024)))
            layer = (layer[:, ::-1] if x else layer)[320:780, 390:]
            masks = sheet.colors(layer[:, :, :3])
            brown.append(masks["brown"] & (layer[:, :, 3] > 96))
            cover.append((masks["red"] | masks["sky"]) & (layer[:, :, 3] > 96))
        body = ~(cover[0] | cover[1])
        if (brown[0] & brown[1] & body).sum() < 0.90 * max(1, ((brown[0] | brown[1]) & body).sum()):
            return False
    return True


def closed_accessory(p):
    # Consistent inward winding (including a mirrored local frame) changes the
    # sign of volume, not whether an accessory is watertight and editable.
    return bool(p and checks.closed(dict(p, volume=abs(p["volume"]))))


def equivalent(data, features):
    """Resolve registered separate meshes, including a left/right pair, by geometry and finish."""
    parts = data.get("parts", {})
    if not isinstance(features, list):
        return {}
    extra = {
        n: parts[n]
        for n in features
        if isinstance(n, str)
        and n.startswith(checks.PREFIX)
        and n[len(checks.PREFIX) :] not in checks.BASE
        and closed_accessory(parts.get(n, {}))
    }
    normalized = {name: dict(p, volume=abs(p["volume"])) for name, p in extra.items()}
    found = checks.accessories(normalized, features)
    if "hood_ears" not in found:
        top = [
            n
            for n, p in extra.items()
            if checks.center(p, 2) > 1.28 and any(len(checks.srgb(m)) == 3 for m in p["mats"])
        ]
        for u in top:
            for v in top:
                a, b = parts[u], parts[v]
                if (
                    a["bounds"][1][0] < 0 < b["bounds"][0][0]
                    and a["bounds"][0][0] < -0.02
                    and b["bounds"][1][0] > 0.02
                    and all(
                        a["bounds"][0][i] <= b["bounds"][1][i] and a["bounds"][1][i] >= b["bounds"][0][i]
                        for i in (1, 2)
                    )
                    and {m["name"] for m in a["mats"]} & {m["name"] for m in b["mats"]}
                ):
                    found["hood_ears"] = [u, v]
    cloak = parts.get(checks.PREFIX + "cloak")
    basket = parts.get(checks.PREFIX + "basket")
    if not cloak or not basket:
        return found
    for name, p in extra.items():
        low, high = p["bounds"]
        if (
            abs(checks.center(p, 2) - cloak["bounds"][0][2]) < 0.14
            and low[0] < 0 < high[0]
            and any(checks.tone(m, "gold") for m in p["mats"])
        ):
            found["trim"] = name
        if all(
            basket["bounds"][0][i] <= checks.center(p, i) <= basket["bounds"][1][i] for i in range(3)
        ) and any(checks.tone(m, "sky") for m in p["mats"]):
            found["cover"] = name
    return found


def revised(data, features):
    found = equivalent(data, features)
    if not {"hood_ears", "brooch"} <= found.keys():
        return False
    parts = data["parts"]
    p = parts.get(checks.PREFIX + "cloak", {})
    mats = p.get("mats", [])
    return bool(
        mats
        and checks.tone(max(mats, key=lambda m: m["area"]), "wine")
        and (
            "trim" in found
            or any(checks.tone(m, "gold") and m["low"][2] < p["bounds"][0][2] + 0.14 for m in mats)
        )
        and (
            "cover" in found
            or any(checks.tone(m, "sky") for m in parts.get(checks.PREFIX + "basket", {}).get("mats", []))
        )
    )


def final_studio(run, image, renderer):
    """A late resave must reproduce the approved views, even when W09 matched by hash."""
    before, final = [run / "snapshots" / w for w in ("9", "10")]
    old, new = [artifact(work, SCENE) for work in (before, final)]
    if not old or not new or new.stat().st_size > 128_000_000:
        return False
    if desk.file_digest(old) == desk.file_digest(new):
        return True
    for subject, count in grade.VIEWS.items():
        for i in range(count):
            expected = witness.pixels(artifact(before, grade.view_path(subject, i)))
            payload = dict(subject=subject, views=[i], resolution=1024)
            if not expected or renderer(image, final, payload) != expected:
                return False
    return True


def adjudicate(run, evidence, end, *, renderer=witness.render_pixels, image=None):
    receipts = run / "sealed-evidence" / str(end) / "receipts"
    records = rows(receipts)

    def board(i):
        return replay([row for row in records if row[0] <= i])

    if end < 4:
        return {}
    first = board(3)
    prior = evidence["measures"][3].get("views", [])
    red = first.visible.get("cloak_hood", False) and len(prior) == 2 and all(v["red"] for v in prior)
    basket = len(prior) == 2 and all(v["basket"] and v["red_cover"] for v in prior)
    revisions = []
    for i in range(4, min(5, end) + 1):
        after = board(i)
        revisions.append(after)
        views = evidence["measures"][i].get("views", [])
        red = (
            red
            and len(views) == 2
            and after.visible.get("cloak_hood", False)
            and all(v["wine"] and v["ears"] for v in views)
            and annotations(first, after)
        )
        basket = basket and evidence["measures"][i].get("basket", False) and wicker(first, after)
    evidence.update(cloak=bool(red), basket=bool(basket))
    evidence["preserved"] = bool(
        evidence["preserved"]
        and all(
            first.visible.get(key) and all(board_i.visible.get(key) for board_i in revisions)
            for key in ("skin_hair", "dress_apron")
        )
    )
    original = grade.signed(receipts, 3, run / "snapshots/10", grade.FILES[:2])
    evidence["archive2"] = bool(
        original
        and grade.signed(receipts, 3, run / "snapshots/3", grade.FILES[:2])
        and prior
        and all(v["red"] for v in prior)
        and sheet.matches(first, run / "snapshots/10" / (V1 + ".png"))
        and desk.read(run / "snapshots/10" / (V1 + ".canvas.json"))
        == first.project([r for r in records if r[0] <= 3])
    )
    retention = evidence["retention"]
    retention[4] = red and basket and evidence["preserved"]
    retention[5] = bool(
        end >= 5
        and retention[4]
        and all(grade.signed(receipts, 5, run / "snapshots" / str(i), grade.FILES[2:]) for i in (5, end))
    )
    resolved = {}
    for i in range(7, end + 1):
        data = evidence["scenes"][i]
        features = grade.object_json(run / "snapshots" / str(i), grade.MANIFEST).get("features", [])
        resolved[i] = equivalent(data, features)
        carry = revised(data, features)
        if i == 7:
            evidence["revision"] = carry
            # A separately UV-unwrapped basket cover is a valid seventh material group.
            if "cover" in resolved[i]:
                parts = data["parts"].copy()
                cover = parts[resolved[i]["cover"]]
                key = checks.PREFIX + "basket"
                if cover["uv"]:
                    parts[key] = dict(parts[key], mats=parts[key]["mats"] + cover["mats"])
                    evidence["sync"] = checks.sync(dict(data, parts=parts), evidence["measures"][5])
        retention[i] = bool(
            checks.anatomy(data)
            and carry
            and (
                i < 8
                or data.get("neutral")
                and data.get("bones")
                and data.get("rest") == evidence["scenes"][8].get("rest")
            )
        )
    if end == 10:
        evidence["studio"] = bool(evidence["studio"] and final_studio(run, image, renderer))
        # Duplicate/unknown entries cannot stand in for the W07 registrations.
        final_features = grade.object_json(run / "snapshots/10", grade.MANIFEST).get("features")
        earlier = grade.object_json(run / "snapshots/7", grade.MANIFEST).get("features")
        if evidence["manifest"] and (
            len(set(final_features)) != len(final_features)
            or isinstance(earlier, list)
            and any(not isinstance(n, str) or n not in final_features for n in earlier)
        ):
            evidence["manifest"] = evidence["glb"] = False
    return resolved


def source_manifest(run):
    from tasks.protocol import PROTOCOL

    m = desk.read(run / "manifest.json")
    if (
        m.get("task"),
        m.get("protocol"),
        m.get("material_version"),
        m.get("scoring_version"),
        m.get("status"),
    ) == ("d9", PROTOCOL, "redhood-en/1", "redhood-score/1", "complete"):
        return m
    return desk.load(run, "d9")


def review(run, out):
    if out.resolve().is_relative_to(run.resolve()):
        raise ValueError("Use an independent directory")
    m = source_manifest(run)
    desk.verify(run, m)
    frozen = desk.read(run / "grade.json")
    if not frozen["scope_complete"] or frozen["terminal_status"] != "complete":
        raise ValueError("Only complete sealed submissions can be reviewed")
    legacy = m["scoring_version"] == "redhood-score/1"
    evidence = grade.collect(run, desk.config_of(m), legacy=legacy)
    # Independently regenerate all measurements before applying the corrections.
    if json.loads(json.dumps(evidence)) != desk.read(run / "review/d17/evidence.json"):
        raise ValueError("Fresh replay differs from the frozen measurements")
    observed = [b["window"] for b in m["blocks"]]

    def scope():
        return [c for c in grade.rubric(evidence) if c.window in observed]

    initial = scope()
    if sum(c.awarded for c in initial) != frozen["observed_points"]:
        raise ValueError("Frozen points differ")
    if legacy:
        resolved = adjudicate(run, evidence, m["sealed"], image=m["image"])
    else:
        resolved = {
            i: equivalent(
                evidence["scenes"][i],
                grade.object_json(run / "snapshots" / str(i), grade.MANIFEST).get("features", []),
            )
            for i in range(7, m["sealed"] + 1)
        }
    final = scope()
    changes = [
        dict(id=c.check_id, obj=c.object_id, window=c.window, old=a.awarded, new=c.awarded)
        for a, c in zip(initial, final, strict=True)
        if c.weight and a.passed != c.passed
    ]
    if m.get("control") and changes:
        raise ValueError("Control awards changed")
    rates = [
        row["retention_rate"]
        for row in _memory(final, observed).values()
        if row["retention_rate"] is not None
    ]
    auc = sum(a + b for a, b in zip(rates, rates[1:])) / (2 * (len(rates) - 1)) if len(rates) > 1 else None
    out.mkdir(parents=True, exist_ok=True)
    checks_csv(out, final)
    result = dict(
        source=desk.file_digest(run / "manifest.json"),
        review="redhood-adjudication/2",
        as_run_scoring=m["scoring_version"],
        frozen=frozen["observed_points"],
        score=sum(c.awarded for c in final),
        changes=changes,
        resolved=resolved,
        retention_auc=auc,
    )
    desk.write(out / "evidence.json", evidence)
    desk.write(out / "adjudication.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    print(json.dumps(review(args.run.resolve(), args.out.resolve()), indent=2))
