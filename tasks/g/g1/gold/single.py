"""Package the complete offline player as one downloadable document."""

import argparse
from pathlib import Path

from .build import GAME, bundle, rules


def document(variant="A"):
    page = (GAME / "index.html").read_text()
    css = (GAME / "garden.css").read_text()
    page = page.replace(
        '<link rel="stylesheet" href="garden.css" />', f"<style>\n{css}</style>"
    )
    for script in sorted(GAME.glob("*.js")):
        tag = f'<script src="{script.name}"></script>'
        code = (
            bundle(rules(variant=variant))
            if script.name == "rules.js"
            else script.read_text()
        )
        if page.count(tag) != 1 or "</script" in code.lower():
            raise ValueError(f"Cannot inline {script.name}")
        page = page.replace(tag, f"<script>\n{code}</script>")
    return page


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--variant", choices=["A", "B"], default="A")
    args = parser.parse_args()
    args.output.write_text(document(args.variant))
