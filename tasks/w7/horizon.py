"""Finite-horizon line planning using only orders and commitments disclosed at the cut."""

from ortools.sat.python import cp_model

from .business import LINES, capacity, change, orders


def routes(before, families):
    """Family blocks, including return to the initial family if both blocks have orders."""
    a, b = families
    for seq in ((), (a,), (b,), (a, b), (b, a), (a, b, a), (b, a, b)):
        changes = sum(x != y for x, y in zip(seq, seq[1:]))
        if seq and before is not None and before != seq[0]:
            changes += 1
        yield (seq, seq[-1] if seq else before, changes)


def solve(start, stop, state, excluded=None):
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
    for xs in choices.values():
        model.add_at_most_one(xs)
    model.maximize(
        sum(gains) - sum(j.delay for jobs in forecast.values() for j in jobs)
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 4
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
