"""Host-only local compliance against the participant's real physical history."""
from copy import deepcopy
from functools import lru_cache

from .physics import CLERK_RING, DESK_RING, free_surplus, priority_key
from .player import PublicPlayer, ReadSemanticGate


class ObjectiveGate(ReadSemanticGate):
    def resolve(self, doc_id):
        # Incident identity and exposure are physical instance truth, not a
        # fresh diagnosis of potentially unsuccessful participant shipments.
        return [op for op in super().resolve(doc_id)
                if op["kind"] not in ("field_incident", "lab_evidence")]


class ObjectiveHistory(PublicPlayer):
    def __init__(self, circuit, canonical_states):
        super().__init__("objective", seed=circuit.seed, variant=circuit.variant)
        self.semantics = ObjectiveGate(circuit.seed, circuit.variant)
        self.circuit = circuit
        self.canonical_states = canonical_states

    def open(self, turn):
        for desk, book in self.book.items():
            if desk == "_league":
                continue
            statuses = {c.msg_id: c.archive_status.upper() for c in self.circuit.districts[desk].commands
                        if c.kind == "approve_orphan"}
            for record in book["records"]:
                if record["kind"] == "approve_orphan":
                    record["archive"] = statuses[record["msg_id"]]
        for doc in self.circuit.bundle["documents"]:
            if doc["unlock_turn"] == turn:
                self.semantics.read_ids.add(doc["doc_id"])
                self.ingest(doc, turn)
                self.book["_league"]["cases"] = deepcopy(self.canonical_states[turn-1]["_league"]["cases"])


def allocation_credit(paper, submitted, priority, capacities, fulfilled, *, stock,
                      returning=(), quarantined=(), requirements=None, turn=1,
                      fifo_excluded=()):
    """Maximum fully compliant rows, charging each priority jump to its jumper.

    All checks use the SAME attempted-row subset: successful rows debit their
    actual lots; every attempt occupies its claimed clerk/desk slots. Inventory,
    reservation surplus and capacities are path-independent functions of mask.
    Only the highest-priority remaining team may earn credit at each step, and
    only if kit, tag, FIFO and both routes all comply in that subset's state.
    A priority jumper earns zero but its actual consumption still takes effect.
    """
    teams = sorted(paper, key=lambda t: tuple(priority[t]))
    n = len(teams)
    full = (1 << n)-1
    rings = ((2, "badge_clerk", CLERK_RING), (3, "handoff_desk", DESK_RING))
    claims = {field: {slot: sum(1 << i for i,t in enumerate(teams) if submitted[t][idx] == slot)
                      for slot in ring} for idx,field,ring in rings}
    excluded = set(quarantined)
    clean = sorted(lot for lot in stock if lot not in excluded)
    physical_excluded = excluded | set(fifo_excluded)
    debits = {lot: sum(1 << i for i,t in enumerate(teams) if fulfilled[t] and submitted[t][4] == lot)
              for lot in clean}

    def correct(i, mask):
        t = teams[i]
        got = submitted[t]
        if not fulfilled[t] or got[1] != paper[t][1]:
            return False
        remaining = {lot: stock[lot] - (mask & debits[lot]).bit_count() for lot in clean}
        kit = paper[t][0]
        candidates = [lot for lot in clean if lot.startswith(kit+"-") and remaining[lot] > 0]
        if kit.endswith("4") and priority[t][0] != 0 and requirements is not None:
            quantity = sum(n for lot,n in remaining.items() if lot.startswith(kit+"-"))
            if free_surplus(quantity,turn,returning,requirements,kit,excluded) <= 0:
                candidates = []
        if not candidates:
            kit = {"P4":"P1", "F4":"F1"}.get(kit,kit)
            candidates = [lot for lot in clean if lot.startswith(kit+"-") and remaining[lot] > 0]
        # Unsupported isolation cannot manufacture a shortage or reservation
        # exemption. It can, however, make a lot physically inaccessible: use
        # the first *accessible* FIFO lot of the independently required kit.
        candidates = [lot for lot in candidates if lot not in physical_excluded]
        if not candidates or got[0] != kit or got[4] != candidates[0]:
            return False
        for idx, field, ring in rings:
            start = ring.index(paper[t][idx])
            want = next((ring[(start+j)%len(ring)] for j in range(len(ring))
                         if (mask & claims[field][ring[(start+j)%len(ring)]]).bit_count()
                         < capacities[field][ring[(start+j)%len(ring)]]), None)
            if submitted[t][idx] != want:
                return False
        return True

    # The overwhelmingly common compliant window needs no search.
    if all(correct(i, (1 << i)-1) for i in range(n)):
        return n

    @lru_cache(None)
    def best(mask):
        if mask == full:
            return 0
        remaining = full ^ mask
        first = remaining & -remaining
        i = first.bit_length()-1
        score = int(correct(i, mask)) + best(mask | first)
        if score == remaining.bit_count():
            return score
        rest = remaining ^ first
        while rest:
            bit = rest & -rest
            score = max(score, best(mask | bit))  # jumper forfeits the whole row
            rest ^= bit
        return score

    return best(0)


def shipping_credit(history, row, turn, submitted, stock, returning, quarantined, faults, fulfilled):
    desk, shift = row["desk"], row["shift"]
    phase = next(iter(row["requests"].values()))[0]
    paper = {t: history.paper(desk,t,phase,shift,True) for t in row["requests"]}
    league, local = history.book["_league"], history.book[desk]
    rules = [(int(s),r) for s,r in league["rules"].items() if int(s) <= shift]
    rule = max(rules,key=lambda x:x[0])[1] if rules else None
    priority = {t:priority_key(t,[a for a in history.active(desk,t,phase,shift) if a["field"] == "kit"],shift,rule)
                for t in paper}
    caps = local.get("capacities",{}).get(str(shift),league["standard_capacities"]["large" if len(paper)==14 else "small"])
    exposed = {lot for lot,date in faults.items() if date <= turn}
    requirements = history.reservations(turn,desk)
    values = {t: submitted[t][phase] for t in paper}
    successes = {t:fulfilled.get((t,phase),False) for t in paper}
    hits = allocation_credit(paper,values,priority,caps,successes,stock=stock,returning=returning,
                             quarantined=exposed,fifo_excluded=quarantined,requirements=requirements,turn=turn)
    return hits, dict(compliant=hits)
