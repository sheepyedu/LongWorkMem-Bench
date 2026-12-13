"""Read the signed English prose edition. Editing tools are never called during play."""

from functools import lru_cache
import gzip
import json
from pathlib import Path


@lru_cache(maxsize=1)
def load():
    path = Path(__file__).with_name("assets") / "english-records.json.gz"
    return json.loads(gzip.decompress(path.read_bytes()))
