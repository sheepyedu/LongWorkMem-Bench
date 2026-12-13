from base64 import b64decode
import json
from pathlib import Path


PUBLIC=Path(__file__).resolve().parents[4]/"infra/schemas/issuers.json"


def packed(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def blob(value,length,label):
    if not isinstance(value,str):
        raise ValueError(label+" must be base64 text")
    try:
        result=b64decode(value,validate=True)
    except ValueError as err:
        raise ValueError("invalid "+label) from err
    if len(result)!=length:
        raise ValueError("wrong "+label+" length")
    return result
