def instant(value):
    if type(value) is not int or not 0<=value<=2**62:
        raise ValueError("invalid plant office filing instant")
    return value


def identifier(value,label):
    if not isinstance(value,str) or not 1<=len(value)<=192 or any(ord(c)<32 for c in value):
        raise ValueError("invalid "+label)
    return value


def checked_page(data):
    offset=data.get("after",0)
    limit=data.get("limit",64)
    if type(offset) is not int or not 0<=offset<=2**63-1 or type(limit) is not int or not 1<=limit<=256:
        raise ValueError("invalid plant receipt cursor")
    return offset,limit
