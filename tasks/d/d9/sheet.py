"""Spatial measurements of reconstituted transparent layers in sheet sRGB."""

import hashlib
import numpy as np
from PIL import Image, ImageChops
from .canvas import LAYERS, SIZE


def matches(board, path):
    try:
        with Image.open(path, formats=["PNG"]) as im:
            return (
                im.size == SIZE
                and hashlib.sha256(im.convert("RGBA").tobytes()).digest()
                == hashlib.sha256(board.composite().tobytes()).digest()
            )
    except (OSError, ValueError, TypeError, AttributeError, Image.DecompressionBombError):
        return False


def colors(rgb):
    r, g, b = np.moveaxis(np.asarray(rgb, dtype=float), -1, 0)
    return dict(
        red=(r >= 185) & (r > 1.7 * g) & (r > 1.6 * b),
        wine=(r >= 65) & (r < 185) & (r > 1.7 * g) & (r > 1.25 * b),
        gold=(r > 165) & (g > 110) & (g < 0.95 * r) & (b < 0.72 * g),
        white=np.minimum(np.minimum(r, g), b) >= 235,
        dark=np.maximum(np.maximum(r, g), b) < 110,
        brown=(r > 65) & (r > 1.13 * g) & (g > 1.12 * b) & (g > 38),
        sky=(b > 165) & (g > 120) & (b > g) & (g > 1.12 * r),
        skin=(r > 180) & (g > 118) & (b < g) & (g < r),
    )


def mode(rgb):
    if len(rgb) < 50:
        return None
    values, counts = np.unique(rgb.reshape(-1, 3), axis=0, return_counts=True)
    return values[counts.argmax()].tolist()


def measure(board):
    if not board.bg or not all(k in board.layers for k in LAYERS):
        return {}
    images = board.layers
    sheet = ImageChops.difference(board.composite().convert("RGB"), Image.new("RGB", SIZE, board.bg[:3]))
    halves = [sheet.crop((x, 0, x + 768, 1024)).getbbox() for x in (0, 768)]
    if not all(halves):
        return {}
    valid = all(board.visible[k] and images[k].getbbox() for k in LAYERS)
    palette, views = {}, []
    for i, (l, t, r, b) in enumerate(halves):
        w, h = r - l, b - t

        def arr(key):
            return np.asarray(images[key].crop((i * 768, 0, i * 768 + 768, 1024)))[:, :: 1 if not i else -1]

        cloak, dress, acc, skin = map(arr, ["cloak_hood", "dress_apron", "accessories_basket", "skin_hair"])
        if i:
            l, r = 768 - r, 768 - l
        y, x = np.ogrid[:1024, :768]
        middle = (l + r) / 2

        def masks(layer):
            return {key: v & (layer[:, :, 3] > 96) for key, v in colors(layer[:, :, :3]).items()}

        c, a = masks(cloak), masks(acc)
        basket = (x > middle + 0.08 * w) & (y > t + 0.36 * h) & (y < t + 0.79 * h)
        cover = basket & (a["red"] | a["sky"])
        wicker = basket & a["brown"]
        top = (y < t + 0.032 * h) & (cloak[:, :, 3] > 128)
        columns = np.flatnonzero(top.sum(0) > 4)
        peaks = [g for g in np.split(columns, np.where(np.diff(columns) > 1)[0] + 1) if len(g) > 5]
        ears = any(second[0] - first[-1] > 0.06 * w for first, second in zip(peaks, peaks[1:]))
        gold = c["gold"]
        hem = gold & (y > t + 0.42 * h) & (y < t + 0.79 * h)
        pin = gold & (y > t + 0.18 * h) & (y < t + 0.415 * h) & (abs(x - middle) < 0.22 * w)
        views.append(
            dict(
                layout=0.65 <= h / 1024 <= 0.90 and abs(middle - 384) < 145 and w > 140 and l > 0 and r < 768,
                red=c["red"].sum() > max(900, c["wine"].sum() * 2),
                wine=c["wine"].sum() > max(900, c["red"].sum() * 2),
                ears=ears,
                hem=hem.sum() > 130 and (hem.sum(0) > 0).sum() > 0.14 * w,
                badge=pin.sum() > 85,
                basket=wicker.sum() > 300,
                red_cover=(a["red"] & basket).sum() > 200,
                sky_cover=(a["sky"] & basket).sum() > 200 and (a["red"] & basket).sum() < 0.1 * cover.sum(),
            )
        )
        if not i:
            d, s = masks(dress), masks(skin)
            for role, layer, mask in [
                ("body", skin, s["skin"]),
                ("hair", skin, s["brown"] & ~s["skin"]),
                ("dress", dress, d["dark"]),
                ("apron", dress, d["white"]),
                ("cloak", cloak, c["red"] | c["wine"]),
                ("basket", acc, wicker),
                ("cloth", acc, cover),
            ]:
                palette[role] = mode(layer[mask, :3])
            aspect = h / w

    def both(*names):
        return all(v[k] for k in names for v in views)

    return dict(
        layout=bool(valid and both("layout")),
        initial=bool(
            both("red", "basket", "red_cover")
            and palette["dress"]
            and palette["apron"]
            and not views[0]["badge"]
            and not both("ears")
        ),
        cloak=bool(both("wine", "ears", "hem") and views[0]["badge"]),
        basket=bool(both("basket", "sky_cover")),
        palette=palette,
        aspect=aspect,
        views=[{k: bool(v) for k, v in view.items()} for view in views],
    )


def preserve(a, b, key):
    if key not in a.layers or key not in b.layers or not b.visible[key]:
        return 0.0
    old, new = [np.asarray(board.layers[key]) for board in (a, b)]
    occupied = (old[:, :, 3] > 0) | (new[:, :, 3] > 0)
    return float((old[occupied] == new[occupied]).all(axis=1).mean()) if occupied.any() else 0.0


def basket_preserved(before, after):
    key = "accessories_basket"
    if not all(key in board.layers and board.visible[key] for board in (before, after)):
        return False
    for x in (0, 768):
        masks = []
        for board in (before, after):
            layer = np.asarray(board.layers[key].crop((x, 0, x + 768, 1024)))
            if x:
                layer = layer[:, ::-1]
            layer = layer[320:780, 390:]
            masks.append(colors(layer[:, :, :3])["brown"] & (layer[:, :, 3] > 96))
        if (masks[0] & masks[1]).sum() < 0.90 * max(1, (masks[0] | masks[1]).sum()):
            return False
    return True
