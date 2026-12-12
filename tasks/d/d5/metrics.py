"""Host annotations. Coordinates in a 600-wide copy of the drawing, not a 3D target."""

from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw

# Filled contour landmarks traced in the source drawing. Lettering, motion of
# loose strands and annotations are excluded. Both dressed elevations are used.
OUTLINES = {
    "front": (
        86,
        [
            (67, 15),
            (78, 28),
            (94, 28),
            (105, 15),
            (103, 46),
            (112, 87),
            (132, 106),
            (123, 126),
            (149, 178),
            (140, 195),
            (129, 193),
            (124, 222),
            (106, 223),
            (101, 274),
            (104, 300),
            (102, 317),
            (91, 317),
            (86, 282),
            (83, 234),
            (77, 279),
            (82, 303),
            (80, 317),
            (68, 317),
            (66, 295),
            (69, 276),
            (64, 223),
            (46, 222),
            (43, 193),
            (31, 195),
            (23, 177),
            (47, 126),
            (38, 105),
            (57, 87),
            (66, 47),
        ],
    ),
    "back": (
        316,
        [
            (297, 16),
            (307, 27),
            (325, 27),
            (334, 16),
            (336, 47),
            (345, 84),
            (361, 104),
            (355, 124),
            (378, 178),
            (368, 196),
            (359, 194),
            (353, 222),
            (335, 223),
            (328, 272),
            (333, 305),
            (331, 317),
            (320, 317),
            (315, 270),
            (313, 241),
            (306, 280),
            (311, 309),
            (309, 317),
            (296, 317),
            (296, 300),
            (299, 279),
            (294, 223),
            (275, 222),
            (271, 194),
            (261, 196),
            (251, 176),
            (276, 123),
            (269, 106),
            (289, 85),
            (295, 60),
        ],
    ),
    "side": (
        200,
        [
            (187, 16),
            (196, 28),
            (204, 16),
            (211, 35),
            (213, 64),
            (246, 105),
            (243, 118),
            (229, 122),
            (237, 143),
            (231, 151),
            (258, 186),
            (269, 218),
            (266, 256),
            (250, 277),
            (249, 248),
            (230, 224),
            (208, 218),
            (210, 300),
            (211, 317),
            (175, 317),
            (177, 309),
            (192, 299),
            (188, 265),
            (186, 224),
            (174, 219),
            (171, 198),
            (183, 140),
            (174, 119),
            (190, 89),
            (180, 78),
            (177, 58),
            (185, 45),
        ],
    ),
}


def fill(polygons):
    canvas = Image.new("L", (512, 512))
    draw = ImageDraw.Draw(canvas)
    for poly in polygons:
        draw.polygon(poly, fill=255)
    return np.asarray(canvas) > 127


@lru_cache
def target(view):
    origin, points = OUTLINES[view]
    scale = 1.56 * 512 / (302 * 1.8)
    return fill(
        [[(256 + (x - origin) * scale, 256 + (y - 166) * scale) for x, y in points]]
    )


def iou(a, b):
    union = np.count_nonzero(a | b)
    return float(np.count_nonzero(a & b) / union) if union else 0.0


def fidelity(surface):
    with np.load(surface, allow_pickle=False) as data:
        v, f = data["v"], data["f"]
    x, y, z = v.T
    scores = {}
    for name, h in zip(OUTLINES, (x, -x, y)):
        points = 256 + np.column_stack([h, 0.78 - z]) * (512 / 1.8)
        mask = fill(points[f].reshape(-1, 6).tolist())
        scores[name] = iou(mask, target(name))
    return dict(views=scores, iou=sum(scores.values()) / 3, depth=float(np.ptp(y)))
