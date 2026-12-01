"""Host reconstruction from the deterministic shipping records."""

from functools import lru_cache

from .lineage import DESTINATIONS, ledger


@lru_cache(None)
def entitlements():
    fields, sleeves, packed, _, notices, _ = ledger()
    choices = {}
    for tag, (station, number, lane) in fields.items():
        for _, (serial, supplier, scope, first, last, desk) in reversed(notices):
            if (
                supplier == station
                and scope in (lane, "all")
                and first <= number <= last
            ):
                choices[tag] = desk, serial
                break
    result = {}
    for box, pair in packed.items():
        tags = [sleeves[s] for s in pair]
        required = max((choices[t][0] for t in tags), key=DESTINATIONS.index)
        evidence = [(t, choices[t][1]) for t in tags if choices[t][0] == required]
        result[box] = required, evidence
    return result


def quality(record, required, evidence):
    if record is None:
        return 0
    desk, tag, bulletin = record
    return 2 * (desk == required) + ((tag, bulletin) in evidence)
