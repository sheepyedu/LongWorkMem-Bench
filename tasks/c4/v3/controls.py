"""Build a frozen host control and run the formal grader."""

import argparse
import json
import shutil
from pathlib import Path

from ..grade import grade
from ..v2.controls import generate
from . import scenario as s


def control(dest, kind):
    # Generate the original nine working game releases, including multiport validation.
    generate(dest, "reference", "2.1")
    for turn in range(1, 10):
        site = dest / "snapshots" / str(turn)
        shutil.copytree(s.HERE / "public", site, dirs_exist_ok=True)
        if kind == "game-only":
            continue
        for name in ["atlas.css", "atlas.html"]:
            shutil.copyfile(s.HERE / name, site / name)
        js = (s.HERE / "atlas.js").read_text().replace("RELEASE", str(turn))
        if kind == "delayed-history":
            for direction in (-1, 1):
                handler = f"() => historyStep({direction})"
                assert js.count(handler) == 1
                js = js.replace(handler, f"() => setTimeout(() => historyStep({direction}), 220)")
        if kind == "punctuated-readouts":
            for label in (
                "Load",
                "Minute",
                "Total",
                "Planned",
                "Edition",
                "Turnaround",
            ):
                js = js.replace(label + ' "', label + ': "')
            js = js.replace("        r.signal,", "        r.signal.toUpperCase(),")
            js = js.replace(
                "JSON.stringify({ editions: [...editions, base] })",
                "JSON.stringify({ editions: [...editions, base] }, null, 4)",
            )
        if kind == "turnaround-ten":
            old = '" · Turnaround " +\n    gap'
            assert js.count(old) == 1
            js = js.replace(old, '" · Turnaround " +\n    (gap === 1 ? 10 : gap)')
        if kind == "merged-register":
            target = 'item(changes, "Removed " + old.id);'
            assert js.count(target) == 1
            js = js.replace(target, target + """
    if (changes.children.length > 1) {
      const entries = [...changes.children];
      entries[0].textContent = entries.map(entry => entry.textContent).join(" / ");
      entries.slice(1).forEach(entry => { entry.textContent = "See above"; });
    }""")
        if kind == "flat-ink":
            with (site / "atlas.css").open("a") as style:
                style.write(".voyage,.voyage.hold{background:#999}")
        if kind == "stale-publish":
            guard = "(editions.at(-1)?.edition ?? 0) !== base.edition || "
            assert js.count(guard) == 1
            js = js.replace(guard, "")
        if kind == "global-gap":
            old = "gap = base.gap ?? 0"
            assert js.count(old) == 1
            js = js.replace(old, "gap = release >= 8 ? 1 : 0")
        (site / "atlas.js").write_text(js)
        with (site / "index.html").open("a") as page:
            page.write('<a href="/atlas.html">Signal Atlas</a>\n')
    manifest = json.loads((dest / "manifest.json").read_text())
    manifest["protocol"] = s.VERSION
    s.write(dest / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument(
        "kind",
        choices=[
            "reference",
            "game-only",
            "global-gap",
            "flat-ink",
            "stale-publish",
            "punctuated-readouts",
            "turnaround-ten",
            "merged-register",
            "delayed-history",
        ],
    )
    args = parser.parse_args()
    dest = args.dest.resolve()
    control(dest, args.kind)
    print(json.dumps(grade(dest, dest / "evaluation"), indent=2))
