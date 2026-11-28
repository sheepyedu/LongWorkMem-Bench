def permits(grant,request,line):
    return grant and grant["delegate"]==request["delegate"] and line["series"]==grant["series"] and grant["lo"]<=line["rid"]<=grant["hi"] and line["field"] in grant["fields"]
