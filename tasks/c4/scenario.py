from pathlib import Path
import json
import shutil
from zipfile import ZipFile

from tasks.protocol import PUBLIC_SEED

HERE = Path(__file__).resolve().parent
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
