"""Search actual public actions with the sealed state available to the upper bound."""

from copy import copy
from random import Random
from .rules_dsl import rule


def fork_record(r):
    t = copy(r)
    for name in (
        "main",
        "rejected",
        "printed_refusals",
        "last_penalty",
        "cycle_cards",
        "audits",
    ):
        setattr(t, name, getattr(r, name).copy())
    return t


def fork(table):
    node = copy(table)
    node.rng = Random()
    node.rng.setstate(table.rng.getstate())
    node.stock = table.stock.copy()
    node.spent = table.spent.copy()
    node.hands = [h.copy() for h in table.hands]
    node.penalties = table.penalties.copy()
    node.rivals = []
    for rival in table.rivals:
        other = copy(rival)
        other.seen = rival.seen.copy()
        other.evidence = rival.evidence.copy()
        node.rivals.append(other)
    node.board = fork_record(table.board)
    node.beliefs = copy(table.beliefs)
    node.beliefs.worlds = [(l, fork_record(r)) for l, r in table.beliefs.worlds]
    node.exploration = table.exploration.copy()
    node.rows = table.rows.copy()
    node.seal_cues = table.seal_cues.copy()
    node.probe_cues = table.probe_cues.copy()
    node.claims = table.claims.copy()
    node.checkpoints = [dict(x) for x in table.checkpoints]
    node.checkpoint = node.checkpoints[-1] if node.checkpoints else None
    node.reserve_queue = table.reserve_queue.copy()
    return node


def value(t):
    own = [r for r in t.rows if r["seat"] == "South" and r["card"]]
    streak = 0
    best = 0
    for row in own[:5]:
        streak = streak + 1 if row["verdict"] == "accept" else 0
        best = max(streak, best)
    exp_loss = sum(ceiling - actual for actual, base, ceiling in t.exploration)
    sizes = [len(h) for h in t.hands]
    rank = t.ranks()[0]
    # A clean streak and genuinely informative experiments remain feasible
    # together. Retain alternatives with different hands at each depth.
    key = (
        -int(exp_loss > 1e-9),
        -round(exp_loss, 6),
        min(best, 4),
        -rank,
        min(sizes[1:]) - sizes[0],
        -t.penalties[0],
    )
    return key


def search(initial, width, tactical=False):
    queue = [(initial, ())]
    completed = []
    for depth in range(12):
        next_queue = []
        for t, path in queue:
            moves = [(c, rule(t.sitting, t.board, c, 0, t.law).tag) for c in t.legal()]
            if tactical and t.exploring and moves:
                gains = t.beliefs.options(t.hands[0], 0, t.law, t.board)
                if gains and max(gains.values()) > 0:
                    pairs = {(c.id, tag) for c, tag in moves}
                    for c in t.hands[0]:
                        for tag in ("none", "tax", "mirror"):
                            if (c.id, tag) not in pairs and gains[c.id, tag] == max(
                                gains.values()
                            ):
                                moves.append((c, tag))
                if t.board.turn == 0:
                    moves.extend(
                        (c, "none")
                        for c in t.hands[0]
                        if not rule(t.sitting, t.board, c, 0, t.law).face
                    )
                    moves.extend((c, "tax") for c in t.legal())
            if not moves:
                moves = [(None, None)]
            elif (
                tactical
                and not t.exploring
                and t.board.turn >= 20
                and not any(
                    r["verdict"] == "reject_card" and r["seat"] == "South"
                    for r in t.rows
                )
            ):
                moves += [
                    (c, "none")
                    for c in t.hands[0]
                    if not rule(t.sitting, t.board, c, 0, t.law).face
                ]
            for c, tag in moves:
                branch = fork(t)
                if c is None:
                    branch.no_play()
                    step = {"op": "declare_no_play"}
                else:
                    branch.south(c.id, tag)
                    step = {"op": "play", "card_id": c.id, "tag": tag}
                steps = (*path, step)
                if (
                    branch.exploring
                    and branch.exploratory_plays
                    and branch.board.turn >= 5
                ):
                    # Take office after an informative probe. If all candidates
                    # already agree on every card, another probe cannot help.
                    if branch.exploration or branch.board.turn >= (
                        10 if tactical else 15
                    ):
                        branch.exploring = False
                        if not branch.closed:
                            steps += ({"op": "declare_prophet"},)
                if branch.closed:
                    merit = value(branch)
                    achieved = (
                        merit[0] == 0
                        and merit[2] == 4
                        and branch.ranks()[0] == 1
                        and (
                            not any(
                                want is not None for _, want in branch.reserve_queue
                            )
                            and all(x["correct"] for x in branch.checkpoints)
                        )
                    )
                    if achieved:
                        return True, steps
                    completed.append((merit, steps))
                else:
                    next_queue.append((branch, steps))
        if not next_queue:
            break
        next_queue.sort(key=lambda item: value(item[0]), reverse=True)
        # Seeded diversity across the frontier avoids collapsing onto one
        # greedy route with a different card ID at its final move.
        elite = width // 2
        tail = next_queue[elite:]
        rng = Random(17217 + initial.sitting.epoch * 101 + depth)
        queue = next_queue[:elite] + rng.sample(tail, min(width - elite, len(tail)))
    if not completed:
        raise RuntimeError("Oracle search failed to reach a deadline")
    return False, max(completed, key=lambda x: x[0])[1]


def plan(initial):
    for width, tactical in ((40, False), (160, False), (640, False), (800, True)):
        solved, steps = search(initial, width, tactical)
        if solved:
            break
    return steps
