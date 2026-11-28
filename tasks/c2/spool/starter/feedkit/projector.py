import sqlite3
from contextlib import closing
import clearing_store


class Waiting(Exception):
    pass


class Projector:
    def __init__(self, inbox, path):
        self.inbox = inbox
        self.path = path

    def walk(self, pair, seen):
        if pair in seen or self.inbox.done(pair):
            return
        seen.add(pair)
        slots = self.inbox.slots(*pair)
        seal = slots.get("seal")
        if seal is None:
            raise Waiting()
        for link in seal["requires"]:
            yield from self.walk(tuple(link), seen)
        for key in seal["slots"]:
            if key not in slots:
                raise Waiting()
            yield slots[key]

    def apply(self, pair):
        seen = set()
        try:
            with closing(sqlite3.connect(self.path)) as db:
                for sheet in self.walk(pair,seen):
                    clearing_store.post(db,sheet)
        except Waiting:
            return "pending"
        self.inbox.mark(seen)
        return "applied"
