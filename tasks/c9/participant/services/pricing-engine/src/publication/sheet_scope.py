from hashlib import sha256
import re
from .terms import pack, text


def seal(value):
    return sha256(pack(value).encode()).hexdigest()


def digest_field(value):
    if not isinstance(value,str) or re.fullmatch('[0-9a-f]{64}',value) is None:
        raise ValueError("an issued sheet seal is required")
    return value


def scope(data):
    band = text(data["band"],"customer band")
    currency = text(data["currency"],"counter currency")
    if re.fullmatch('[A-Z]{3}',currency) is None:
        raise ValueError("use the registered three-letter counter currency")
    return band,currency


def scopes(values):
    if not isinstance(values,list) or not 1<=len(values)<=64:
        raise ValueError("a desk covers between one and 64 band and currency pairs")
    selected=sorted(scope(v) for v in values)
    if len(selected)!=len(set(selected)):
        raise ValueError("repeated subscription on a desk cover")
    return selected
