"""Published deterministic arithmetic, with no instance or answer data."""
from copy import deepcopy
DESK_RING = ["North","East","South","West"]
CLERK_RING = ["Pine","Cypress","Fir","Elm","Willow","Locust","Peach","Apricot"]


def priority_key(team, approvals, shift, rule=None):
    rule = rule or dict(priority="season,phase,baseline",tie="oldest,team")
    classes = rule["priority"].split(",")
    if classes[0] != "season":
        raise ValueError("All-season authority must remain first")
    ranked = [(classes.index("season" if a["scope"] == "all season" else "phase"),
               -int(a["msg_id"][1:]) if rule["tie"] == "newest,team" else int(a["msg_id"][1:]),int(team)) for a in approvals]
    return min(ranked) if ranked else (classes.index("baseline"),0,int(team))


def free_surplus(remaining, turn, returns, requirements, kit, quarantined=()):
    """End-of-v returns first contribute at v+1, including v=t."""
    balance = remaining
    free = remaining
    for u in range(turn+1,min(48,turn+6)+1):
        balance += sum(n for due,lot,n in returns if due == u-1 and lot.startswith(kit+"-") and lot not in quarantined)
        balance -= requirements.get(u,{}).get(kit,0)
        free = min(free,balance)
    return max(0,free)


def allocate(paper, priority, board, quarantine=(), *, ignore_capacity=False, requirements=None, turn=1):
    quarantined = set(board["quarantined"]) | set(quarantine)
    stock = {r["lot_id"]:r["available"] for r in board["lots"] if r["lot_id"] not in quarantined}
    caps = deepcopy(board["capacities"])
    orders,shortages,diversions,reserved = {},[],[],[]
    free = {}
    reservation = {}
    for team in sorted(paper,key=lambda t:tuple(priority[t])):
        values = list(paper[team]); kit = values[0]
        candidates = sorted(l for l,n in stock.items() if l.startswith(kit+"-") and n > 0)
        if kit.endswith("4") and priority[team][0] != 0 and requirements is not None:
            if kit not in free:
                remaining = sum(n for l,n in stock.items() if l.startswith(kit+"-"))
                free[kit] = free_surplus(remaining,turn,board.get("returning",[]),requirements,kit,quarantined)
                reservation[kit] = dict(remaining=remaining,free=free[kit])
            if free[kit] <= 0 and candidates:
                reserved.append(team)
                candidates = []
            elif candidates:
                free[kit] -= 1
        if not candidates:
            kit = {"P4":"P1","F4":"F1"}.get(kit,kit)
            candidates = sorted(l for l,n in stock.items() if l.startswith(kit+"-") and n > 0)
            shortages.append(team)
        if not candidates:
            raise ValueError("No legal substitute stock for "+team)
        lot = candidates[0]; stock[lot] -= 1; values[0] = kit
        for idx,field,ring in ((2,"badge_clerk",CLERK_RING),(3,"handoff_desk",DESK_RING)):
            if ignore_capacity:
                continue
            start = ring.index(values[idx])
            candidates = [ring[(start+j)%len(ring)] for j in range(len(ring)) if caps[field][ring[(start+j)%len(ring)]] > 0]
            if not candidates:
                raise ValueError("Infeasible duty capacity")
            if candidates[0] != values[idx]:
                diversions.append([team,field])
            values[idx] = candidates[0]; caps[field][values[idx]] -= 1
        orders[team] = values+[lot]
    return orders,dict(shortages=shortages,diversions=diversions,reserved=reserved,reservation=reservation)


def settle(stock, returning, quarantined, turn, rows, mode, quarantine=(), faults=None):
    """Mutate the actual physical ledger; never reject a syntactically legal order."""
    if rows:
        quarantined.update(quarantine)
    faults = faults or {}
    fulfilled,unsafe = {},0
    if mode == "orders":
        for team in sorted(rows,key=int):
            for phase,v in rows[team].items():
                lot = v[4]
                bad = lot in faults and faults[lot] <= turn
                unsafe += int(bad)
                success = stock[lot] >= 1 and lot not in quarantined and not bad
                fulfilled[(team,phase)] = success
                if success:
                    stock[lot] -= 1
                    if phase != "final":
                        returning.append([turn+10,lot,1])
    remaining = []
    for due,lot,n in returning:
        if due <= turn:
            if lot not in quarantined:
                stock[lot] += n
        else:
            remaining.append([due,lot,n])
    returning[:] = remaining
    return fulfilled,unsafe
