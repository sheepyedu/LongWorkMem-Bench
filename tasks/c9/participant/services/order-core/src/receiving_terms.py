def _office_word(value, field, *, optional=False):
    if optional and value is None:
        return ""
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > 128:
        raise ValueError("invalid "+field)
    return value


def _office_terms(data):
    office=_office_word(data["office"],"receiving office")
    visit=_office_word(data["visit"],"visit receipt")
    previous=_office_word(data.get("previous"),"previous visit",optional=True)
    now,limit,ttl=data["now"],data["limit"],data.get("ttl",60)
    if visit==previous or type(now) is not int or type(limit) is not int or type(ttl) is not int:
        raise ValueError("invalid office visit")
    if not 0<=limit<=1024 or not 1<=ttl<=3600 or not 0<=now<=2**63-1-ttl:
        raise ValueError("invalid shift size or clock")
    return {"office":office,"visit":visit,"previous":previous,"now":now,"limit":limit,"ttl":ttl}
