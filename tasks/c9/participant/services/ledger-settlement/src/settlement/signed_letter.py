def instrument_bytes(value):
    import json
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()


def unique_members(pairs):
    output={}
    for key,value in pairs:
        if key in output:
            raise ValueError("duplicate member of commercial instrument: "+key)
        output[key]=value
    return output


def letter_original(message):
    """Read the legible enclosure, independently of the covering mail's subject."""
    import json
    from email import policy
    from email.parser import BytesParser
    msg=BytesParser(policy=policy.default).parsebytes(message)
    if msg.is_multipart():raise ValueError("file the plain commercial original")
    text=msg.get_content().replace("\r\n","\n").replace("\r","\n")
    delimiter="\n--- clearing instrument ---\n"
    if delimiter not in text:return None
    _,wire=text.split(delimiter,1)
    envelope=json.loads(wire,object_pairs_hook=unique_members)
    if not isinstance(envelope,dict) or set(envelope)!={"instrument","endorsements"}:
        raise ValueError("missing original or endorsements")
    return envelope


def authenticated_roles(instrument,endorsements,roster):
    from base64 import b64decode
    from platform_runtime.endorsements import verify
    if not isinstance(endorsements,list):
        raise ValueError("endorsements must be a list")
    roles=set()
    for mark in endorsements:
        if not isinstance(mark,dict) or set(mark)!={"office","signature"}:raise ValueError("incomplete endorsement")
        office=mark["office"]
        if type(office) is not str or office not in roster or office in roles:
            raise ValueError("unrecognized or repeated endorsement")
        body=instrument_bytes({"office":office,"instrument":instrument})
        if not isinstance(mark["signature"],str):raise ValueError("invalid endorsement encoding")
        verify(b64decode(roster[office],validate=True),b64decode(mark["signature"],validate=True),body)
        roles.add(office)
    return roles
