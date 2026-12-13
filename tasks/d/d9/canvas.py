"""Deterministic Pillow canvas. The same interpreter runs in the desk and during replay."""

import base64
import hashlib
import io
import json
import math
import sys

from PIL import Image, ImageDraw

SIZE = (1536, 1024)
LAYERS = "lineart skin_hair dress_apron cloak_hood accessories_basket shading".split()
V1 = "history/concept_2d_v1"
FINAL = "concept/final_sheet"


def color(value, opacity=1):
    if not (isinstance(value, str) and value.startswith("#") and len(value) == 7 and 0 <= opacity <= 1):
        raise ValueError("Use #RRGGBB and opacity 0..1")
    rgb = bytes.fromhex(value[1:])
    if len(rgb) != 3:
        raise ValueError("Use #RRGGBB")
    return (*rgb, round(255 * opacity))


def points(coords, minimum=2):
    if not minimum <= len(coords) <= 128:
        raise ValueError("Check point count (maximum 128)")
    result = []
    for x, y in coords:
        if not (-1536 <= x <= 3072 and -1024 <= y <= 2048):
            raise ValueError("Point outside drawing range")
        result.append((round(x), round(y)))
    return result


def brush(draw, stroke, ink):
    path = points(stroke["points"])
    kind = stroke.get("kind", "polyline")
    if kind == "bezier":
        if len(path) != 4:
            raise ValueError("Cubic needs four points")
        path = [
            tuple(
                round(
                    sum(
                        a * b
                        for a, b in zip(axis, ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3))
                    )
                )
                for axis in zip(*path)
            )
            for t in (i / 96 for i in range(97))
        ]
    elif kind != "polyline":
        raise ValueError("Use polyline or bezier")
    widths = stroke.get("widths", [stroke.get("width", 3)] * 3)
    if len(widths) != 3 or not all(1 <= w <= 128 for w in widths):
        raise ValueError("Use three widths in 1..128")
    lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
    total = sum(lengths)
    if total < 2:
        raise ValueError("Stroke too short")
    pos = 0
    for a, b, length in zip(path, path[1:], lengths):
        count = max(1, math.ceil(length / 3))
        prev = a
        for i in range(count + 1):
            t = i / count
            u = 2 * (pos + t * length) / total
            k = min(1, int(u))
            r = (widths[k] * (1 - u + k) + widths[k + 1] * (u - k)) / 2
            x, y = [v + (z - v) * t for v, z in zip(a, b)]
            draw.ellipse((x - r, y - r, x + r, y + r), fill=ink)
            if i:
                draw.line((prev, (x, y)), fill=ink, width=max(1, round(2 * r)))
            prev = (x, y)
        pos += length


def encode(image):
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def crop(image, args):
    region = args.get("region", "full")
    box = args.get("bounds") or {
        "front": [0, 0, 768, 1024],
        "back": [768, 0, 1536, 1024],
        "full": [0, 0, *SIZE],
    }.get(region)
    if (
        not box
        or len(box) != 4
        or any(type(v) is not int for v in box)
        or not (0 <= box[0] < box[2] <= 1536 and 0 <= box[1] < box[3] <= 1024)
    ):
        raise ValueError("Use full, front, back or in-sheet bounds [x0,y0,x1,y1]")
    result = image.crop(box)
    size = args.get("size", 512)
    if size not in (256, 512):
        raise ValueError("Choose 256 or 512")
    result.thumbnail((size, size), Image.Resampling.LANCZOS)
    return dict(type="image", mimeType="image/png", data=encode(result))


class Board:
    def __init__(self):
        self.bg = None
        self.layers = {}
        self.order = []
        self.visible = {}
        self.strokes = self.fills = self.views = 0

    def paint(self, name, args):
        im = self.layers[args["layer"]]
        erase = name == "canvas_erase"
        if name in ("canvas_draw_strokes", "canvas_erase"):
            if not 1 <= len(args["strokes"]) <= 10:
                raise ValueError("Supply 1 to 10 strokes")
            for s in args["strokes"]:
                ink = color("#000000" if erase else s["color"], s.get("opacity", 1))
                overlay = Image.new("RGBA", SIZE)
                brush(ImageDraw.Draw(overlay), s, ink)
                bounds = overlay.getbbox()
                if bounds:
                    before = im.crop(bounds)
                    if erase:
                        im.paste((0, 0, 0, 0), mask=overlay.getchannel("A"))
                    else:
                        im.alpha_composite(overlay.crop(bounds), bounds[:2])
                        self.strokes += before.tobytes() != im.crop(bounds).tobytes()
            return
        ink = color(args["color"], args.get("opacity", 1))
        overlay = Image.new("RGBA", SIZE)
        draw = ImageDraw.Draw(overlay)
        if args["op"] == "fill_polygon":
            draw.polygon(points(args["points"], 3), ink)
        elif args["op"] == "fill_ellipse":
            a, b = points(args["points"])
            draw.ellipse((tuple(map(min, a, b)), tuple(map(max, a, b))), ink)
        elif args["op"] == "flood_fill":
            overlay = im.copy()
            seed = points([args["seed"]], 1)[0]
            if not all(0 <= v < limit for v, limit in zip(seed, SIZE)):
                raise ValueError("Flood seed must be on the sheet")
            ImageDraw.floodfill(overlay, seed, ink)
        else:
            raise ValueError("Unknown fill")
        bounds = overlay.getbbox()
        if not bounds:
            return
        before = im.crop(bounds).tobytes()
        if args["op"] == "flood_fill":
            im.paste(overlay)
        else:
            im.alpha_composite(overlay)
        self.fills += before != im.crop(bounds).tobytes()

    def composite(self, selected=None):
        image = Image.new("RGBA", SIZE, self.bg)
        for key in self.order:
            if key in selected if selected is not None else self.visible[key]:
                image.alpha_composite(self.layers[key])
        return image

    def apply(self, row):
        w, name, a = row
        if name == "canvas_init":
            if self.bg or w != 1 or (a["width"], a["height"]) != SIZE:
                raise ValueError("Initialize once in W01 at 1536 x 1024")
            self.bg = color(a["bg_color"])
        elif not self.bg:
            raise ValueError("Initialize first")
        elif name == "canvas_manage_layer":
            key, op = a["name"], a["op"]
            if key not in LAYERS:
                raise ValueError("Use a contracted layer")
            if op == "create" and key not in self.layers:
                self.layers[key] = Image.new("RGBA", SIZE)
                self.visible[key] = True
                self.order.append(key)
            elif op not in ("order", "visible") or key not in self.layers:
                raise ValueError("Check layer and operation")
            if "order" in a:
                self.order.remove(key)
                if type(a["order"]) != int or not 0 <= a["order"] < len(LAYERS):
                    raise ValueError("Layer order is 0 through 5")
                self.order.insert(a["order"], key)
            if op == "order" and "order" not in a:
                raise ValueError("Supply order for a layer move")
            if op == "visible" and "visible" not in a:
                raise ValueError("Supply visible for a visibility change")
            if "visible" in a:
                if not isinstance(a["visible"], bool):
                    raise ValueError("Use a boolean for visible")
                self.visible[key] = a["visible"]
        elif name == "canvas_view":
            self.views += 1
        elif name in ("canvas_draw_strokes", "canvas_paint_region", "canvas_erase"):
            self.paint(name, a)
        else:
            raise ValueError("Unknown operation")

    def project(self, rows):
        return dict(
            size=list(SIZE),
            ops=rows,
            order=self.order,
            visible=self.visible,
            layers={key: hashlib.sha256(im.tobytes()).hexdigest() for key, im in self.layers.items()},
        )


def replay(rows):
    active = []
    previous = 0
    for row in rows:
        w, name, a = row
        if not previous <= w <= 5 or w < 1:
            raise ValueError("Invalid window")
        previous = w
        if name == "canvas_undo":
            n = a["steps"]
            removable = [
                i for i, r in enumerate(active) if r[0] == w and r[1] not in ("canvas_init", "canvas_view")
            ]
            if type(n) != int or not 1 <= n <= len(removable):
                raise ValueError("Undo only edits in this window")
            for i in reversed(removable[-n:]):
                active.pop(i)
        else:
            active.append(row)
    board = Board()
    for row in active:
        board.apply(row)
    return board


if __name__ == "__main__":
    try:
        rows = json.load(sys.stdin)
        board = replay(rows)
        _, tool, args = rows[-1]
        result = {"status": 0, "operations": len(rows)}
        if tool == "canvas_view":
            result = crop(board.composite(args.get("layer_filter")), args)
        print(json.dumps(result))
    except (KeyError, ValueError, TypeError, IndexError, OverflowError, AttributeError) as exc:
        print(json.dumps({"status": 1, "error": str(exc)[:160]}))
