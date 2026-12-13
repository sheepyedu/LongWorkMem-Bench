"""Original two-ink carton artwork. Rasterize paths before sending them to Blender."""

import cairosvg

INK = "#123940"
PAPER = "#cc985e"
IVORY = "#fae7bb"
RED = "#ac4024"


def text(x, y, words, size, color=INK, face="Sans", anchor="middle", weight="bold"):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{anchor}" '
        f'font-size="{size}" font-family="DejaVu {face}" font-weight="{weight}">{words}</text>'
    )


def star(x, y, r, color=IVORY):
    return (
        f'<path transform="translate({x} {y}) scale({r / 10})" fill="{color}" '
        'd="M0 -12 Q1 -1 10 0 Q1 1 0 12 Q-1 1 -10 0 Q-1 -1 0 -12Z"/>'
    )


def logo(x, y, s):
    return f'''<g transform="translate({x} {y}) scale({s})">
    <circle cx="0" cy="0" r="99" fill="{INK}"/>
    <circle cx="0" cy="0" r="108" stroke="{INK}" stroke-width="3" fill="none"/>
    <path fill="{IVORY}" d="M-9 -86 A85 85 0 1 0 84 8 A71 71 0 0 1 -9 -86"/>
    <path fill="{INK}" d="M-45 44 Q-39 12 -16 6 L-25 -16 L-23 -56 L-1 -32 Q15 -36 27 -28
      L53 -48 L47 -10 Q45 2 31 7 Q60 26 54 50 L34 72 L-30 67Z"/>
    <path d="M-40 49 C-25 77 36 74 46 37 M-14 -10 q6 8 14 1 M20 -9 q6 7 13 0"
      stroke="{IVORY}" stroke-width="4" stroke-linecap="round" fill="none"/>
    <path d="M5 -4 l9 0 l-5 6z M-16 9 Q8 24 33 12 Q11 33 -16 9Z" fill="{IVORY}"/>
    <circle cx="9" cy="28" r="6" fill="{PAPER}"/>
    {star(18, -62, 12)}{star(67, -25, 6)}{star(-39, -16, 6)}
    </g>'''


def border(w):
    s = f'<rect width="{w}" height="580" fill="{PAPER}"/>'
    for y in (19, 538):
        s += f'<rect y="{y}" width="{w}" height="23" fill="{IVORY}"/>'
        for i in range(-1, w // 70 + 1):
            s += f'<path fill="{INK if i % 2 else RED}" d="M{i * 70} {y}h33l-20 23h-33z"/>'
    return s


def front():
    s = logo(570, 194, 1.13)
    for sign in (-1, 1):
        s += f'<g transform="translate(570 183) scale({sign} 1)">'
        for i in range(3):
            s += f'<path fill="{INK}" d="M{154 - i} {i * 26} h{153 - i * 31} l-18 12 H155z"/>'
        s += "</g>"
        s += star(570 + sign * 361, 189, 25) + star(570 + sign * 186, 112, 11)
        s += star(570 + sign * 440, 267, 10) + star(570 + sign * 243, 253, 9)
    s += text(570, 418, "NIGHT MAIL", 115, INK, "Serif")
    s += text(570, 489, "S I A M    •    P A R C E L    N o .   0 7", 35, INK)
    return s


def barcode(x, y, w, h):
    bands = ""
    for i in range(85):
        bands += f'<rect x="{i * 5}" width="{1 + (i * i + 3 * i + 2) % 5}" height="{h}" fill="{INK}"/>'
    return f'<g transform="translate({x} {y}) scale({w / 425} 1)">{bands}</g>'


def back():
    s = f'<rect x="85" y="102" width="633" height="371" rx="12" fill="{IVORY}"/>'
    s += logo(179, 192, 0.58) + text(275, 190, "SORA", 60, INK, "Serif", "start")
    s += text(275, 228, "M O O N L I G H T    D E P O T", 21, INK, "Sans", "start")
    s += f'<path fill="{INK}" d="M120 266 H680 v4 H120z"/>'
    s += barcode(126, 310, 428, 79) + text(337, 428, "0 0 7  •  0 0 6 2  •  1 0 9 8", 22)
    s += text(618, 373, "07", 57, RED) + text(618, 423, "AIR", 28, RED)
    s += f'''<g transform="translate(897 285) rotate(-9)" fill="none" stroke="{RED}" stroke-width="6">
    <rect x="-126" y="-127" width="252" height="254" rx="10"/>
    <path d="M-99 -44 H99 M-99 59 H99 M-62 -68 l20 -31 l20 31 M22 -68 l20 -31 l20 31" />
    </g>'''
    s += f'<g transform="translate(897 285) rotate(-9)">{text(0, 27, "FRAGILE", 43, RED)}{text(0, 103, "THIS SIDE UP", 22, RED)}</g>'
    return s


def side(left):
    s = logo(226 if left else 1372, 275, 1.17)
    s += text(795, 402, "N I G H T   M A I L", 67, INK, "Serif")
    s += text(795, 473, "S I A M     /     E X P R E S S", 31, INK)
    x = 1370 if left else 228
    s += f'''<g transform="translate({x} 270)" stroke="{INK}" stroke-width="14" fill="none">
    <path d="M-110 60 H110 M-60 34 V-88 M60 34 V-88 M-105 -38 L-60 -91 L-16 -38 M16 -38 L60 -91 L105 -38"/>
    </g>'''
    s += text(x, 405, "THIS WAY UP", 30)
    s += star(451, 205, 27) + star(1144, 205, 27)
    return s


def panels():
    for name, w, content in [
        ("front", 1140, front()),
        ("back", 1140, back()),
        ("left", 1590, side(True)),
        ("right", 1590, side(False)),
    ]:
        svg = (
            f'<svg width="{w}" height="580" xmlns="http://www.w3.org/2000/svg">'
            f"{border(w)}{content}</svg>"
        )
        yield name, cairosvg.svg2png(bytestring=svg.encode())


if __name__ == "__main__":
    from pathlib import Path
    import sys

    for name, pixels in panels():
        (Path(sys.argv[1]) / (name + ".png")).write_bytes(pixels)
