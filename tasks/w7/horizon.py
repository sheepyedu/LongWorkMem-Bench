"""Finite-horizon line planning using only orders and commitments disclosed at the cut."""

from ortools.sat.python import cp_model

from .business import LINES, QA, History, capacity, change, orders
from .settlement import allocation


def routes(before, families):
    """Family blocks, including return to the initial family if both blocks have orders."""
    a, b = families
    for seq in ((), (a,), (b,), (a, b), (b, a), (a, b, a), (b, a, b)):
        changes = sum(x != y for x, y in zip(seq, seq[1:]))
        if seq and before is not None and before != seq[0]:
            changes += 1
        yield (seq, seq[-1] if seq else before, changes)


def solve(start, stop, state, excluded=None, *, history=History()):
    """First-stage conditional production value on the published forward order book."""
    excluded = excluded or {}
    model = cp_model.CpModel()
    gains = []
    choices = {}
    paths = {}
    rivals = {}
    forecast = {
        d: orders(d, state["option"], state["rush"]) for d in range(start, stop + 1)
    }
    for line, families in LINES.items():
        previous = {state["previous"].get(line): 1}
        for day, jobs in forecast.items():
            selected = {}
            for job in jobs:
                if (
                    job.client in state["canceled"]
                    or job.id in excluded.get(day, set())
                    or job.family not in families
                ):
                    continue
                x = model.new_bool_var(f"{line}.{job.id}")
                choices.setdefault(job.id, []).append(x)
                selected[job.id] = x
                gains.append(x * (job.margin + job.delay))
                if job.client == "C01":
                    if day - state["rival"].get(line, -10) <= 2:
                        model.add(x == 0)
                    for earlier in range(day - 2, day):
                        if (earlier, line) in rivals:
                            model.add(x + rivals[earlier, line] <= 1)
                if job.client == "C04":
                    rivals[day, line] = x
            end = {f: [] for f in (None, *families)}
            alternatives = []
            setups = []
            for initial, prev in previous.items():
                issued = []
                for seq, last, count in routes(initial, families):
                    use = model.new_bool_var(f"{line}.{day}.{initial}.{seq}")
                    issued.append(use)
                    alternatives.append((seq, use))
                    end[last].append(use)
                    setups.append(count * use)
                    for family in families:
                        units = [
                            selected[j.id]
                            for j in jobs
                            if j.id in selected and j.family == family
                        ]
                        if family in seq:
                            model.add(sum(units) >= seq.count(family)).only_enforce_if(
                                use
                            )
                        else:
                            model.add(sum(units) == 0).only_enforce_if(use)
                model.add(sum(issued) == prev)
            previous = {}
            for k, items in end.items():
                if items:
                    value = model.new_bool_var(f"{line}.end.{day}.{k}")
                    model.add(value == sum(items))
                    previous[k] = value
            downtime, fee = change(line, *families)
            model.add(
                sum(j.hours * selected[j.id] for j in jobs if j.id in selected)
                + sum(setups) * downtime
                <= capacity(day, line)
            )
            gains.append(-fee * sum(setups))
            paths[line, day] = selected, alternatives
    if "signatures" in state:
        protected = ("C01", "C02", "C04") + (("C09",) if history.acquired else ())
        for day in (9, 10):
            if day in forecast:
                for client in protected:
                    delivered = sum(choices.get(f"W{day:02}-{client}", []))
                    gains.append(-180000 * (1 - delivered))
    for xs in choices.values():
        model.add_at_most_one(xs)
    if start == 5 and stop >= 6:
        general = []
        for client in QA:
            used5 = sum(choices.get(f"W05-{client}", []))
            used6 = sum(choices.get(f"W06-{client}", []))
            reserve = history.stock().get(client, 0)
            model.add(20 * used5 <= reserve)
            needed = model.new_int_var(0, 20, f"unreserved-{client}")
            model.add(needed >= 20 * (used5 + used6) - reserve)
            if history.waiver(client) and "QA-A" in state["signatures"]:
                spot = model.new_bool_var(f"air-{client}")
                residual = model.new_int_var(0, 20, f"after-air-{client}")
                model.add(residual >= needed - 20 * spot)
                gains.append(-29600 * spot)
                general.append(residual)
            else:
                general.append(needed)
        model.add(sum(general) <= min(120, state["flex"]))
    if "late_counts" in state:
        for client in sorted(
            {job.client for jobs in forecast.values() for job in jobs}
        ):
            threshold, rate = allocation(client)
            cumulative = state["late_counts"].get(client, 0)
            excess = max(0, cumulative - threshold)
            # Aggregate consecutive calls with the same base charge, preserving
            # the ordering of supplements carrying a different contractual rate.
            from itertools import groupby

            calls = (
                j for jobs in forecast.values() for j in jobs if j.client == client
            )
            for delay, group in groupby(calls, key=lambda j: j.delay):
                sequence = list(group)
                cumulative += len(sequence) - sum(
                    x for j in sequence for x in choices.get(j.id, [])
                )
                after = model.new_int_var(0, 40, f"{client}-excess-{sequence[-1].id}")
                model.add_max_equality(after, [0, cumulative - threshold])
                gains.append(-(after - excess) * (delay * rate // 100))
                excess = after
    model.maximize(
        sum(gains) - sum(j.delay for jobs in forecast.values() for j in jobs)
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 4
    solver.parameters.interleave_search = True
    solver.parameters.random_seed = 17217
    status = solver.solve(model)
    if status != cp_model.OPTIMAL:
        raise RuntimeError("Quarter production objective has no optimality certificate")
    result = {}
    for (line, day), (selected, alternatives) in paths.items():
        seq = next(s for s, u in alternatives if solver.value(u))
        granted = [
            j
            for j in forecast[day]
            if j.id in selected and solver.value(selected[j.id])
        ]
        blocks = {
            f: sorted(
                (j for j in granted if j.family == f), key=lambda j: j.client == "C04"
            )
            for f in set(seq)
        }
        plan = []
        for i, f in enumerate(seq):
            count = 1 if f in seq[i + 1 :] else len(blocks[f])
            plan.extend(j.id for j in blocks[f][:count])
            del blocks[f][:count]
        result.setdefault(day, {})[line] = plan
    return round(solver.objective_value), result
