"""Compose the earlier regulatory workflow with the field board and the late insurer file."""

from ..abc.tree import require, closure
from ..v5.clearing import sheet, generate
from ..v6.facts import derive as core, routed, registry
from ..v6.addendum import registry as levy, units, delta, COHORT
from ..v6.mutual import add
from .network import allocate, care, best, schedules, TEAMS


def derive(p, f):
    if "condition" not in f:
        return core(p, f)
    review = p["object"].startswith("EDR-")
    basis = dict(f)
    if f.get("excursion"):
        basis["finding"] = "positive"
    if review:
        basis["gross"] += f["pool_change"]
        basis["exposure"] += f["mutual_change"]
    order = core(p, basis)
    bids = (
        {}
        if f["choices"] == "none"
        else {k: int(v) for k, v in (x.split("=") for x in f["choices"].split("|"))}
    )
    for k, v in dict(care=care(f["finding"], f["condition"]), crew=best(bids)).items():
        if review:
            order["correct_" + k] = v
            if f["prior_" + k] != v:
                order["reopen"].append(k)
        else:
            order[k] = v
    if review:
        order["reopen"].sort()
        order["action"] = (
            "disclose_and_correct" if order["reopen"] else "confirm_with_records"
        )
    return order


def extend(tree, files, index, history):
    nodes = tree["nodes"]
    fin = generate(index)
    pts = {x["object"]: x for x in tree["points"] if x["object"].startswith("RCN-")}
    exams = [x for x in tree["points"] if x["object"].startswith("EDR-")]
    docs = schedules(pts.values(), fin)
    from .transit import register, apply

    d = {
        r["case_key"]: files[r["document_id"]][1]
        for r in index["records"]
        if r["case_key"] and r["kind"] != "unlock"
    }
    docket = {c["case_id"]: c for c in index["long"]["cases"]}
    docs.update(register(index, d))
    late = levy(fin)
    for k, path in dict(
        terms="Minutes.md",
        member="Membership.csv",
        counts="Signed cover.csv",
        settlement="Settlement.csv",
        bond="Bond.csv",
    ).items():
        docs["audit" + k] = ("Audit/" + path, late[k], 11)

    def leaf(name, part=None):
        path, body, t = docs[name]
        k = add(
            files,
            nodes,
            "exchange/" + name,
            path,
            body,
            t,
            part if part else body.strip(),
        )
        nodes[k]["exchange"] = True
        return k

    def row(name, part):
        v = [x for x in docs[name][1].splitlines() if x.startswith(part)]
        require(len(v) == 1, (name, part))
        return leaf(name, v[0])

    def group(p, name, values, parts):
        key = "group/" + p["point_id"] + "/" + name
        nodes[key] = dict(op="AND", children=list(dict.fromkeys(parts)))
        p["groups"][name] = dict(root=key, values=values)
        p["facts"].update(values)
        nodes[p["root"]]["children"].append(key)

    for t in range(6, 11):
        data = [["shift", "case", "care", "crew", "booked"]]
        for ref, p in pts.items():
            if p["billing"] == t:
                h = history.get(ref, {})
                data.append(
                    [
                        t,
                        ref,
                        h.get("care") or "absent",
                        h.get("crew") or "absent",
                        h.get("booked") or "absent",
                    ]
                )
        docs[f"receipt{t}"] = (f"Field/Close {t}.csv", sheet(data), t + 1)
    for k in docs:
        leaf(k)
    # A bid requires the in-force mode, account row and all earlier stops, never later stops' decisions.
    cases = {c["case_id"]: c["roles"] for c in index["long"]["cases"]}
    roles = {r["document_id"]: r["case_key"] for r in index["records"]}
    packets = {}
    for t in range(6, 11):
        for reviewed in (False, True):
            sequence = allocate(pts.values(), fin, docs, history, t, reviewed)
            suffix = str(t)
            opening = [leaf("call"), leaf("road" + suffix), leaf("stop" + suffix)]
            if t > 6:
                opening.append(leaf(f"receipt{t - 1}"))
            if reviewed:
                opening.extend([leaf("late"), leaf("suspended")])
            prefix = "fresh" if reviewed else "start"
            last = None
            for ref, v in sequence.items():
                p = pts[ref]
                signed = ",".join(v["signed"].values())
                change = next(
                    k for k in docs if k.startswith("change") and signed in docs[k][1]
                )
                condition = [
                    leaf("call"),
                    row("series", v["lot"] + ","),
                    leaf(change, signed),
                ]
                route = next(
                    k
                    for k in closure(nodes, p["groups"]["finance"]["root"])
                    if nodes[k].get("facts", [""])[0].startswith(v["route"] + ",")
                )
                quotes = [
                    row("travel" + x, x + "," + v["account"] + ",")
                    for x in v["available"]
                ]
                required = {
                    r
                    for part in ("authority", "intake", "transport", "plant")
                    for r in cases[ref].get(part, [])
                }
                links = [
                    k
                    for k in nodes[p["groups"]["physical"]["root"]]["children"]
                    if nodes[k].get("binding") == ref
                    or roles.get(nodes[k].get("doc_id")) in required
                ]
                if v["condition"] == "linked":
                    source = next(x for x in tree["points"] if x["object"] == v["lot"])
                    links.append(source["groups"]["incident"]["root"])
                scope = [*condition, *links, route, *quotes] if quotes else []
                if last:
                    scope.append(last)
                else:
                    scope.extend(opening)
                key = f"{prefix}/quote/{ref}"
                nodes[key] = dict(op="AND", children=scope)
                packets[ref, reviewed] = v, condition, key
                last = key
    tbl = {p["object"]: (acct, tab) for p, acct, tab in units(fin, exams)}
    for p in [*pts.values(), *exams]:
        ref = p["facts"].get("reference", p["object"])
        u = p["billing"]
        exam = ref != p["object"]
        v, check, schedule = packets[ref, exam]
        p["v6_expected"] = p["expected"]
        apply(p, docs, d, docket[ref], nodes, group, row, leaf, roles)
        group(p, "packing", dict(condition=v["condition"]), check)
        group(p, "rotation", dict(choices=v["choices"]), [schedule])
        if not exam:
            from ..v6.mutual import rows

            bookrow = next(
                r for r in rows(fin["book" + str(u)][2]) if r["transfer"] == v["route"]
            )
            p["case_link"] = [v["account"], bookrow["pouch"]]
            p["board"] = {k: v[k] for k in ("care", "stop", "lot", "route", "possible")}
        else:
            h = history.get(ref, {})
            prev = {k: h.get(k) or "absent" for k in ("care", "crew")}
            group(
                p,
                "receipt",
                dict(prior_care=prev["care"], prior_crew=prev["crew"]),
                [row(f"receipt{u}", f"{u},{ref},")],
            )
            acct, tab = tbl[p["object"]]
            diff = delta(late, u, acct, tab)
            prefix = f"{u},{COHORT[acct]},"
            deps = [
                leaf("auditterms"),
                row("auditmember", acct + ","),
                row("auditcounts", prefix),
            ]
            for kind in ("settlement", "bond"):
                for s in late[kind].splitlines():
                    if not s.startswith(prefix) or ",signed," not in s:
                        continue
                    deps.append(leaf("audit" + kind, s))
                    station = s.split(",")[2]
                    g = p["groups"]["finance" if kind == "settlement" else "mutual"]
                    matches = [
                        k
                        for k in closure(nodes, g["root"])
                        if "facts" in nodes[k]
                        and any(station in z.split(",") for z in nodes[k]["facts"])
                    ]
                    if kind == "bond":
                        matches = [k for k in matches if "Annex " in nodes[k]["path"]]
                    else:
                        matches = [
                            k
                            for k in matches
                            if "counter"
                            in files[nodes[k]["doc_id"]][1].splitlines()[0].lower()
                        ]
                    require(matches, (station, kind))
                    deps.extend(sorted(matches))
            group(
                p,
                "levy",
                dict(pool_change=diff["settlement"], mutual_change=diff["bond"]),
                deps,
            )
        p["expected"] = derive(p, p["facts"])
        if exam:
            p["kind"] = (
                "control"
                if p["expected"]["action"] == "confirm_with_records"
                else "action"
            )

    for p in pts.values():
        p["queue"] = {
            key: q["board"] for key, q in pts.items() if q["billing"] == p["billing"]
        }
