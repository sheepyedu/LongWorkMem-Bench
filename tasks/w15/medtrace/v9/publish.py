"""Assemble a self-contained report, using only the redacted publication folder."""

from pathlib import Path
import sys
from ..common import encode, read_json
from .analysis import summary
from .worlds import trials, receipt, present


def build(dest):
    blocks = {
        name: read_json(dest / f"{name}.json")
        for name in ("trials", "summary", "necessity", "paths", "carry", "subsets")
    }
    assert blocks["summary"] == summary(dest)
    blocks["boards"] = [
        "\n\n".join(
            [
                *(receipt(c["card"], x["booked"]) for x in c["worlds"]),
                present(c["card"]),
            ]
        )
        for c in trials()
    ]
    root = Path(__file__).parent
    for name in ("finding", "peer", "verdict"):
        blocks[name] = (root / f"{name}.html.in").read_text()
    (dest / "report.html").write_text(
        (root / "report.html.in")
        .read_text()
        .replace("__PAYLOAD__", encode(blocks).decode().replace("<", "\\u003c"))
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
