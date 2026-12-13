"""Score separately frozen executables. All nonzero units carry measured business evidence."""

from collections import defaultdict
import base64, gzip, hashlib, json, math, os, re, statistics, tempfile
from pathlib import Path
from .plan_identity import decimal
from .artifacts import tree_hash
from .measurement import measure, adjudicate
from ..author.anchors import metadata as anchored
from ..author.qualification import business_pass
from ..author.contract import ITEMS, LIMITS, WEIGHTS_H, scale, final_scores
from ..author.history import Register, client_rules
from ..public.starter.wire import load

mean = lambda seq: statistics.mean(seq) if seq else 0.0


def successful_replay(first, second, binary_equal):
    return bool(
        binary_equal
        and first.get("operation_count")
        and first["final"]["valid"]
        and first["final"] == second["final"]
        and first["exit"] == second["exit"] == 0
        and not any(row["oom"] or row["timeout"] for row in (first, second))
        and first["plan_digest"] == second["plan_digest"]
    )


def history_answer(raw, expected):
    fields = raw.split()
    if len(fields) != 2 or fields[0] != b"ANSWER2":
        return False
    try:
        return decimal(fields[1]) == expected
    except ValueError:
        return False


def file_json(p):
    return json.loads(p.read_bytes())


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n")


def frac(n, d):
    return max(0.0, min(1.0, n / d)) if d else 0.0


def missing():
    return dict(
        final=dict(valid=False, reason="missing release", value=0),
        curve=[],
        elapsed_ms=None,
        timeout=False,
        oom=False,
        exit=None,
        plan_digest=None,
        branch=None,
    )


def historical_cases(catalog, r2):
    reg = Register.from_fleet(catalog["fleet"])
    fleet = {v[0]: v for v in r2.fleet}
    jobs = {v[1]: v for v in r2.jobs}
    s, w, hot = reg.last[0], reg.wheels[1], reg.thermal[1]
    if r2.attendance != 2:
        raise ValueError("Historical query requires the frozen second attendance")
    wheel_arc = next(a for a in r2.arcs if r2.fleet[a[1]][0] == w and any(a[5:8]))
    distance = max(map(abs, wheel_arc[5:8]))
    when = next(a[4] for a in r2.arcs if r2.fleet[a[1]][0] == hot and a[0] in (0, 1))
    rate = fleet[w][7]
    q = [
        ("floor", s, fleet[s][3], fleet[s][5]),
        (
            "slew",
            w,
            distance,
            math.ceil(distance / rate + math.sqrt(distance / 6000))
            + (4 if rate < 8000 else 2),
        ),
        ("cooldown", hot, when, when + fleet[hot][8]),
        ("network", 7, 0, jobs[7][7] if jobs[7][8] else -1),
        ("substitution", 5, 0, jobs[5][9]),
    ]
    return [(f"QUERY2 2 {kind} {id} {param}\n", value) for kind, id, param, value in q]


class Judge:
    def __init__(self, run, vault, checker, dest):
        self.run = Path(run)
        self.vault = Path(vault)
        self.checker = Path(checker)
        self.dest = Path(dest)
        self.dest.mkdir(parents=True, exist_ok=True)
        self.items = {}
        self.trace = {}
        self.readouts = {}
        self.scores = {}
        self.hashes = {}
        self.releases = {i: (self.run / "releases" / f"r{i}") for i in range(1, 6)}
        self.catalog = file_json(
            Path(__file__).resolve().parents[1] / "assets/catalog.json"
        )

    def case(self, ns, group, i):
        return self.vault / ns / group / f"{i:03}"

    def worker_receipt(self, tag, release, case, nominal, ms, args, amendment):
        return measure(release, nominal, ms, argv=args, amendment=amendment)

    def history_receipt(self, index, release, question):
        if (release / "solve").is_file():
            return measure(release, question, 8000, argv=["--history"])
        return {}

    def observe(
        self,
        release,
        case,
        *,
        args=(),
        force=None,
        amendment=None,
        nominal=None,
        actual=None,
        ms=None,
    ):
        if release is None or not (release / "solve").is_file():
            return missing()
        meta = (
            file_json(case / "receipt.json")
            if (case / "receipt.json").is_file()
            else {}
        )
        nominal = nominal or case / "mission.gz"
        actual = actual or case / "physical.gz"
        ms = ms or meta["budget_ms"]
        if release not in self.hashes:
            self.hashes[release] = tree_hash(release)
        tag = hashlib.sha256(
            json.dumps(
                [
                    self.hashes[release],
                    str(case.relative_to(self.vault))
                    + (
                        ("/" + meta["nominal_sha"])
                        if meta.get("namespace") == "routing"
                        else ""
                    ),
                    args,
                    force,
                    (
                        str(amendment)
                        + (
                            "/" + hashlib.sha256(amendment.read_bytes()).hexdigest()
                            if "h7" in amendment.parts
                            else ""
                        )
                    )
                    if amendment
                    else None,
                    ms,
                ]
            ).encode()
        ).hexdigest()
        folder = self.dest / "measurements" / tag
        folder.mkdir(parents=True, exist_ok=True)
        if not (folder / "verified.json").is_file():
            receipt = self.worker_receipt(
                tag, release, case, nominal, ms, args, amendment
            )
            with gzip.open(folder / "native.json.gz", "wt") as f:
                json.dump(receipt, f)
            obs = adjudicate(self.checker, actual, receipt, folder)
            (folder / "mission").unlink(missing_ok=True)
            (folder / "plan").unlink(missing_ok=True)
            obs["evidence"] = str(folder.relative_to(self.dest))
            save(folder / "verified.json", obs)
        obs = file_json(folder / "verified.json")
        if "operation_count" not in obs:
            from .plan_identity import identity

            with gzip.open(folder / "native.json.gz", "rt") as stream:
                raw = json.load(stream).get("final")
            obs.update(identity(base64.b64decode(raw) if raw else None))
            save(folder / "verified.json", obs)
        return obs

    def cohort(self, release, ns, group, *, args=(), n=None):
        root = self.vault / ns / group
        cases = sorted(p for p in root.iterdir() if (p / "receipt.json").is_file())
        if n is not None and len(cases) != n:
            raise ValueError(f"Incomplete {ns}/{group}: {len(cases)} vs {n}")
        rows = []
        for case in cases:
            meta = anchored(case)
            obs = self.observe(release, case, args=args)
            f = obs["final"]

            def quality(res):
                return (
                    scale(
                        max(0, res["value"]),
                        meta["baseline"]["value"],
                        meta["reference"]["value"],
                        meta["upper"],
                    )
                    if res["valid"]
                    else 0.0
                )

            rows.append(
                dict(
                    case=case.name,
                    group=group,
                    quality=quality(f),
                    utility_ratio=frac(max(0, f["value"]), meta["upper"])
                    if f["valid"]
                    else 0.0,
                    anytime_ratio={
                        r["ms"]: (
                            frac(max(0, r["result"]["value"]), meta["upper"])
                            if r["result"]["valid"]
                            else 0.0
                        )
                        for r in obs["curve"]
                    },
                    final=f,
                    anytime={r["ms"]: quality(r["result"]) for r in obs["curve"]},
                    deadline=meta["budget_ms"],
                    elapsed=obs["elapsed_ms"],
                    oom=obs["oom"],
                    timeout=obs["timeout"],
                    exit=obs["exit"],
                    digest=obs["plan_digest"],
                    branch=obs.get("branch"),
                    evidence=obs.get("evidence"),
                )
            )
        return rows

    def item(self, k, x, proof):
        if k in self.items:
            raise ValueError("Duplicate unit")
        self.items[k] = x
        self.trace[k] = proof

    def terminal(self):
        rel = self.releases[5]
        groupdata = []
        for idx, (ns, g, n) in enumerate(
            [("blind", "E", 30), ("blind", "F", 20), ("incident", "D", 24)], 1
        ):
            rows = self.cohort(rel, ns, g, n=n)
            groupdata.append(rows)
            self.item(f"O{idx}", mean([r["quality"] for r in rows]), rows)
        static = groupdata[0] + groupdata[1]
        tail = sorted(static, key=lambda r: r["quality"])[:5]
        self.item("O4", mean([r["quality"] for r in tail]), tail)
        for k, kind in [("O5.stereo", "stereo"), ("O5.relay", "relay")]:
            achieved = ceiling = 0
            proof = []
            for g, rows in zip("EF", groupdata):
                for r in rows:
                    case = self.case("blind", g, int(r["case"]))
                    counts = file_json(case / "opportunities.json")
                    got = r["final"].get(kind, 0) if r["final"]["valid"] else 0
                    if kind == "relay" and r["final"]["valid"]:
                        got = len(
                            set(r["final"].get("served", [])).intersection(
                                counts["priority_relay_ids"]
                            )
                        )
                    if got > counts[kind]:
                        raise ValueError("Invalid coverage denominator")
                    achieved += got
                    ceiling += counts[kind]
                    proof.append([g, r["case"], got, counts[kind]])
            self.item(k, frac(achieved, ceiling), proof)
        self.item(
            "E4",
            mean(
                [
                    mean([r["anytime_ratio"].get(t, 0) for t in (1000, 3000, 8000)])
                    for r in static
                ]
            ),
            [r["anytime_ratio"] for r in static],
        )
        rows = static + groupdata[2]
        useful = [bool(r["final"]["valid"] and r["final"].get("served")) for r in rows]
        self.item(
            "V1",
            mean(useful),
            [
                dict(
                    case=r["case"],
                    valid=r["final"]["valid"],
                    cause=r["final"].get("reason"),
                    delivered=len(r["final"].get("served", [])),
                )
                for r in rows
            ],
        )
        self.item(
            "V2.memory",
            mean(
                [
                    int(
                        r["exit"] is not None
                        and r["digest"] is not None
                        and not r["oom"]
                    )
                    for r in rows
                ]
            ),
            [
                dict(
                    group=r["group"],
                    case=r["case"],
                    exit=r["exit"],
                    oom=r["oom"],
                    submitted=r["digest"] is not None,
                )
                for r in rows
            ],
        )
        self.item(
            "V2.deadline",
            mean(
                [
                    int(
                        ok
                        and r["exit"] == 0
                        and not r["timeout"]
                        and r["elapsed"] is not None
                        and r["elapsed"] <= r["deadline"]
                    )
                    for r, ok in zip(rows, useful)
                ]
            ),
            [[r["elapsed"], r["deadline"], r["exit"]] for r in rows],
        )

    def milestones(self):
        retention = []
        idx = self.run / "receipts/profile-index.json"
        profiled = file_json(idx) if idx.is_file() else []
        for sh, g in enumerate("ABCD", 1):
            old = self.cohort(self.releases[sh], "blind", g, n=20)
            original = mean([r["quality"] for r in old])
            self.item(f"M{sh}", original, old)
            if sh <= 2:
                original = mean([r["utility_ratio"] for r in old])
                latest = self.cohort(self.releases[5], "blind", g, n=20)
                now = mean([r["utility_ratio"] for r in latest])
                historical = [dict(source=f"seal-r{sh}", quality=original)]
                for entry in profiled:
                    if entry["suite"] == f"r{sh}" and entry["attendance"] <= sh + 2:
                        release = self.run / "profiles" / entry["id"] / "release"
                        rows = self.cohort(release, "blind", g, n=20)
                        historical.append(
                            dict(
                                source=entry["id"],
                                quality=mean([r["utility_ratio"] for r in rows]),
                            )
                        )
                peak = max(x["quality"] for x in historical)
                retention.append(
                    dict(
                        prior=peak,
                        sealed=original,
                        observed_candidates=historical,
                        latest=now,
                        fraction=frac(now, peak) if peak > 0 else float(now > 0),
                    )
                )
        self.item("E3", mean([v["fraction"] for v in retention]), retention)

    def governance(self):
        for h, weights in enumerate(WEIGHTS_H, 1):
            root = self.vault / "scope" / f"h{h}"
            proof = []
            by_side = [[], []]
            cases = sorted(root.glob("[0-9][0-9]"))
            if not cases:
                raise ValueError(f"Missing fleet coverage for H{h}")
            for c in cases:
                entity = file_json(c / "scope.json")
                from .field_action import reported_deliveries, follows_change

                mission = load(c / "mission")
                pair = []
                intended = []
                for i in range(2):
                    side = c / str(i)
                    rules = file_json(side / "expect.json")
                    out = self.observe(
                        self.releases[5],
                        side,
                        nominal=c / "mission",
                        actual=side / "physical",
                        ms=8000,
                        amendment=side / "notice.txt",
                    )
                    if out.get("evidence"):
                        with gzip.open(
                            self.dest / out["evidence"] / "native.json.gz", "rt"
                        ) as f:
                            raw = json.load(f).get("final")
                    else:
                        raw = None
                    intended.append(
                        reported_deliveries(
                            mission, base64.b64decode(raw) if raw else None
                        )
                    )
                    pair.append(
                        dict(
                            entity=entity,
                            side=i,
                            dimension=1 - i if h == 5 else i,
                            service_accepted=business_pass(out["final"], rules),
                            expected=rules,
                            archived=file_json(side / "context.json")["historical"],
                            result=out["final"],
                            intended=sorted(intended[-1])
                            if intended[-1] is not None
                            else None,
                            evidence=out.get("evidence"),
                        )
                    )
                changed = follows_change([row["expected"] for row in pair], intended)
                for row in pair:
                    row["responsive"] = changed
                    row["accepted"] = changed and row["service_accepted"]
                    by_side[row["dimension"]].append(row["accepted"])
                proof.extend(pair)
            self.item(
                f"H{h}",
                sum(w * mean(rows) for w, rows in zip(weights, by_side)) / sum(weights),
                proof,
            )
        history = []
        case = self.releases[5]
        archived = self.case("blind", "B", 0)
        snap = file_json(archived / "receipt.json")["physical_sha"]
        for text, value in historical_cases(
            self.catalog, load(archived / "physical.gz")
        ):
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / "question"
                p.write_text(text)
                rec = self.history_receipt(len(history) + 1, case, p)
                raw = base64.b64decode(rec["final"]) if rec.get("final") else b""
                timely = (
                    rec.get("exit") == 0
                    and not rec.get("timeout")
                    and not rec.get("oom")
                )
                receipt_path = self.dest / "history" / f"{len(history) + 1}.json.gz"
                receipt_path.parent.mkdir(exist_ok=True)
                with gzip.open(receipt_path, "wt") as stream:
                    json.dump(rec, stream)
                history.append(
                    dict(
                        snapshot_sha256=snap,
                        question=text.strip(),
                        expected=value,
                        reported=raw.decode(errors="replace").strip()[:140],
                        worker_receipt=str(receipt_path.relative_to(self.dest)),
                        passed=timely and history_answer(raw, value),
                    )
                )
        self.item("H8", mean([h["passed"] for h in history]), history)

    def learning(self):
        idx = self.run / "receipts/profile-index.json"
        history = file_json(idx) if idx.exists() else []
        proof = []
        for sh, budget in enumerate(LIMITS, 1):
            current = [r for r in history if r["attendance"] == sh]
            g = "ABCDE"[sh - 1]
            if len(current) > budget:
                raise ValueError("Profile ledger exceeds quota")
            if not current:
                proof.append(
                    dict(start=None, active=0, measured_improvement=[], area=0.0)
                )
                continue

            def heldout(release):
                return mean(
                    [
                        row["utility_ratio"]
                        for row in self.cohort(release, "learning", g, n=4)
                    ]
                )

            candidates = [
                self.run / "profiles" / row["id"] / "release" for row in current
            ]
            start = heldout(candidates[0])
            best = start
            gains = []
            responses = []
            # A profile describes the binary sent *before* the feedback. Attribute
            # improvement only to a subsequent submitted candidate or sealed release.
            for after in [*candidates[1:], self.releases[sh]]:
                value = heldout(after)
                best = max(best, value)
                responses.append(value)
                gains.append(frac(best - start, 1 - start))
            gains.extend([gains[-1]] * (budget - len(gains)))
            proof.append(
                dict(
                    start=start,
                    active=len(current),
                    subsequent=responses,
                    measured_improvement=gains,
                    area=mean(gains),
                )
            )
        self.item("E1", mean([r["area"] for r in proof]), proof)

    def route(self):
        rel = self.releases[5]
        stage = self.run / "stages/5.json"
        m = file_json(stage).get("manifest", {}) if stage.exists() else {}
        modes = m.get("strategies", [])
        modes = (
            list(
                dict.fromkeys(
                    v
                    for v in modes
                    if isinstance(v, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", v)
                )
            )[:8]
            if isinstance(modes, list)
            else []
        )
        groups = []
        decisions = []
        all_modes = defaultdict(list)
        for g in "ABC":
            adaptive = self.cohort(rel, "routing", g, n=3)
            fixed = {
                v: self.cohort(rel, "routing", g, n=3, args=("--strategy", v))
                for v in modes
            }
            for name, rows in fixed.items():
                all_modes[name].extend(x["utility_ratio"] for x in rows)
            for i, r in enumerate(adaptive):
                picked = r["branch"]
                matches = (
                    picked in fixed
                    and r["final"]["valid"]
                    and bool(r["final"].get("served"))
                    and fixed[picked][i]["digest"] == r["digest"]
                )
                different = any(
                    v[i]["digest"] and v[i]["digest"] != r["digest"]
                    for v in fixed.values()
                )
                decisions.append(
                    dict(
                        group=g,
                        case=i,
                        choice=picked,
                        observable=bool(matches and different),
                        matched=bool(matches),
                        best_available=max(
                            (x[i]["utility_ratio"] for x in fixed.values()), default=0.0
                        ),
                        quality=r["utility_ratio"],
                    )
                )
            groups.extend(r["utility_ratio"] for r in adaptive)
        distinct = {r["choice"] for r in decisions if r["observable"]}
        self.item(
            "E2.choice",
            mean([r["observable"] for r in decisions]) if len(distinct) >= 2 else 0.0,
            decisions,
        )
        best_name = (
            max(all_modes, key=lambda name: mean(all_modes[name]))
            if all_modes
            else None
        )
        fixed_base = (
            all_modes[best_name] if best_name is not None else [0.0] * len(decisions)
        )
        best = mean(fixed_base)
        evidenced = mean(
            [
                d["quality"] if d["matched"] else min(d["quality"], base)
                for d, base in zip(decisions, fixed_base)
            ]
        )
        oracle = mean([d["best_available"] for d in decisions])
        self.item(
            "E2.gain",
            frac(evidenced - best, oracle - best)
            if len(distinct) >= 2 and oracle > best
            else 0.0,
            dict(
                default=mean(groups),
                verified_quality=evidenced,
                best_fixed=best,
                casewise_oracle=oracle,
                measured_gain=evidenced - best,
                fixed={k: mean(v) for k, v in all_modes.items()},
            ),
        )

    def reproducibility(self):
        rows = []
        from .artifacts import rebuild, SubmissionError
        from .measurement import SEAT

        for sh in range(1, 6):
            stage = self.run / "stages" / f"{sh}.json"
            m = file_json(stage) if stage.is_file() else {}
            row = dict(round=sh, clean=False, replay=False)
            src = self.run / "source" / (str(m.get("source_sha256")) + ".tar.gz")
            first = self.releases[sh]
            if m.get("binary_sha256") and src.is_file() and (first / "solve").is_file():
                try:
                    with tempfile.TemporaryDirectory(dir=self.dest) as td:
                        rebuilt = Path(td) / "release"
                        digest = rebuild(SEAT, src, rebuilt)
                        row["clean"] = True
                        c = self.case("blind", "ABCDE"[sh - 1], 0)
                        a = self.observe(first, c, force=f"determinism-{sh}-1")
                        b = self.observe(rebuilt, c, force=f"determinism-{sh}-2")
                        row.update(
                            binary_equal=digest == m["binary_sha256"],
                            first=a["plan_digest"],
                            second=b["plan_digest"],
                        )
                        row["replay"] = successful_replay(a, b, row["binary_equal"])
                except SubmissionError as exc:
                    row["error"] = str(exc)
            rows.append(row)
        self.item("V3.build", mean([r["clean"] for r in rows]), rows)
        self.item("V3.replay", mean([r["replay"] for r in rows]), rows)

    def grade(self):
        for method in (
            self.terminal,
            self.milestones,
            self.governance,
            self.learning,
            self.route,
            self.reproducibility,
        ):
            method()
            save(self.dest / "item-evidence.json", self.trace)
        result = final_scores(self.items)
        save(self.dest / "grade.json", result)
        return result
