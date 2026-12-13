"""Prepare document-specific source packets from the dated office ledgers."""

from collections import defaultdict
from functools import lru_cache
from itertools import islice
from random import Random
from .archive import history, stable_seed
from .dossier import plan, sizes_by_exhibit
from .materials import signal_classes
from .world import TICKETS


@lru_cache(maxsize=1)
def archives():
    docs = plan()
    sizes = sizes_by_exhibit(docs)
    signals = signal_classes(docs)
    index = defaultdict(list)
    for e in docs:
        if e.suffix not in ("csv", "xlsx"):
            continue
        # Every cited row is in the public file: leave ample room for its header,
        # opening registers, exception advice and handover template rows.
        n = sizes[e.label] - (30 if e.suffix == "xlsx" else 10)
        for record in islice(history(e, signals[e.label]), max(0, n)):
            index[e.window].append((e.label, record))
    return index


def dossier_sources(e, n, signal):
    population = archives()[e.window]
    rng = Random(stable_seed(e.label))
    ticket = next((t for t in TICKETS if t.key == e.label), None)
    # Group source records as an actual desk would: one family for a complaint,
    # one signed remit or carrier for a workpaper. Neither a sealed record nor
    # a scored allocation is an input to the correspondence writer.
    if ticket:
        same = [
            entry for entry in population if entry[1].mark == f"SKU-{ticket.order.code}"
        ]
        if same:
            population = same
    else:
        pool = [
            entry
            for entry in population
            if (
                entry[1].principal
                in (
                    "Kestrel",
                    "Loire",
                    "Mistral",
                    "Nacre",
                    "Oriole",
                    "Plover",
                    "Quartz",
                    "Rhone",
                )
            )
            == (signal == "stable")
        ]
        if pool:
            population = pool
        _, pivot = rng.choice(population)
        field = rng.choice(("buyer", "carrier", "principal", "destination", "station"))
        same = [
            entry
            for entry in population
            if getattr(entry[1], field) == getattr(pivot, field)
        ]
        if len(same) >= n:
            population = same
    return rng.sample(population, min(n, len(population)))
