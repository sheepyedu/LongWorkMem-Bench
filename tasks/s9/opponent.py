"""Three arcade opponents. Their route choices use contact observations and past board colors."""

from collections import Counter
from .board import PIECES, PROTECTED
from .engine import BLUE, RED


def aim(board, token, tile, duty="move"):
    if token and token.hp and token.at != tile and token.dest != tile:
        board.send(token, tile, duty)


def opponent_contact(board, region):
    heard = [u for u in board.living(BLUE) if u.at in region and board.see(u, RED)]
    return Counter(u.kind for u in heard if u.mobile)


def factory(board, lane):
    return next((u for u in board.living(RED, "Factory") if u.label == lane + " press"), None)


def enroll(board, lane, kind, label):
    return board.enqueue(RED, kind, factory(board, lane), label)


def korr(board):
    t, w = board.tick, board.window
    workers = [u for u in board.living(RED, "Harvester") if u.label == "socket tender"]
    worker = min(
        workers, key=lambda u: len(board.layout.path(u.at, board.proxy_site, t)) or 99, default=None
    )
    depleted = board.stock["C8"][0] * 5 <= board.layout.mine("C8")[0] * 2
    if worker and depleted and not board.proxy_id:
        if board.scans.get(board.layout.proxy, -99) >= t - 6 and worker.at != board.layout.proxy:
            board.proxy_site = board.layout.reserve_proxy
        aim(board, worker, board.proxy_site)
        if worker.at == board.proxy_site:
            proxy = board.build(worker, "Satellite", "satellite press")
            if proxy:
                board.proxy_id = proxy.id
    if board.proxy_id and t % 6 == 0:
        board.enqueue(
            RED,
            "Wraith" if board.proxy_count % 2 == 0 else "Siege",
            board.tokens[board.proxy_id],
            "satellite stream",
        )
    if w >= 12:
        for u in board.living(RED):
            if u.label == "satellite stream":
                aim(board, u, board.layout.veil)
    if w == 11:
        for u in board.living(RED, "Scout"):
            if u.label == "N reader":
                aim(board, u, "N4")
    if t == 12:
        board.develop(RED, "Overdrive")
    if t == 29:
        board.develop(RED, "Thermal Cloak")
    board.red_modes["Korr"] = "cast" if board.proxy_id else "transfer" if depleted else "ledger"


def vance(board):
    t, w = board.tick, board.window
    if t in (5, 17):
        enroll(board, "C", "Striker", "roller show")
    if t in (9, 21):
        enroll(board, "C", "Trooper", "roller show")
    if t == 23:
        board.develop(RED, "Signal Spoofing")
    if t == 30:
        board.develop(RED, "AP-Shells")
    if t == 36:
        board.develop(RED, "Siege Stabilizers")
    if 8 <= w <= 15 and t % 6 == 0:
        enroll(board, "C", "Siege", "center switch")
    for u in board.living(RED):
        if u.label == "roller show":
            aim(board, u, "C5" if t % 12 < 8 else "C6")
        elif u.label == "center switch" and 12 <= w <= 15:
            aim(board, u, board.layout.center)
        elif u.label == "center oscillators" and 11 <= w <= 15:
            aim(board, u, board.layout.center)
    if w >= 22 and "emitter" not in board.milestones:
        # The civic commission offers a single prepaid placement to the rival press.
        # This protected courier slot cannot exchange energy with board pieces.
        from .board import STRUCTURES

        if board.civic_bonds[RED]:
            board.civic_bonds[RED] = False
            e = board.make(RED, "Emitter", PROTECTED, 1, "registered interference")
            board.milestones["emitter"] = e.id
            board.record(
                "build",
                side=RED,
                kind="Emitter",
                at=PROTECTED,
                id=e.id,
                alloy=STRUCTURES["Emitter"][0],
                flux=STRUCTURES["Emitter"][1],
            )
    board.red_modes["Vance"] = "oscillators" if w >= 8 else "rollers"


def sera(board):
    t, w = board.tick, board.window
    if t % 4 == 1:
        sightings = opponent_contact(board, {"X4", "X5", "S3", "S4", "S5", "S6", "C5"})
        memory = board.intel.setdefault("Sera", [])
        memory.append(dict(sightings))
        del memory[:-6]
        totals = sum((Counter(x) for x in memory), Counter())
        dominant = totals.most_common(1)
        if dominant and len(memory) >= 4 and dominant[0][1] > 0.45 * sum(totals.values()):
            lead = dominant[0][0]
            counter = max(PIECES, key=lambda k: PIECES[k].strong.get(lead, PIECES[k].weak.get(lead, 1)))
            if w % 2 == 0:
                enroll(board, "S", counter, "reed response")
    if len(board.history) >= 15 and 7 <= w < 18:
        recent = list(board.history)[-15:]
        shared = {k for k in PIECES if all(x["mix"][k] > 0.45 * sum(x["mix"].values()) for x in recent)}
        if shared:
            lead = sorted(shared)[0]
            contacts = [u for u in board.living(BLUE, lead) if board.see(u, RED)]
            if contacts:
                target = max(contacts, key=lambda u: u.hp).at
                counter = max(PIECES, key=lambda k: PIECES[k].strong.get(lead, PIECES[k].weak.get(lead, 1)))
                if t % 6 == 0:
                    enroll(board, "S", counter, "reed response")
                for u in board.living(RED):
                    if u.label == "reed response":
                        aim(board, u, target)
    if t in (29, 38):
        enroll(board, "S", "Striker", "glass shuttle")
    if 12 <= w <= 16:
        guards = {
            p: sum(u.count for u in board.living(BLUE, at=p) if u.mobile and board.see(u, RED))
            for p in ("S3", "S4", "X4")
        }
        weak = min(guards, key=guards.get)
        for u in board.living(RED):
            if u.label in ("glass shuttle", "reed wheels"):
                aim(board, u, weak)
    if t == 65:
        # Colors are public on contacted sockets; these impressions survive the six-window roll.
        paths = sum((x["path"] for x in board.history), Counter())
        route = max(("X4", "X5", "S4", "S5"), key=lambda n: paths[n])
        board.milestones["habit_tile"] = route
    if 18 <= w <= 19:
        for u in board.living(RED):
            if u.label == "reed response":
                aim(board, u, board.milestones["habit_tile"])
    board.red_modes["Sera"] = "mirror" if w >= 18 else "glass" if w >= 12 else "sample"


def program(board):
    from .board import LURE_WINDOWS

    for i, ((a, b), site) in enumerate(zip(LURE_WINDOWS, board.layout.lures)):
        if board.tick == (a - 1) * 4 + 1:
            token = board.place_mirror(RED, site)
            if token:
                board.milestones[f"mirror-{i}"] = token.id
    korr(board)
    vance(board)
    sera(board)
    if board.tick == 1:
        aim(board, next(u for u in board.living(RED, "Scout") if u.label == "C reader"), "C4")
    if board.window == 12:
        for u in board.living(RED, "Wraith"):
            if u.label == "veil":
                aim(board, u, board.layout.veil)
    if board.tick in (60, 70, 80):
        enroll(board, "N", "Trooper", "closing file")
    if board.window >= 22:
        for u in board.living(RED):
            if u.label in ("closing file", "roller show", "C pawns"):
                aim(board, u, "C1", "attack_move")
