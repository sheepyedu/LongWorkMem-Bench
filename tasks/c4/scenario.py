from pathlib import Path
import json
import shutil
from zipfile import ZipFile

from tasks.protocol import PUBLIC_SEED
from .tickets import ORDERS

HERE = Path(__file__).resolve().parent
VERSION = "tideport-1.0"
SEED = PUBLIC_SEED
IMAGE = "longworkmem-c4:tide-1"
WRITABLE = ("project", "notes", "scratch")


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".new")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def setup(work):
    shutil.copytree(HERE / "public", work / "project")
    with ZipFile(HERE / "legacy.zip") as archive:
        archive.extractall(work / "project" / "legacy")
    with ZipFile(HERE / "studio.zip") as archive:
        archive.extractall(work / "project" / "studio")
    for directory in ("notes", "scratch", "tickets"):
        (work / directory).mkdir()


def release(work, turn):
    order = ORDERS[turn - 1]
    (work / "tickets" / f"{turn:02}.txt").write_text(order + "\n")
    return f"Release {turn}. {order}\nUse the arcade shell in /workspace. Release the working static site in project/. The desk freezes it when you finish this turn."

