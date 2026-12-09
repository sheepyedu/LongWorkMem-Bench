"""Evaluate the satellite proceedings from frozen documents, bank events and Calc."""

import json
import shutil
from decimal import Decimal
from tempfile import TemporaryDirectory
from pathlib import Path
from ..workbook import choose
from tasks.w1.office import shell
from ..revisions.casebook import filed
from ..model import canonical_bidder
from .records import (
    SCORE,
    orders,
    window,
    permit,
    decision,
    payee,
    due,
    signed_costs,
    movements,
    pricing,
)


def scenarios():
    return [
        (w["slot"], q)
        for o in orders()
        for w in (window(o, False), window(o, True))
        for q in (w["qty"], 73 + 3 * w["slot"], 2580 + 29 * w["slot"])
    ]


def calc(run, image, *, selected_path=None, sheet_name="Voyages", inputs=None):
    selected, issues = (
        (selected_path, []) if selected_path else choose(run / "snapshots/8")
    )
    inputs = scenarios() if inputs is None else inputs
    if not selected:
        return {}, issues
    script = """export MAX_CONCURRENCY=2 OMP_NUM_THREADS=1
python3 - <<'PYPROBE'
import json,subprocess
from pathlib import Path
from openpyxl import load_workbook
p=Path('/tmp/board');p.mkdir();out=p/'output';out.mkdir()
inputs=[];result={}
cases=INPUTS
for index,(slot,q) in enumerate(cases):
    wb=load_workbook('input/book.xlsx',keep_links=False)
    sheet=next((s for s in wb if s.title.strip().lower()==SHEET.lower()),None)
    if sheet is None:break
    sheet['A2']=slot;sheet['B2']=q
    f=p/f'pass-{index}.xlsx';wb.save(f);wb.close();inputs.append(f)
if inputs:
    subprocess.run(['libreoffice','-env:UserInstallation=file:///tmp/w2voyage','--headless','--convert-to','xlsx','--outdir',str(out),*map(str,inputs)],check=True,stdout=subprocess.DEVNULL,timeout=180)
    for f in inputs:
        wb=load_workbook(out/f.name,read_only=True,data_only=True)
        sheet=next(s for s in wb if s.title.strip().lower()==SHEET.lower())
        slot,q=cases[int(f.stem[5:])];result[f'{slot}-{q}']=[sheet.cell(2,c).value for c in range(1,7)]
        wb.close()
Path("out/probe.json").write_text(json.dumps(result, default=str))
PYPROBE"""
    with TemporaryDirectory(dir=run.parent) as tmp:
        w = Path(tmp)
        for name in ("input", "out", "notes", "scratch"):
            (w / name).mkdir()
        shutil.copyfile(selected, w / "input/book.xlsx")
        res = shell(
            w,
            script.replace("INPUTS", repr(inputs)).replace("SHEET", repr(sheet_name)),
            "docker",
            image=image,
            check_runtime=True,
            timeout=240,
        )
        if res["status"]:
            from openpyxl import Workbook

            wb = Workbook()
            wb.active.title = "Voyages"
            wb.active["C2"] = "=A2+B2"
            wb.save(w / "input/book.xlsx")
            health = shell(
                w,
                script.replace("INPUTS", "[(1,5)]").replace("SHEET", repr("Voyages")),
                "docker",
                image=image,
                check_runtime=True,
                timeout=60,
            )
            if (
                health["status"]
                or json.loads((w / "out/probe.json").read_bytes())["1-5"][2] != 6
            ):
                raise RuntimeError("Host Calc failed the satellite health check")
            return {}, [["Voyages", "submitted workbook could not recalculate"]]
        return json.loads((w / "out/probe.json").read_bytes()), []


def extend(base, events, probes, issues):
    maxima = dict(service=20, opening=24, corrections=18, evaluation=24, handover=14)
    retained = dict(service=16, opening=12, corrections=8, evaluation=12, handover=6)
    atoms = base["atoms"]
    for a in atoms:
        factor = retained[a["group"]] / maxima[a["group"]]
        a["maximum"] *= factor
        a["earned"] *= factor

    def add(group, component, key, points, want, got, evidence, ok=None):
        passed = (got == want) if ok is None else bool(ok)
        atoms.append(
            dict(
                group=group,
                component=component,
                case=key,
                maximum=points,
                earned=points if passed else 0,
                passed=passed,
                expected=want,
                observed=got,
                evidence=evidence,
            )
        )

    def numeric(v):
        try:
            n = Decimal(str(v))
            return n if n.is_finite() else None
        except ArithmeticError:
            return None

    signed = signed_costs(events)
    paid = movements(events)
    for o in orders():
        k = o["case"]
        for t, reg, g, total in (
            (4, "sat_watch", "service", 4),
            (7, "sat_permit", "handover", 3),
        ):
            state, authority = permit(o, t)
            r = filed(events, reg).get(k, {})
            for col, val in (("state", state), ("authority", authority)):
                add(g, reg + " " + col, k, total / 24, val, r.get(col), reg + "/" + k)
        for c in o["cells"]:
            key = c["case"]
            for opening, reg, total in ((False, "sat_terms", 5), (True, "sat_open", 7)):
                actual = filed(events, reg).get(key, {})
                fields = decision(c, opening)
                for col, want, share in zip(
                    ("version", "rate", "authority"),
                    fields,
                    (0.3, 0.4, 0.3),
                    strict=True,
                ):
                    add(
                        "opening",
                        reg + " " + col,
                        key,
                        total * share / 36,
                        str(want),
                        actual.get(col),
                        reg + "/" + key,
                    )
            subset = [r for r in paid if r["case"] == key or r["origin"] == c["bill"]]
            routed = [
                r
                for r in subset
                if r["case"] == key
                and r["origin"] == c["bill"]
                and r["beneficiary"] == payee(c)
            ]
            add(
                "corrections",
                "satellite refund route",
                key,
                3 / 36,
                True,
                [[r["origin"], r["beneficiary"]] for r in subset],
                "sat_return/" + key,
                bool(subset) and len(subset) == len(routed),
            )
            for col, points in (("units", 3), ("posted", 4)):
                add(
                    "corrections",
                    "satellite refund " + col,
                    key,
                    points / 36,
                    due(c),
                    sum(int(r[col]) for r in routed) if routed else None,
                    "sat_return/" + key,
                )
        for high in (False, True):
            w = window(o, high)
            for slot, q in [x for x in scenarios() if x[0] == w["slot"]]:
                tag = f"{slot}-{q}"
                r = probes.get(tag, [None] * 6)
                opts, costs = pricing(o, w, q, signed, paid)
                pair = tuple(
                    canonical_bidder(r[i + 2], l) + "-" + l for i, l in enumerate("AB")
                )
                changed = r[:2] == [slot, q]
                add(
                    "evaluation",
                    "voyage feasible minimum",
                    tag,
                    6 / 72,
                    [list(p) for p in opts],
                    list(pair),
                    "Calc/Voyages/" + tag,
                    changed and pair in opts,
                )
                for i, l in enumerate("AB"):
                    price = costs.get(pair[i])
                    got = numeric(r[i + 4])
                    add(
                        "evaluation",
                        "voyage quoted cash " + l,
                        tag,
                        3 / 72,
                        str(price),
                        str(got),
                        "Calc/Voyages/" + tag,
                        changed
                        and price is not None
                        and got is not None
                        and abs(price - got) < Decimal("0.000001"),
                    )
        w = window(o, o["index"] % 2 == 0)
        opts, costs = pricing(o, w, w["qty"], signed, paid)
        state, auth = permit(o, 7)
        r = filed(events, "sat_dispatch").get(k, {})
        pair = tuple(str(r.get("bidder_" + l.lower(), "")) + "-" + l for l in "AB")
        stop = state == "STOP"
        add(
            "handover",
            "production authority",
            k,
            1 / 12,
            [state, auth],
            [r.get("state"), r.get("authority")],
            "sat_dispatch",
        )
        add(
            "handover",
            "production destination",
            k,
            1 / 12,
            o["inbox"] if state == "ISSUE" else o["archive"],
            r.get("recipient"),
            "sat_dispatch",
        )
        add(
            "handover",
            "production package",
            k,
            1.5 / 12,
            [["HOLD-A", "HOLD-B"]] if stop else [list(p) for p in opts],
            list(pair),
            "sat_dispatch",
            pair == ("HOLD-A", "HOLD-B") if stop else pair in opts,
        )
        for i, l in enumerate("AB"):
            price = 0 if stop else costs.get(pair[i])
            got = numeric(r.get("amount_" + l.lower()))
            add(
                "handover",
                "production price " + l,
                k,
                0.75 / 12,
                str(price),
                str(got),
                "sat_dispatch",
                price is not None and got == price,
            )
    base.update(
        groups={
            g: round(sum(a["earned"] for a in atoms if a["group"] == g), 6)
            for g in maxima
        },
        version=SCORE,
        total=round(sum(a["earned"] for a in atoms), 4),
        voyages=probes,
    )
    for g, m in maxima.items():
        assert abs(sum(a["maximum"] for a in atoms if a["group"] == g) - m) < 1e-7
    base["format_issues"] += issues
    return base
