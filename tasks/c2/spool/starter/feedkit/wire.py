import json
from dataclasses import dataclass
from functools import singledispatch
from itertools import groupby
from operator import attrgetter


@dataclass(frozen=True)
class Envelope:
    lane: str
    epoch: int
    seq: int
    bundle: str
    rev: int
    slot: str
    value: dict

    def record(self):
        return dict(bundle=self.bundle, rev=self.rev, slot=self.slot, value=self.value)

    def identity(self):
        return self.lane, self.epoch, self.seq


def make(lane, epoch, seq, record):
    return Envelope(lane, epoch, seq, record["bundle"], record["rev"],
                    record["slot"], record["value"])


@singledispatch
def decode(raw):
    raise ValueError("unsupported carrier format")


@decode.register(dict)
def modern(raw):
    lane, epoch = raw["stream"]
    return make(lane, epoch, raw["offset"], raw["record"])


@decode.register(list)
def classic(raw):
    lane, epoch, offset, record = raw
    return make(lane, epoch, offset, record)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def batches(path):
    with open(path, encoding="utf8") as handle:
        yield from map(decode, json.load(handle))


def segments(events):
    by_lane = attrgetter("lane")
    for lane, group in groupby(events, by_lane):
        latest = {}
        for event in group:
            latest.setdefault(event.seq, event)
        yield lane, latest.values()
