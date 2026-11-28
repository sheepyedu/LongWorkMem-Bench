import json
from pathlib import Path
from dateutil.parser import isoparse

FIELDS=("channel","clock","shift","status")
def instant(s):return isoparse(s)
def read(path):return json.loads(Path(path).read_bytes())
def encode(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def save(path,obj):
    p=Path(path);p.parent.mkdir(exist_ok=True,parents=True);p.write_text(encode(obj))
