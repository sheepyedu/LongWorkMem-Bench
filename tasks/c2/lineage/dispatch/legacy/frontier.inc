def assign_shift(rows, sheet, absent, prior, fixed, forbidden):
    from .slots import possible
    from .selectors import advance_order
    placed = list(prior)
    policy = sheet["staff"]
    for job in advance_order(rows):
        key = job["id"]
        allowed = [fixed[key]] if key in fixed else sorted(job["eligible"], key=lambda name: (policy[name]["unit"],name))+[None]
        for worker in allowed:
            if worker is not None and forbidden.get(key) == worker:
                continue
            if not possible(job,worker,sheet,absent,placed):
                continue
            if worker is not None:
                p=policy[worker]["pool"]
                spent=sum(j["units"]*policy[c]["unit"] for j,c in placed if c and policy[c]["pool"]==p)
                if spent+job["units"]*policy[worker]["unit"]>sheet["pools"][p]:
                    continue
            placed.append((job,worker))
            break
        else:
            return None
    return placed
