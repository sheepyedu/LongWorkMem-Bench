"""Export signed end-of-week MetroFlow maps from an operator journal."""

import argparse
from html import escape
from pathlib import Path

from tasks.s17.scenario import PUBLIC_SEED, WEEKS, segments

from .review import journal

COLORS = ("#0369a1", "#be185d", "#91610a", "#18816b", "#643b9f", "#bd3e18", "#252c35")
SYMBOLS = {"housing": "●", "business": "■", "education": "▲", "civic": "◆", "airport": "★", "venue": "✚"}
UNIT = 17


def x_coord(x):
    return 50 + x * UNIT


def y_coord(y):
    return 78 + y * UNIT


def element(tag, attributes, content=None):
    attrs = " ".join(f'{key}="{escape(str(value), quote=True)}"' for key, value in attributes.items())
    return f"<{tag} {attrs}/>" if content is None else f"<{tag} {attrs}>{escape(content)}</{tag}>"


def text(x, y, value, **attrs):
    return element("text", {"x": x, "y": y, **attrs}, value)


def edge(a, b, **attrs):
    return element("line", {"x1": x_coord(a["x"]), "y1": y_coord(a["y"]),
                            "x2": x_coord(b["x"]), "y2": y_coord(b["y"]), **attrs})


def draw(week, snapshot, peak):
    stations = {s["id"]: s for s in snapshot["stations"]}
    lines = snapshot["lines"]
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1130 850" role="img">',
           f'<title>Meridian Bay rail network. Week {week}.</title>',
           '<rect width="1130" height="850" fill="#f6f4ef"/>',
           '<g font-family="system-ui, sans-serif" fill="#172b3a">',
           text(50, 38, f"Meridian Bay · Week {week}", **{"font-size": 28, "font-weight": 700}),
           text(50, 62, f'{len(stations)} open stations   ·   {len(lines)} lines   ·   '
                        f'{snapshot["incident_count"]} cumulative incidents', **{"font-size": 14})]
    river = {"stroke": "#b5d8e6", "stroke-width": UNIT * 1.6}
    for y, name in ((13, "North River"), (27, "South River")):
        out.append(edge({"x": 0, "y": y}, {"x": 60, "y": y}, **river))
        out.append(text(x_coord(0) + 6, y_coord(y) - 1, name, **{"font-size": 12, "fill": "#214d61"}))
    out.append(edge({"x": 42, "y": 0}, {"x": 42, "y": 40}, **river))
    for track in snapshot["tracks"]:
        if track["a"] in stations and track["b"] in stations:
            out.append(edge(stations[track["a"]], stations[track["b"]], stroke="#b1a99a",
                            **{"stroke-width": 2, "stroke-dasharray": "4 6"}))
    for route, color in zip(lines, COLORS):
        for a, b in segments(route["path"], route["loop"]):
            opacity = 0.98 if route["dispatch"] else 0.34
            out.append(edge(stations[a], stations[b], stroke=color, opacity=opacity,
                            **{"stroke-width": 6, "stroke-linecap": "round"}))
    for name, mark in stations.items():
        x, y = x_coord(mark["x"]), y_coord(mark["y"])
        warning = 180 if mark["interchange"] else 60
        count = peak.get(name, 0)
        color = "#d0462f" if count > warning else "#d99c44" if count >= warning * 0.72 else "#dfe3e6"
        out.append(f'<g><title>{escape(mark["name"])} · peak {count} / {warning}</title>')
        out.append(element("circle", {"cx": x, "cy": y, "r": 10, "fill": "#faf9f3", "stroke": color,
                                      "stroke-width": 3 if mark["interchange"] else 2}))
        out.append(text(x, y + 4, SYMBOLS[mark["kind"]], **{"text-anchor": "middle", "font-size": 11}))
        out.append(text(x + 10, y - 10, name, **{"font-size": 10, "paint-order": "stroke",
                                               "stroke-width": 2, "stroke": "#f6f4ef"}))
        out.append("</g>")
    for index, (route, color) in enumerate(zip(lines, COLORS)):
        px = 50 + index * 150
        out.append(element("rect", {"x": px, "y": 797, "width": 21, "height": 4, "fill": color}))
        out.append(text(px + 28, 805, route["id"], **{"font-size": 11}))
    out.append(text(50, 832, "Orange rims approach the platform limit. Red rims exceeded it during the week.",
                    **{"font-size": 12}))
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rollout", type=Path)
    parser.add_argument("vault", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--week", type=int, choices=range(1, WEEKS + 1))
    parser.add_argument("--seed", type=int, default=PUBLIC_SEED)
    args = parser.parse_args()
    _, _, _, seals, snapshots = journal(args.rollout, args.vault, args.seed)
    args.output.mkdir(parents=True, exist_ok=True)
    weeks = [args.week] if args.week else range(1, WEEKS + 1)
    for week in weeks:
        end = week * 5
        if end not in snapshots:
            raise ValueError(f"Week {week} has no completed review.")
        peak = {}
        for w in range(end - 3, end):
            for stop, count in seals[w]["operating_report"]["peak_platform"].items():
                peak[stop] = max(peak.get(stop, 0), count)
        (args.output / f"week-{week:02}.svg").write_text(draw(week, snapshots[end], peak), encoding="utf-8")


if __name__ == "__main__":
    main()
