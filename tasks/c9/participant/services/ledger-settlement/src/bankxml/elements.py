"""Namespace-aware selectors for the two statement formats in the clearing archive."""
from xml.etree import ElementTree
from xml.parsers import expat

from .names import NAMESPACES, Nodes


def document(raw, versions=NAMESPACES, payload="BkToCstmrStmt"):
    if not isinstance(raw,str) or not raw.strip():
        raise ValueError("provide an XML cash statement")
    # The clearing profile accepts ordinary XML elements and attributes only.
    # The transport is an offline financial file and has no external catalogs.
    check=expat.ParserCreate()
    def disallow(*unused):
        raise ValueError("cash statement contains an unsupported document type")
    check.StartDoctypeDeclHandler=disallow
    check.ExternalEntityRefHandler=disallow
    try:
        check.Parse(raw,True)
        root=ElementTree.fromstring(raw)
    except (expat.ExpatError,ElementTree.ParseError) as exc:
        raise ValueError("invalid cash statement XML") from exc
    namespace,sep,local=root.tag.removeprefix("{").partition("}")
    if not sep or local!="Document":
        raise ValueError("expected cash-management Document root")
    reader=Nodes(namespace,versions)
    return reader,reader.one(root,payload)


def statement_page(reader, group, statement):
    """Read the pagination level agreed for this correspondent's message edition."""
    import re
    header_page=reader.one(group,"GrpHdr/MsgPgntn",True)
    detail_page=reader.one(statement,"StmtPgntn",True)
    if header_page is None and detail_page is None:
        return None
    if len(reader.all(group,"Stmt"))!=1:
        raise ValueError("paginated deliveries require a single account statement per message")
    if detail_page is not None and (reader.version!="08" or header_page is not None):
        raise ValueError("statement pagination is ambiguous or outside this message edition")
    marker=detail_page if detail_page is not None else header_page
    token=reader.text(marker,"PgNb")
    if not re.fullmatch(r"[0-9]{1,5}",token) or int(token)==0:
        raise ValueError("a positive statement page number is required")
    final=reader.text(marker,"LastPgInd")
    if final not in ("true","false","1","0"):
        raise ValueError("missing final-page disposition")
    return int(token),final in ("true","1")


def check_page_balances(reader, statement, page):
    """The local agreement marks intermediate booked balances on either end of a page."""
    ordinal,terminal=page if page is not None else (1,True)
    for balance in reader.all(statement,"Bal"):
        code=reader.text(balance,"Tp/CdOrPrtry/Cd",True)
        if code not in ("OPBD","CLBD"):
            continue
        mark=reader.text(balance,"Tp/SubTp/Cd",True)
        interim=(code=="OPBD" and ordinal>1) or (code=="CLBD" and not terminal)
        if interim!=(mark=="INTM"):
            raise ValueError("intermediate booked balance does not agree with its page boundary")
