"""Original survey drawings for the seat. No external image URLs."""

import base64
import io

from PIL import Image, ImageDraw, ImageFont

from .case import PLACES


def plate(place, places, edges, exhibit=None):
    image = Image.new("RGB", (960, 560), "#f0ebdf")
    pen = ImageDraw.Draw(image)
    ink, red = "#24343c", "#9e452c"
    font = ImageFont.load_default(size=16)
    title = ImageFont.load_default(size=24)
    pen.text((18, 12), exhibit or "Martinaise / survey map", font=title, fill=ink)
    if exhibit == "Field sketch / recovered exhibit":
        pen.polygon(
            [
                (220, 245),
                (249, 194),
                (386, 166),
                (494, 204),
                (524, 273),
                (460, 307),
                (296, 316),
            ],
            fill="#bc935b",
            outline=ink,
            width=4,
        )
        pen.polygon(
            [(249, 194), (323, 221), (380, 206), (423, 238), (494, 204), (386, 166)],
            fill="#686a67",
            outline=ink,
            width=3,
        )
        pen.line([(380, 206), (367, 127), (495, 127)], fill=ink, width=2)
        pen.text((500, 116), "Exposed centre", font=font, fill=ink)
        pen.line([(430, 289), (466, 365), (520, 365)], fill=ink, width=2)
        pen.text((524, 354), "Outer layer", font=font, fill=ink)
    else:
        for a, b in edges:
            pen.line((PLACES[a].xy, PLACES[b].xy), fill="#73827d", width=4)
        for key in places:
            x, y = PLACES[key].xy
            pen.ellipse((x - 6, y - 6, x + 6, y + 6), fill=red if key == place else ink)
            pen.text((x, y + 9), PLACES[key].name, anchor="mt", font=font, fill=ink)
        pen.text(
            (18, 525),
            "Red = present position. Lines show available travel.",
            font=font,
            fill=ink,
        )
    out = io.BytesIO()
    image.save(out, format="PNG")
    return {
        "type": "image",
        "mimeType": "image/png",
        "data": base64.b64encode(out.getvalue()).decode("ascii"),
    }


PORTRAITS = {
    "Officer in orange": "portrait_kitsuragi.png",
    "Lena": "portrait_lena.png",
    "Joyce": "portrait_joyce.png",
    "Union chairman": "portrait_evrart.png",
    "Titus Hardie": "portrait_titus.png",
    "Klaasje": "portrait_klaasje.png",
    "Washerwoman": "portrait_washerwoman.png",
    "Tiago": "portrait_tiago.png",
    "Man at the fort": "portrait_deserter.png",
    "Precinct colleagues": "portrait_jean.png",
}


def portrait(path):
    with Image.open(path) as img:
        img.thumbnail((512, 512))
        out = io.BytesIO()
        img.convert("RGB").save(out, format="PNG")
    return {
        "type": "image",
        "mimeType": "image/png",
        "data": base64.b64encode(out.getvalue()).decode("ascii"),
    }
