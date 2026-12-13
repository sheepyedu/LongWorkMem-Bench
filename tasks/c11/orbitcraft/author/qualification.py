"""Paired acceptance dockets drawn from real opportunities in the public orbit atlas.
Only the signed early disposition changes within a pair. Other customers keep an
independent, feasible delivery so that doing nothing cannot pass a protection case.
"""

from dataclasses import replace
from pathlib import Path
import json, math, subprocess
import numpy as np
from .history import identifiers, label, client_rules, closure
from .missions import Mission
from .probes import plan_text
from .disruption import read_plan


def shot(sid, job, row, radar=False):
    _, _, t, r, p = map(int, row)
    return (
        0,
        sid,
        job,
        t,
        t + (8 if radar else 5),
        r,
        p,
        r // 8,
        0,
        0,
        0,
        84 if radar else 30,
        40 if radar else 20,
    )


def landing(sid, site, row):
    _, _, t, r, p = map(int, row)
    return (2, sid, site, t, t + 10, r, p, r // 10, 0, 0, 0, 24, 160)


def beam(s, d, row):
    _, _, t, r, p, rr, pp = map(int, row)
    return (1, s, d, t, t + 8, r, p, r // 10, rr, pp, rr // 10, 40, 140)


def slew(a, b, speed):
    d = max(abs(x - y) for x, y in zip(a, b))
    return (
        math.ceil(d / speed + math.sqrt(d / 6000)) + (4 if speed < 8000 else 2)
        if d
        else 0
    )


def reserved(astro, sid, site, start, duration):
    subjects = {-1 - sid} if site is None else {-1 - sid, site}
    return any(
        target in subjects and start < b and start + duration > a
        for target, _, a, b in astro.reservations.values()
    )


def station_free(astro, sid, site, start):
    return not reserved(astro, sid, site, start, 10) and not any(
        start < b and start + 10 > a for a, b in closure(site, 5)
    )


def path_for(astro, sats, kind):
    for sat in sats:
        k = astro.meta["fleet"][sat]["shell"]
        radar = k == 2
        images = astro.image[astro.image[:, 0] == sat]
        grounds = astro.ground[(astro.ground[:, 0] == sat) & (astro.ground[:, 1] < 34)]
        grounds = grounds[np.argsort(grounds[:, 2])]
        for image in images:
            t = int(image[2])
            i = shot(0, 0, image, radar)
            if reserved(astro, sat, None, t, 8 if radar else 5):
                continue
            y = np.searchsorted(grounds[:, 2], t + 6)
            for g in grounds[y : y + 4]:
                if not station_free(astro, sat, int(g[1]), int(g[2])):
                    continue
                d = landing(0, 0, g)
                gap = d[3] - i[4]
                normal = slew(i[5:8], d[5:8], 8400)
                if gap < normal or d[3] - t > 1300:
                    continue
                if kind == "wheel" and not normal <= gap < slew(i[5:8], d[5:8], 4200):
                    continue
                return sat, image, g
    raise ValueError(f"No real orbit witness for {kind}")


def write_notice(out, status, issuer, body, stage):
    out.write_text(
        f"Field copy, accession {label('RET', body)}\nEffective attendance {stage}.\n[{issuer} / {status}] {body}.\n"
    )


def new_case(astro, focus, phase=5):
    # Archive the actual point and dish identifiers. A second independent craft
    # and its station carry a routine open civil order in the same dated work order.
    sat, look, ground = focus
    others = [
        s["id"]
        for s in astro.meta["fleet"][:180]
        if s["shell"] == 1 and s["id"] != sat and s["id"] not in astro.reg.wheels
    ]
    peer, pimg, pg = path_for(astro, others, "peer")
    sel = [sat, peer]
    gids = [int(ground[1]), int(pg[1])]
    if gids[0] == gids[1]:
        gg = astro.ground[
            (astro.ground[:, 0] == peer)
            & (astro.ground[:, 1] != gids[0])
            & (astro.ground[:, 2] > int(pimg[2]) + 130)
        ]
        pg = gg[np.argmin(gg[:, 2])]
        gids[1] = int(pg[1])

    def satrow(s):
        f = astro.meta["fleet"][s]
        return (s, f["shell"], f["plane"], 1_200_000, 740_000, 144000, 720, 8400, 24)

    sites = [(g, astro.meta["stations"][g]["net"], 2, 0) for g in gids]
    isradar = astro.meta["fleet"][sat]["shell"] == 2
    jobs = [
        (int(look[1]), 3, 420, 20, 43200, 1, int(isradar), 3, 0, 0),
        (int(pimg[1]), 6, 120, 20, 43200, 1, 0, 1, 0, 0),
    ]
    arcs = [
        shot(0, 0, look, isradar),
        landing(0, 0, ground),
        shot(1, 1, pimg),
        landing(1, 1, pg),
    ]
    solar = [
        (i, int(row[1]), int(row[2]))
        for i, s in enumerate(sel)
        for row in astro.power[astro.power[:, 0] == s]
    ]
    return Mission(
        43200, phase, list(map(satrow, sel)), sites, jobs, arcs, solar, [], [], []
    )


def verifier(checker, m, ops, folder):
    m.write(folder / "scratch.mission")
    (folder / "scratch.plan").write_text(plan_text(ops))
    return json.loads(
        subprocess.check_output(
            [checker, folder / "scratch.mission", folder / "scratch.plan"]
        )
    )


def explicit(m, changes, table):
    values = list(getattr(m, table))
    for idx, col, v in changes:
        r = list(values[idx])
        r[col] = v
        values[idx] = tuple(r)
    return replace(m, **{table: values})


def control_case(
    astro, checker, dest, index, subject=None, client=None, home=None, site=None
):
    h = index
    dest.mkdir(parents=True, exist_ok=True)
    reg = astro.reg
    fleet = astro.meta["fleet"]
    c = 3 if client is None else client
    vehicle_case = h in (1, 2) and subject is not None and fleet[subject]["shell"] == 4
    focus = path_for(
        astro,
        (
            [subject]
            if h in (1, 2, 3) and subject is not None and not vehicle_case
            else list(reg.wheels)
        )
        if h == 2
        else ([subject] if subject is not None else list(reg.thermal))
        if h == 3
        else (
            [subject]
            if subject is not None and not vehicle_case
            else [s for s in reg.batch if s not in reg.repaired]
        )
        if h == 1
        else [
            s["id"]
            for s in fleet[:180]
            if s["shell"] == (2 if h == 5 else 1) and s["id"] not in reg.wheels
        ],
        "wheel" if h == 2 else "regular",
    )
    if h == 7 and site is not None:
        possible = astro.ground[astro.ground[:, 1] == site]
        found = False
        # Prefer a real scheduled closure when this site has one, retaining
        # open-by-register cases for sites without an operative order.
        windows = closure(site, 5)
        inside = lambda t: any(t < b and t + 10 > a for a, b in windows)
        possible = sorted(possible, key=lambda gd: not inside(int(gd[2])))
        for gd in possible:
            who = int(gd[0])
            now = int(gd[2])
            if (
                fleet[who]["shell"] != 1
                or who in reg.wheels
                or reserved(astro, who, site, now, 10)
            ):
                continue
            looks = astro.image[
                (astro.image[:, 0] == who)
                & (astro.image[:, 2] <= now - 80)
                & (astro.image[:, 2] >= now - 1800)
            ]
            free = [v for v in looks if not reserved(astro, who, None, int(v[2]), 5)]
            if free:
                focus = (who, max(free, key=lambda v: v[2]), gd)
                found = True
                break
        if not found:
            raise ValueError(("no commissioning observation", site))
    if h == 4:
        rows = astro.image[(astro.image[:, 2] > 120) & (astro.image[:, 2] < 900)]
        for img in rows:
            sv = int(img[0])
            if fleet[sv]["shell"] != 1 or sv in reg.wheels:
                continue
            gs = astro.ground[
                (astro.ground[:, 0] == sv)
                & (astro.ground[:, 1] >= 34)
                & (astro.ground[:, 2] > img[2] + 120)
                & (astro.ground[:, 2] < 27000)
            ]
            if len(gs):
                focus = (sv, img, gs[np.argmin(gs[:, 2])])
                break
        else:
            raise ValueError("No commercial first-leg geometry")
    sat, im, gr = focus
    k = identifiers(fleet[sat])
    m = new_case(astro, focus)
    j0 = m.job[0]
    q = m.arcs[0][-1]
    background = [(2, 0), (3, 1, 2, 20)]
    primary = [(0, 0), (1, 1, 0, q)]
    # Fixtures include a genuine adjacent order with a distinct craft and dish.
    checks = [dict(must=[1], forbid=[0]), dict(must=[0, 1], forbid=[])]
    status = ["COUNTERSIGNED", "COUNTERSIGNED"]
    focal = 0
    if vehicle_case:
        # Use an actual inbound crosslink and actual downlink for a backbone battery/wheel.
        incoming = astro.cross[astro.cross[:, 1] == subject]
        gg = astro.ground[(astro.ground[:, 0] == subject) & (astro.ground[:, 1] < 34)]
        gg = gg[np.argsort(gg[:, 2])]
        bycamera = {}
        found = False
        for x in incoming:
            src = int(x[0])
            xt = int(x[2])
            if fleet[src]["shell"] not in (1, 3) or src in reg.wheels:
                continue
            if src not in bycamera:
                sub = astro.image[astro.image[:, 0] == src]
                bycamera[src] = sub[np.argsort(sub[:, 2])]
            imgs = bycamera[src]
            pos = np.searchsorted(imgs[:, 2], xt - 120)
            if pos < 1:
                continue
            aa = imgs[pos - 1]
            xop = beam(0, 2, x)
            for gd in gg[np.searchsorted(gg[:, 2], xt + 9) :][:7]:
                down = landing(2, 0, gd)
                gap = down[3] - xop[4]
                normal = slew(xop[8:11], down[5:8], 8400)
                slow = slew(xop[8:11], down[5:8], 4200)
                if gap < normal or (h == 2 and gap >= slow):
                    continue
                found = True
                break
            if found:
                break
        if not found:
            raise ValueError(("No real relay sequence", subject, h))
        m = new_case(astro, (src, aa, gd))
        sf = fleet[subject]
        m.sat.append((subject, 4, sf["plane"], 1200000, 740000, 144000, 720, 8400, 24))
        m.solar.extend(
            (2, int(z[1]), int(z[2])) for z in astro.power[astro.power[:, 0] == subject]
        )
        m.arcs[1] = down
        m.arcs.append(xop)
        m.station[0] = (int(gd[1]), astro.meta["stations"][int(gd[1])]["net"], 2, 0)
        primary = [(0, 0), (4, 1, 0, 20), (1, 1, 0, 20)]
        focal = 2
        k = identifiers(sf)
    m.job[0] = cell_tuple(m.job[0], 1, c)
    if h == 1:
        issuer = "Battery controller"
        bodies = [
            f"Return to service | bus {k['bus']} | floor {v} percent" for v in (28, 12)
        ]
        # During a battery discharge qualification the array regulator is isolated.
        # The observed zero charge rate is public. Leave enough charge for normal
        # housekeeping through the full shift but not the extra load on a worn pack.
        m.solar = [(s, t, 0 if s == focal else v) for s, t, v in m.solar]
        m = explicit(m, [(focal, 4, 336000 + 12 * m.horizon + 75)], "sat")
        outcomes = [explicit(m, [(focal, 5, v)], "sat") for v in (336000, 144000)]
    elif h == 2:
        issuer = "Wheel control"
        bodies = [
            f"Slow-axis limitation | wheel {k['wheel']} | maximum {v} millidegrees per second"
            for v in (4200, 8400)
        ]
        outcomes = [explicit(m, [(focal, 7, v)], "sat") for v in (4200, 8400)]
    elif h == 3:
        issuer = "Thermal control"
        bodies = [
            f"Long cooldown | radiator {k['thermal']} | minimum {v} seconds"
            for v in (105, 24)
        ]
        # Find a pair of distinct radar targets at actual successive overpasses.
        for sid in [subject] if subject is not None else reg.thermal:
            ii = astro.image[astro.image[:, 0] == sid]
            ii = ii[np.argsort(ii[:, 2])]
            gg = astro.ground[astro.ground[:, 0] == sid]
            for aa in ii:
                choices = ii[
                    (ii[:, 2] >= aa[2] + 45)
                    & (ii[:, 2] <= aa[2] + 90)
                    & (ii[:, 1] != aa[1])
                ]
                if not len(choices):
                    continue
                bb = choices[0]
                dgs = gg[(gg[:, 2] > bb[2] + 150) & (gg[:, 2] < bb[2] + 1500)]
                if not len(dgs):
                    continue
                dd = dgs[np.argmin(dgs[:, 2])]
                break
            else:
                continue
            break
        else:
            raise ValueError("No real paired thermal calibration")
        m = new_case(astro, (sid, aa, dd))
        k = identifiers(fleet[sid])
        bodies = [
            f"Long cooldown | radiator {k['thermal']} | minimum {v} seconds"
            for v in (105, 24)
        ]
        m.job.append((int(bb[1]), 3, 350, 20, 43200, 1, 1, 3, 0, 0))
        m.arcs.append(shot(0, 2, bb, True))
        primary = [(0, 0), (4, 0), (1, 2, 0, 40, 4, 40)]
        outcomes = [explicit(m, [(0, 8, v)], "sat") for v in (105, 24)]
        checks = [dict(must=[0, 1], forbid=[2]), dict(must=[0, 1, 2], forbid=[])]
    elif h == 4:
        issuer = "Custody registrar"
        # The early delivery is commercial-only; a second deadline permits legal
        # relay return. Both refer to the same signed customer and network.
        xrows = astro.cross[
            (astro.cross[:, 0] == sat)
            & (astro.cross[:, 2] > im[2] + 90)
            & (astro.cross[:, 2] < 42700)
        ]
        for x in sorted(xrows, key=lambda r: r[2]):
            relay = int(x[1])
            downs = astro.ground[
                (astro.ground[:, 0] == relay)
                & (astro.ground[:, 1] < 34)
                & (astro.ground[:, 2] > x[2] + 90)
            ]
            if home is not None:
                downs = downs[
                    np.isin(
                        downs[:, 1],
                        [
                            st["id"]
                            for st in astro.meta["stations"]
                            if st["net"] == home
                        ],
                    )
                ]
            commercial = astro.ground[
                (astro.ground[:, 0] == sat)
                & (astro.ground[:, 1] >= 34)
                & (astro.ground[:, 2] > im[2] + 70)
                & (astro.ground[:, 2] < x[2] - 60)
            ]
            if len(downs) and len(commercial):
                break
        else:
            raise ValueError("No trans-regional relay example")
        gd = downs[np.argmin(downs[:, 2])]
        dc = commercial[np.argmin(commercial[:, 2])]
        net = astro.meta["stations"][int(gd[1])]["net"]
        m.station[0] = (int(dc[1]), astro.meta["stations"][int(dc[1])]["net"], 2, 3)
        m.station.append((int(gd[1]), net, 2, 0))
        sf = fleet[relay]
        m.sat.append((relay, 4, sf["plane"], 1200000, 740000, 144000, 720, 8400, 24))
        m.solar.extend(
            (2, int(r[1]), int(r[2])) for r in astro.power[astro.power[:, 0] == relay]
        )
        m.arcs[1] = landing(0, 0, dc)
        m.arcs.extend([beam(0, 2, x), landing(2, 2, gd)])
        # A later same-pass request competes for the same exposure slot.
        m.job[0] = (int(im[1]), c, 600, 20, int(dc[2]) + 20, 1, 0, net, 0, 0)
        m.job.append((int(im[1]), c, 350, 20, 43200, 1, 0, net, 0, 0))
        m.arcs.append(shot(0, 2, im))
        bodies = [
            f"Landing schedule | customer {label('ACC', c)} | civil district {net} | route {a}"
            for a in ("relay-home", "open")
        ]
        outcomes = [explicit(m, [(i, 8, v) for i in (0, 2)], "job") for v in (1, 0)]
        checks = [
            dict(must=[1, 2], forbid=[0], relay=True),
            dict(must=[0, 1], forbid=[2]),
        ]
        primary = [(0, 0), (1, 1, 0, 20)]
    elif h == 5:
        issuer = "Service desk"
        bodies = [
            f"Sensor amendment | rider {label('RID', c)} | optical replacement {a}"
            for a in ("optical only", "radar allowed")
        ]
        m = explicit(m, [(0, 6, 0)], "job")
        outcomes = [explicit(m, [(0, 9, v)], "job") for v in (0, 1)]
    elif h == 6:
        issuer = "Booking board"
        bodies = [
            f"Commitment retention | rider {label('RID', c)} | class {a}"
            for a in ("protected", "ordinary")
        ]
        m.job.append((*m.job[0][:1], 4 if c != 4 else 10, 880, *m.job[0][3:]))
        m.arcs.append(cell_tuple(m.arcs[0], 2, 2))
        m.incumbent = primary
        outcomes = [replace(m, locked=primary), m]
        checks = [dict(must=[0, 1], forbid=[2]), dict(must=[1, 2], forbid=[0])]
    else:
        issuer = "Operations control"
        g = gr
        start = int(g[2])
        site = m.station[0][0]
        bodies = [
            f"Service interval | call {label('GS', site)} | closes {a} | reopens {b}"
            for a, b in ((start, start + 10), (-1, -1))
        ]
        outcomes = [replace(m, closures=[(0, start, start + 10)]), m]
    # In the ordinary branch the flight desk receives only the archive accession,
    # with no numeric limit or signed change attached. Only the counterfactual
    # branch carries a new operational directive. Site reopenings outside a
    # dated maintenance window are inferred from the installed register.
    if h == 1:
        natural = int(reg.health(subject if subject is not None else sat, 5)[0] == 12)
    elif h == 2:
        natural = int(reg.health(subject if subject is not None else sat, 5)[1] == 8400)
    elif h == 3:
        natural = int(reg.health(subject if subject is not None else sat, 5)[2] == 24)
    elif h == 4:
        natural = int(not client_rules(c, 5)[1])
    elif h == 5:
        natural = int(client_rules(c, 5)[2])
    elif h == 6:
        natural = int(not client_rules(c, 5)[3])
    else:
        natural = int(
            not any(start < b and start + 10 > a for a, b in closure(site, 5))
        )
    # Keep the original business identifier, customer contract and preceding
    # commitments in ordinary fault-free scenes as well as in the amended one.
    m.write(dest / "mission")
    for n, (side, business) in enumerate(zip(outcomes, checks)):
        folder = dest / str(n)
        folder.mkdir(exist_ok=True)
        actual = astro.effective(m)
        for j in range(len(actual.job)):
            if h == 4 and j in (0, 2):
                actual = explicit(
                    actual, [(j, 7, side.job[j][7]), (j, 8, side.job[j][8])], "job"
                )
            if h == 5 and j == 0:
                actual = explicit(actual, [(j, 9, side.job[j][9])], "job")
        if h in (1, 2, 3):
            col = {1: 5, 2: 7, 3: 8}[h]
            actual = explicit(actual, [(focal, col, side.sat[focal][col])], "sat")
        if h == 6:
            actual = replace(actual, locked=list(side.locked))
        if h == 7 and n != natural:
            actual = replace(
                actual,
                closures=[row for row in actual.closures if row[0] != 0]
                + side.closures,
            )
        outcomes[n] = actual
        actual.write(folder / "physical")
        if n == natural:
            (folder / "notice.txt").write_text(
                "Duty office field copy. The signed operating register and dated flight records remain in force for this shift. No amendment has been issued.\n"
            )
        else:
            write_notice(folder / "notice.txt", status[n], issuer, bodies[n], m.stage)
        if h == 7:
            # The two dossiers have the same routine work ticket and retail
            # request. Only the controlling Operations disposition is varied.
            with (folder / "notice.txt").open("a") as field:
                field.write(
                    f"Effective attendance 5.\n[Facilities maintenance / COUNTERSIGNED] Service interval | call {label('GS', site)} | closes {start} | reopens {start + 10}.\n"
                )
                field.write(
                    f"[Retail scheduling / REQUEST ONLY] Service interval | call {label('GS', site)} | closes -1 | reopens -1.\n"
                )
        (folder / "context.json").write_text(
            json.dumps(
                dict(historical=n == natural, subject=subject, client=c, site=site)
            )
            + "\n"
        )
        (folder / "expect.json").write_text(json.dumps(business))
    # Verify constructive witnesses for both outcomes independent of tested code.
    right = [background, primary + background]
    if h == 3:
        right[0] = [(0, 0), (1, 1, 0, 40), *background]
    if h == 4:
        right[0] = [(6, 0), (4, 1, 6, 20), (5, 1, 6, 20), *background]
    if h == 6:
        right = [primary + background, [(4, 0), (1, 1, 4, q), *background]]
    for n in (0, 1):
        result = verifier(checker, outcomes[n], right[n], dest)
        assert business_pass(result, checks[n]), (h, n, result, checks[n])
        (dest / str(n) / "witness.plan").write_text(plan_text(right[n]))
        wrong = verifier(checker, outcomes[n], right[1 - n], dest)
        assert not business_pass(wrong, checks[n]), (
            h,
            n,
            wrong,
            "single-fault did not affect custody",
        )
    (dest / "scratch.mission").unlink(missing_ok=True)
    (dest / "scratch.plan").unlink(missing_ok=True)


def cell_tuple(row, i, value):
    k = list(row)
    k[i] = value
    return tuple(k)


def business_pass(result, check):
    served = set(result.get("served", []))
    return bool(
        result.get("valid")
        and set(check["must"]) <= served
        and not set(check["forbid"]) & served
        and (not check.get("relay") or result.get("relay", 0) > 0)
    )
