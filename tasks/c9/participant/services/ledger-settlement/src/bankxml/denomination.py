import re


def cash(node, currency):
    if node.attrib.get("Ccy")!=currency:
        raise ValueError("entry currency differs from clearing-account currency")
    if len(node) or node.text is None:
        raise ValueError("empty XML money amount")
    return minor_text(node.text)


def minor_text(text):
    value=text.strip()
    match=re.fullmatch(r"([0-9]{1,16})(?:\.([0-9]{1,5}))?",value)
    if not match:
        raise ValueError("cash amount is not a bounded unsigned decimal")
    whole,fraction=match.groups()
    fraction=fraction or ""
    if any(c!="0" for c in fraction[2:]):
        raise ValueError("amount cannot be represented in clearing cents")
    return int(whole)*100+int((fraction+"00")[:2])


def direction(code):
    if code=="CRDT":return 1
    if code=="DBIT":return -1
    raise ValueError("unknown credit/debit indicator")
