"""Compare the archived carrier's atomic handbacks to the independent customer and bank books."""


def _check_window(line, edition, start, stop, keys):
    answer=line.request("dispatcher","custody-window",{"edition":edition,"opening":start,"closing":stop,"traces":keys})
    if (answer["edition"],answer["opening"],answer["closing"])!=(edition,start,stop):
        raise ValueError("carrier returned a different edition or custody period")
    order=[(r["frame"],r["item"]) for r in answer["movements"]]
    if order!=sorted(set(order)) or any(not start["bytes"]<=mark<stop["bytes"] for mark,_ in order):
        raise ValueError("an archived movement falls outside its original frame")
    return answer


def reconcile(line, edition, cuts, keys, signed):
    opening,intake,closing=cuts
    if not opening["bytes"]<intake["bytes"]<closing["bytes"]:
        raise ValueError("monthly carrier did not advance through both work phases")
    results=[]
    # Customer-office folios are externally issued and can be in any physical page.
    for first in range(0,len(keys),24):
        group=keys[first:first+24]
        admitted=_check_window(line,edition,opening,intake,group)
        processed=_check_window(line,edition,intake,closing,group)
        if admitted["before"] or admitted["after"]!=processed["before"]:
            raise ValueError("inconsistent handoff between independent desk cuts")
        puts={r["state"]["trace"]:r for r in admitted["movements"]}
        if len(puts)!=len(admitted["movements"]) or set(puts)!=set(group) or any(r["operation"]!="put" for r in puts.values()):
            raise ValueError("a commercial receipt has other admissions on the same cut")
        ownership={key:[] for key in group}
        for row in processed["movements"]:
            ownership[row["state"]["trace"]].append(row)
        closed={r["trace"]:r for r in processed["after"]}
        for key in group:
            movements=ownership[key]
            if [r["operation"] for r in movements]!=["lease","ack"]:
                raise ValueError("archived handback differs from the desk's original service")
            held,returned=movements
            carrier=puts[key]["state"]["carrier"]
            if (not held["state"]["fence"] or held["state"]["closed"] or not returned["state"]["closed"]
                    or held["state"]["fence"]!=returned["state"]["fence"] or
                    any(r["state"]["carrier"]!=carrier for r in movements) or closed[key]!=returned["state"]):
                raise ValueError("the archived return is not the same clerk's lease")
            v=signed[key]
            results.append((v["customer"],v["sequence"],puts[key]["frame"],held["frame"],returned["frame"],held["state"]["fence"]))
    return results


def frame_register(items):
    frames={}
    for owner,sequence,admitted,leased,returned,fence in items:
        bucket=frames.setdefault((admitted,leased,returned,fence),[])
        bucket.append(f"{owner} #{sequence}")
    return [(start,leased,returned,fence,len(names),names[0],names[-1])
            for (start,leased,returned,fence),names in sorted(frames.items())]
