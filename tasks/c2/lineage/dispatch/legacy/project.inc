def seating(tag,book,sheet,fixed,banned):
    from .frontier import assign_shift
    early=assign_shift(book["advance"],sheet,(),[],fixed.get("",{}),{})
    if early is None:return None
    later={}
    for window,rows in book["after"].items():
        r=assign_shift(rows,sheet,sheet["relief"][window],early,fixed.get(window,{}),banned.get(window,{}))
        if r is None:return None
        later[window]={j["id"]:c for j,c in r[len(early):]}
    return {"id":tag,"advance":{j["id"]:c for j,c in early},"after":later}
