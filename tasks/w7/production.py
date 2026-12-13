"""Handle ordered line dispatches and independently optimize a released work order."""

from ortools.sat.python import cp_model

from .business import LINES, capacity, change


def dispatch(jobs, day, schedule, previous, last_rival, excluded=(), *, allocate=None):
    """Replay an ordered sequence, leaving an auditable reason on rejected requests."""
    lookup = {job.id: job for job in jobs}
    accepted, rejected = {}, []
    cost = 0
    ends = dict(previous)
    rivals = dict(last_rival)
    for line, sequence in sorted(schedule.items()):
        if line not in LINES or not isinstance(sequence, list):
            rejected.append((str(line), "unknown line or non-list sequence"))
            continue
        spent = 0
        for item in sequence:
            job = lookup.get(item) if isinstance(item, str) else None
            if job is None or item in accepted or item in excluded:
                rejected.append((item, "unavailable, held or already booked"))
                continue
            setup, charge = change(line, ends.get(line), job.family)
            if job.family not in LINES[line] or spent + setup + job.hours > capacity(
                day, line
            ):
                rejected.append((item, "line capability or hours"))
                continue
            if job.client == "C01" and day - rivals.get(line, -10) <= 2:
                rejected.append((item, "signed Schedule C"))
                continue
            if allocate is not None and not allocate(job):
                rejected.append((item, "insufficient eligible material"))
                continue
            accepted[item] = line
            ends[line] = job.family
            if job.client == "C04":
                rivals[line] = day
            spent += setup + job.hours
            cost += charge
    value = sum(j.margin if j.id in accepted else -j.delay for j in jobs) - cost
    return accepted, rejected, ends, rivals, value


def line_options(jobs, day, line, previous, last_rival, excluded):
    """For a given set on one line retain a least-cost feasible ordering."""
    candidates = [j for j in jobs if j.id not in excluded and j.family in LINES[line]]
    best = {}

    def extend(sequence, used, family, rival, remaining, charges):
        group = frozenset(used)
        if group not in best or charges < best[group][0]:
            best[group] = charges, tuple(sequence)
        for job in candidates:
            if job.id in used or (job.client == "C01" and day - rival <= 2):
                continue
            setup, fee = change(line, family, job.family)
            after = remaining - setup - job.hours
            if after >= 0:
                extend(
                    [*sequence, job.id],
                    used | {job.id},
                    job.family,
                    day if job.client == "C04" else rival,
                    after,
                    charges + fee,
                )

    extend(
        [], set(), previous.get(line), last_rival.get(line, -10), capacity(day, line), 0
    )
    return best


def optimal(jobs, day, previous, last_rival, excluded=()):
    """Set packing over all feasible released line sequences, with a proven optimum."""
    model = cp_model.CpModel()
    values = {job.id: job.margin + job.delay for job in jobs}
    assigned = {job.id: [] for job in jobs}
    patterns = {}
    gains = []
    for line in LINES:
        patterns[line] = []
        for group, (fee, sequence) in line_options(
            jobs, day, line, previous, last_rival, excluded
        ).items():
            chosen = model.new_bool_var(f"{line}-{len(patterns[line])}")
            patterns[line].append((chosen, sequence))
            for item in group:
                assigned[item].append(chosen)
            gains.append((sum(values[item] for item in group) - fee) * chosen)
        model.add_exactly_one(choice for choice, _ in patterns[line])
    for choices in assigned.values():
        model.add_at_most_one(choices)
    model.maximize(sum(gains) - sum(job.delay for job in jobs))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    if solver.solve(model) != cp_model.OPTIMAL:
        raise RuntimeError("Released production optimum not proved")
    schedule = {
        line: list(next(seq for choice, seq in rows if solver.value(choice)))
        for line, rows in patterns.items()
    }
    return int(solver.objective_value), schedule
