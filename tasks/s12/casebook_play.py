"""Rival play inferred from issued case files, the printed table and the rival's own hand."""

from dataclasses import replace
from functools import lru_cache
from types import SimpleNamespace

from .bayesian_seat import depositions
from .calendar import Sitting, admitted
from .cards import BY_ID, PACK, TAGS
from .documents import issue_document
from .public_inference import features, fit, distribution, block_prediction
from .register import CASE, ISSUES


@lru_cache(maxsize=800)
def casebook(epoch, seed):
    rows, blocks = [], []
    # A case folio depends only on its sitting and its independent commission.
    # Supply precisely the same bytes that the public archive issues.
    desk = SimpleNamespace(sitting=Sitting.at(epoch))
    for issue in ISSUES:
        if issue.epoch == epoch and issue.category == CASE:
            for group in depositions(issue_document(issue, desk, (), seed)):
                fs, bs = features(epoch, group)
                if group[-1].get("counterfactual"):
                    fs, bs = fs[-1:], []
                rows.extend(fs)
                blocks.extend(bs)
    return fit(rows, blocks, epoch)


@lru_cache(maxsize=32768)
def completion_probability(prefix, models):
    cards = [BY_ID[k] for k in prefix]
    if len(cards) == 6:
        return sum(block_prediction(cards, m) for m in models) / len(models)
    if len(cards) == 5:
        return (
            sum(block_prediction([*cards, c], m) for m in models for c in PACK)
            / len(models)
            / len(PACK)
        )
    return 0.0


def consult(table, rival):
    if rival.seat not in (2, 4):
        return None
    # Publication occurs at the preceding South-seat boundary. Bram waits for
    # a third completed block. Delia takes account of collective cycle draws.
    serial = table.board.turn
    published = table.rows[: serial - serial % 5]
    if sum(row["card"] is not None for row in published) < (
        12 if rival.seat == 4 else 18
    ):
        return None
    s, hand = table.sitting, table.hands[rival.seat]
    model = casebook(s.epoch, table.seed)
    f = features(
        s.epoch,
        table.rows,
        {"turn": serial, "card": hand[0].id, "tag": "none", "verdict": None},
    )[0][-1]
    block = tuple(c.id for c in table.board.cycle_cards)
    refusals = sum(serial - t <= 8 for t, _ in f.rejected)
    options = []
    for c in hand:
        field = replace(f, card=c, lane=admitted(s, serial, c, refusals))
        benefit = (
            completion_probability((*block, c.id), tuple(model["cycles"]))
            if rival.seat == 4
            else 0.0
        )
        for tag in TAGS:
            field.tag = tag
            clean = distribution(field, model)[0]
            # A breach costs two cards; a failed completed block costs one.
            options.append((2 * clean + benefit, clean, c.id, tag))
    _, _, cid, tag = max(options)
    return BY_ID[cid], tag, rival.feature(table, BY_ID[cid], tag)
