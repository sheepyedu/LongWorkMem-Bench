from datetime import datetime
import re
from urllib.parse import unquote_to_bytes


def amount(raw, signed=False):
    pattern = r"[+-]?[0-9]{1,18}" if signed else r"[0-9]{1,18}"
    if not re.fullmatch(pattern, raw):
        raise ValueError("invalid integer in cash control record")
    return int(raw)


def identifier(raw):
    if not raw or len(raw) > 256 or re.search(r"%(?![0-9a-fA-F]{2})", raw):
        raise ValueError("invalid bank identifier")
    try:
        result = unquote_to_bytes(raw).decode("utf-8")
    except UnicodeError as err:
        raise ValueError("invalid bank identifier characters") from err
    if any(ord(c)<32 or ord(c)==127 for c in result):
        raise ValueError("bank identifier contains control characters")
    return result


def calendar(raw, century):
    if not re.fullmatch(r"[0-9]{6}",raw):
        raise ValueError("invalid activity date")
    return datetime.strptime(str(century)+raw,"%Y%m%d").date().isoformat()


def clock(raw):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3])[0-5][0-9]",raw):
        raise ValueError("invalid file time")
    return raw
