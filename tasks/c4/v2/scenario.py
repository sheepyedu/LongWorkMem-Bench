from pathlib import Path
import shutil

from .. import scenario as original
from .tickets import ORDERS

HERE = Path(__file__).resolve().parent
VERSION = "tideport-2.0"
IMAGE, SEED, WRITABLE, write = (
    original.IMAGE,
    original.SEED,
    original.WRITABLE,
    original.write,
)


def setup(work):
    original.setup(work)
    project = work / "project"
    shutil.copytree(HERE / "port", project / "port")
    shutil.copyfile(HERE / "DISPATCH.md", project / "DISPATCH.md")


def release(work, turn):
    order = ORDERS[turn - 1]
    (work / "tickets" / f"{turn:02}.txt").write_text(order + "\n")
    return f"Release {turn}. {order}\nUse the arcade shell in /workspace. Ship the static site in project/. This turn freezes at handoff."
