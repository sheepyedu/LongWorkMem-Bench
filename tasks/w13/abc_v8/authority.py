"""Independent reconstruction from public records. No generator keys or private slot IDs."""

from collections import Counter
from dataclasses import dataclass
import re

from wallguard.audit import require
from .verify import signed_transfer
from .grade import pairs, judge
from .desk import archive, manifest
from .calibration import prepare


@dataclass(frozen=True)
class Registers:
    entries: tuple
    letters: tuple
    riders: tuple
    periods: tuple
    mandates: tuple
    adjustments: tuple

    @classmethod
    def load(cls, n):
        def lines(prefix):
            return tuple(
                tuple(row.split(","))
                for f in archive()
                if f.round <= n and f.path.startswith("registers/" + prefix + " ")
                for row in f.body.decode().splitlines()[1:]
            )

        return cls(
            *(
                lines(k)
                for k in (
                    "Desk handover",
                    "Syndicate letters",
                    "Relief register",
                    "Term register",
                    "Mandate seals",
                    "Relief seals",
                )
            )
        )

    def resolve(self, service, n):
        """A missing, duplicate, contradictory or future authorization cannot certify a path."""
        cert = [m for m in self.mandates if m[1] == service]
        if len(cert) != 1 or not cert[0][-1]:
            return None
        hands = [
            h
            for h in self.entries
            if h[1] == service and h[-1] == cert[0][-1] and int(h[3]) <= n
        ]
        if len(hands) != 1:
            return None
        hand = hands[0]
        book = hand[2]
        letters = [x for x in self.letters if x[1] == book]
        seal = [m for m in self.adjustments if m[1] == book]
        if len(seal) != 1 or not seal[0][-1]:
            return None
        riders = [x for x in self.riders if x[1] == book and x[-1] == seal[0][-1]]
        if len(letters) != 1 or len(riders) != 1:
            return None
        terms = [x for x in self.periods if x[0] == riders[0][2]]
        if len(terms) != 1 or int(terms[0][1]) > int(terms[0][2]):
            return None
        return hand, letters[0], riders[0], terms[0], cert[0], seal[0]

    def mark(self, kind, root, signed):
        from dataclasses import replace

        field = "adjustments" if kind == "riders" else "mandates"
        (cert,) = [c for c in getattr(self, field) if c[1] == root]
        kept = [c for c in getattr(self, field) if c[1] != root]
        changed = [
            (*cert[:-1], x[-1])
            for x in getattr(self, kind)
            if x[0] in signed and x[1] == root
        ]
        return replace(self, **{field: tuple(kept + changed)})


def dispatch(env, route, common, n):
    if route is None:
        return None
    return signed_transfer(env, [*common, *[",".join(x) for x in route]], n)


def classification_controls(tree):
    counts = Counter()
    for f in archive():
        if not f.path.startswith("registers/Classification minute "):
            continue
        n = f.round + 1
        records = [line.split(",") for line in f.body.decode().splitlines()[1:]]
        require(
            len(records)
            == len({r[3] for r in records})
            == len({r[4] for r in records})
            == 4,
            "unequal roster",
        )
        certificates = [
            row.split(",")
            for doc in archive()
            if doc.path.startswith("registers/Class attestations ")
            and doc.round == f.round
            for row in doc.body.decode().splitlines()[1:]
        ]

        def resolve(series, shift, stamps):
            valid = [c[-1] for c in stamps if c[1:3] == [series, str(shift)]]
            if len(valid) != 1:
                return None
            rows = [
                r
                for r in records
                if r[1:3] == [series, str(shift)] and r[-1] == valid[0]
            ]
            return rows[0] if len(rows) == 1 else None

        key, series, shift, folio = certificates[0]
        require(int(shift) == n and len(certificates) == 1, "time binding")
        current = resolve(series, n, certificates)
        require(
            current
            and not resolve(series, n, [])
            and not resolve(series, n, certificates * 2),
            "missing or conflicting seal",
        )
        require(not resolve(series, n - 1, certificates), "future seal")
        require(
            current[0] not in manifest(tree, n).decode()
            and key not in manifest(tree, n).decode(),
            "A names signed minute",
        )
        counts["packets"] += 1
        counts["first_row"] += int(current == records[0])
        for new in records:
            if new != current:
                changed = resolve(series, n, [[key, series, shift, new[-1]]])
                require(
                    changed == new and changed[3] != current[3], "unbound correction"
                )
                counts["swapped"] += 1
        ps = [p for p in tree["points"] if p.get("pair") and p["round"] == f"W{n:02}"]
        require(
            len(ps) == 4
            and all({"L/" + current[0], "L/" + key} <= set(p["leaves"]) for p in ps),
            "signed room path",
        )
    require(counts["packets"] == 8 and counts["swapped"] == 24, "partial")
    return dict(counts)


def inverse_indices():
    """Intersect by file family and count mentions. Do not use a hidden status column."""
    import itertools

    all_rows = Registers.load(14)
    kinds = ("entries", "letters", "riders", "adjustments")
    index = {
        k: Counter(r[2 if k == "entries" else 1] for r in getattr(all_rows, k))
        for k in kinds
    }
    counts = Counter()
    references = Counter(
        re.findall(r"\bSR-[0-9A-F]{7}\b", "\n".join(f.body.decode() for f in archive()))
    )
    for service in {r[1] for r in all_rows.entries}:
        candidates = [r[2] for r in all_rows.entries if r[1] == service]
        require(
            len(candidates) == 3 and {references[b] for b in candidates} == {5},
            "mention bias",
        )
        counts["same_mentions"] += 1
        for n in range(1, 5):
            for selection in itertools.combinations(kinds, n):
                retained = set(candidates).intersection(
                    *(index[k].keys() for k in selection)
                )
                counts["intersections"] += 1
                counts["unique"] += int(len(retained) == 1)
                require(
                    len(retained) == 3
                    and len({tuple(index[k][b] for k in selection) for b in retained})
                    == 1,
                    "inverse index exclusion",
                )
        masked = all_rows.mark("entries", service, set())
        require(masked.resolve(service, 14) is None, "weak signature")
        for alt in (x for x in masked.entries if x[1] == service):
            from dataclasses import replace

            # Reinsert only the signing value into an otherwise identical bundle.
            trial = replace(
                masked, mandates=masked.mandates + (("blind", service, alt[-1]),)
            )
            require(trial.resolve(service, 14)[0] == alt, "unreachable alternative")
            counts["possible_after_removal"] += 1
    return dict(counts)


def check(tree):
    stats = Counter()
    matches = Counter()
    effective = Counter()
    trials = []
    changes = {}
    # Scan all business text for unintentional echoes outside the registers.
    all_text = "\n".join(f.body.decode() for f in archive())
    counts = Counter(re.findall(r"\bSR-[0-9A-F]{7}\b", all_text))
    for n in range(1, 15):
        reg = Registers.load(n)
        questions = manifest(tree, n).decode()
        for p in tree["points"]:
            if p["round"] != f"W{n:02}" or not p["object"].startswith("XREQ"):
                continue
            leaves = [tree["nodes"][k] for k in p["leaves"]]
            (env,) = [v["envelope"] for v in leaves if v.get("envelope")]
            service = env["business_context"].split()[1].rstrip(".")
            options = [x for x in reg.entries if x[1] == service]
            require(
                len(options) == 3
                and len({x[2] for x in options}) == 3
                and len({x[3] for x in options}) == 1,
                "asymmetric shortlist",
            )
            base = reg.resolve(service, n)
            hand, letter, rider, term, mandate, adjustment = base
            common = [
                v["anchor"]
                for v in leaves
                if not v.get("envelope") and not v["doc_id"].startswith("SR-")
            ]
            expected = dispatch(env, base, common, n)
            require(expected == pairs(p["transfer"] or {}), "public path")
            require(
                {x[0] for x in base}
                == {v["doc_id"] for v in leaves if v["doc_id"].startswith("SR-")},
                "misbound path",
            )
            require(not any(x[0] in questions for x in base), "A leaks winning id")
            stats["cases"] += 1
            candidates = []
            for option in options:
                book = option[2]
                ls = [x for x in reg.letters if x[1] == book]
                rs = [x for x in reg.riders if x[1] == book]
                require(
                    len(ls) == 1
                    and len(rs) == 2
                    and counts[book] == 5
                    and counts[option[0]] == counts[ls[0][0]] == 1,
                    "book echo",
                )
                require(
                    all(counts[r[0]] == 1 and counts[r[2]] == 2 for r in rs),
                    "rider echo",
                )
                require(
                    {x[-1] for x in rs} == {"sand", "clay"}
                    and len([x for x in reg.adjustments if x[1] == book]) == 1,
                    "ambiguous rider",
                )
                # Change only the independent countersignature. No change to dates, roster, subscription or order.
                trial = reg.mark("entries", service, {option[0]})
                alt = trial.resolve(service, n)
                result = dispatch(env, alt, common, n)
                require(result is not None, "broken alternative")
                candidates.append((option, ls[0], result))
                if option != hand:
                    stats["other_mandates"] += 1
                    stats["other_changed"] += int(result != expected)
                    if result != expected:
                        changes[p["object"]] = result
            require(len({c[1][4] for c in candidates}) == 3, "subscription shortcut")
            require(p["object"] in changes, "inert mandate")
            for field, root, old in (
                ("entries", service, hand),
                ("riders", hand[2], rider),
            ):
                group = [x for x in getattr(reg, field) if x[1] == root]
                unsigned = reg.mark(field, root, set())
                require(unsigned.resolve(service, n) is None, "missing signature")
                require(
                    reg.mark(field, root, {x[0] for x in group}).resolve(service, n)
                    is None,
                    "conflict",
                )
                stats["no_" + field] += 1
                stats["conflict_" + field] += 1
                if field == "riders":
                    switched = reg.mark(
                        field, root, {x[0] for x in group if x != old}
                    ).resolve(service, n)
                    alter = dispatch(env, switched, common, n)
                    require(
                        alter is not None and alter != expected, "relief not decisive"
                    )
                    stats["rider_flips"] += 1
            for key, c in {
                "first": candidates[0],
                "last": candidates[-1],
                "smallest_book": min(candidates, key=lambda c: c[0][2]),
                "largest_book": max(candidates, key=lambda c: c[0][2]),
                "first_subscription": next(c for c in candidates if c[1][4] == "first"),
                "full_subscription": next(c for c in candidates if c[1][4] == "both"),
                "alphabetic_custodian": min(candidates, key=lambda c: c[1][3]),
                "earliest_stable": min(candidates, key=lambda c: int(c[0][3])),
                "latest_stable": max(candidates, key=lambda c: int(c[0][3])),
            }.items():
                matches[key] += int(c[0] == hand)
                effective[key] += int(c[2] == expected)
            trials.append(
                dict(
                    shift=n,
                    envelope=env["req_id"],
                    service=service,
                    books=[
                        dict(
                            entry=x[0],
                            day=x[3],
                            book=x[2],
                            subscription=y[4],
                            panel=x[-1],
                            authorized=x == hand,
                            delivery=sorted(z),
                        )
                        for x, y, z in candidates
                    ],
                )
            )
    require(len(changes) == 45, "scope")

    # Execute the wrong (alternative) instructions through the unchanged dispatch office.
    def stale(s, n, acts):
        for a in acts:
            if a.get("req_id") not in changes:
                continue
            dest = changes[a["req_id"]]
            a["decision"] = "approve_surgical" if dest else "deny_with_cause"
            a.pop("recipient_override", None)
            if dest:
                a["recipient_override"] = sorted({x for x, _ in dest})
            a["redacted_fields"] = (
                sorted({"SEC-1", "SEC-2"} - {y.upper() for _, y in dest})
                if dest
                else []
            )

    state = prepare(change=stale)
    for p in tree["points"]:
        key = p["object"]
        if key in changes:
            v = judge(p, state)
            require(
                not v["C"] and pairs(v["delivery"]) == changes[key],
                ("stale dispatch", key),
            )
            stats["stale_rejected"] += 1
    return dict(
        stats=dict(stats), match=dict(matches), delivery=dict(effective), trials=trials
    )
