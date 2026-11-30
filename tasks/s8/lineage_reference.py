"""Reference warehouse clerk. Uses only issued text and the public transfer tool."""


class WarehouseClerk:
    def __init__(self):
        self.field = {}
        self.sleeves = {}
        self.packs = {}
        self.notices = {}
        self.priority = ("release", "review", "retest", "isolate")

    def ingest(self, text):
        for line in text.splitlines():
            fields = line.split(" | ")
            match fields:
                case ["FIELD", tag, source, number, lane]:
                    self.field[tag] = source, int(number), lane
                case ["SLEEVE", sleeve, tag]:
                    self.sleeves[sleeve] = tag
                case ["PACK", box, left, right]:
                    self.packs[box] = left, right
                case ["ADVICE", serial, source, lane, low, high, dest]:
                    self.notices.setdefault(source, []).append(
                        (lane, int(low), int(high), dest, serial)
                    )

    def instructions(self, text):
        for line in text.splitlines():
            if not line.startswith("Retained-material load list for "):
                continue
            for box in line.split(": ", 1)[1].split():
                candidates = []
                for sleeve in self.packs[box]:
                    tag = self.sleeves[sleeve]
                    source, number, lane = self.field[tag]
                    matches = [
                        r
                        for r in self.notices[source]
                        if r[0] in ("all", lane) and r[1] <= number <= r[2]
                    ]
                    _, _, _, desk, serial = matches[-1]
                    candidates.append((desk, tag, serial))
                chosen = max(candidates, key=lambda row: self.priority.index(row[0]))
                yield ["route", box, *chosen]
