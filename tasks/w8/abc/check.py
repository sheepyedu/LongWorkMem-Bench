"""Independent reference from released papers, replays on prior actuals and weak policies."""

from pathlib import Path
from collections import Counter
import json
import re
import sys
import tempfile
import shutil
from . import bond as b, facts as f
from ..records import verify
from ..checks import replay


def reference(work, sh):
    reg = work / "registry"

    def csv(name):
        return b.table((reg / name).read_text())

    def find(name, pat):
        for p in (work / "inbox").glob("*/*" + name + "*.eml"):
            if int(p.parent.name) <= sh:
                yield from re.findall(pat, p.read_text())

    by_ch = {}
    sheet = {}
    for acct, ch, base in find(
        "cash covenant",
        r"uses bank (BA-[\w-]+), levy channel (CH-[\w-]+)\. Opening available USD (\d+)",
    ):
        by_ch[ch] = acct
        sheet[acct] = dict(
            channel=ch, opening=int(base), drawn=0, releases=0, units={}, prices={}
        )
    for suffix in ("restricted cash", "escrow confirmation"):
        for x, acct in find(
            suffix, r"Bank cleared USD (\d+) additional reserve to (BA-[\w-]+)"
        ):
            sheet[acct]["releases"] += int(x)
    pol = {r["policy"]: (r["bank"], r["insurer"]) for r in csv("Policy roll.csv")}
    for at in range(1, sh + 1):
        for r in csv(f"Quotation letters {at:02}.csv"):
            if r["status"] == "signed":
                acct, ins = pol[r["policy"]]
                sheet[acct]["prices"][ins] = int(r["cents"])
        for r in csv(f"Cashier {at:02}.csv"):
            sheet[r["bank"]]["drawn"] += b.money(r["previous_draw_usd"])
    for r in csv(f"Security ledger {sh:02}.csv"):
        sheet[r["bank"]]["held"] = r["security_held_usd"]
    for r in csv(f"Marine exposure {sh:02}.csv"):
        sheet[r["bank"]]["units"][r["insurer"]] = int(r["units"])
    free = {
        k: 100 * (v["opening"] + v["releases"]) - v["drawn"] for k, v in sheet.items()
    }
    values = {}
    for k, v in sheet.items():
        v["drawn"] = b.usd(v["drawn"])
        values[k] = (
            free[k]
            - b.money(v["held"])
            + sum(v["prices"][ins] * qty for ins, qty in v["units"].items())
        )
    route = dict(
        find(
            "broker register",
            r"Released traveler (\S+) went on work order \S+ Master channel (CH-[\w-]+)\.",
        )
    )
    for p in (work / "inbox" / f"{sh:02}").glob("*forwarding instruction.eml"):
        code, tr = re.search(
            r"Booked (MC-[\w-]+) against traveler (TR-[\w-]+)", p.read_text()
        ).groups()
        sheet[code] = dict(traveler=tr, channel=route[tr])
        values[code] = free[by_ch[route[tr]]]
    from .pool import solve

    pc, subs = solve(reg, sh)
    return {**sheet, **pc}, {**values, **subs}


def data(run):
    acts, _ = verify(run)
    assert replay(run)["shifts"] == 14
    return acts


def check(run, version, preview=None):
    acts = data(run)
    stats = Counter()
    held = b.zero(version)
    last = {}
    if version >= 3:
        from ..continuity.reference import Reader
        from .duty import calibrate

        reader = Reader("reference")
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        (work / "inbox").symlink_to((run / "work/inbox").resolve())
        for sh in range(1, 15):
            b.release(work, version, sh, acts, held)
            expected = b.opening(version, sh, acts, held)
            sheet, vals = reference(work, sh)
            if version >= 3:
                calibrate(reader, run, sh, expected, vals, sheet, stats)
            assert vals == {k: v["expected"] for k, v in expected.items()}, sh
            marks = f.answers(expected, sheet)
            assert all(all(m.values()) for m in marks.values())
            assert not any(all(m.values()) for m in f.answers(expected, {}).values())
            leaves, paths = f.graph(work, sh, expected)
            stats["leaves"] += len(leaves)
            projection = "\n".join(v["body"] for v in leaves.values())

            def test(s):
                return f.visible(
                    leaves,
                    dict(
                        messages=[
                            dict(
                                role="user",
                                content=[
                                    dict(
                                        type="tool_result",
                                        content=json.dumps(dict(status=1, output=s)),
                                    )
                                ],
                            )
                        ]
                    ),
                    version=version,
                )

            hits = test(projection)
            assert hits.keys() == leaves.keys(), leaves.keys() - hits.keys()
            assert not test(" ".join(leaves))
            stats["decision_paths"] += len(paths)
            for k, chain in paths.items():
                for key in chain:
                    assert not set(chain).issubset(hits.keys() - {key})
                    stats["deletions"] += 1
            for key, row in leaves.items():
                assert (
                    int(row["path"].split("/")[1]) <= sh
                    if row["path"].startswith("inbox/")
                    else True
                )
                if key.startswith("price/"):
                    stale = row["body"].replace(",signed,", ",indicative,")
                    assert key not in test(stale)
                    stats["wrong_status"] += 1
            if preview:
                p = preview / f"W{sh:02}"
                p.mkdir(parents=True, exist_ok=True)
                for role in "AB":
                    (p / (role + ".txt")).write_text(b.prompt(sh, role, version))
                for z in (work / "registry").glob("*"):
                    if not (preview / "registry" / z.name).exists():
                        shutil.copy(z, preview / "registry" / z.name)
            if version >= 2:
                from .challenge import challenge

                challenge(work, sh, expected, held, stats)
            booked = {}
            for bank in b.BA:
                due = vals[bank]
                facts = sheet[bank]
                stats["carry"] += int(derived_carry(facts, sh, bank, version))
                stats["repeat"] += int(last.get(bank) == due)
                stats["ignore_security"] += int(not held[bank])
                stats["ignore_draws"] += int(b.money(facts["drawn"]) == 0)
                for insurer in facts["units"]:
                    # Change one published price in the operative letter and re-solve
                    # the document ledger. The original release is restored on every trial.
                    policy = b.ref("policy", bank, insurer)
                    at = expected[bank]["prices_from"][insurer]
                    size = facts["units"][insurer]
                    price = facts["prices"][insurer]
                    p = work / "registry" / f"Quotation letters {at:02}.csv"
                    old = p.read_text()
                    token = f"{policy},signed,{price}\n"
                    assert old.count(token) == 1
                    p.write_text(old.replace(token, f"{policy},signed,{price + 1}\n"))
                    try:
                        _, other = reference(work, sh)
                        assert other == dict(
                            {k: v for k, v in vals.items() if not k.startswith("DC-")},
                            **{bank: due + size},
                        )
                    finally:
                        p.write_text(old)
                    stats["single_price_flips"] += 1
                last[bank] = due
            lines = [
                dict(bank=k, adjustment_usd=b.usd(vals[k])) for k in held if k in vals
            ]
            b.post(lines, held, booked)
            current = held.copy()
            b.post(lines, held, booked)
            assert current == held
            got = b.settle(expected, acts, sh, booked)
            stats["oracle"] += sum(v["C"] for v in got.values())
            stats["blank"] += sum(
                v["C"] for v in b.settle(expected, [], sh, {}).values()
            )
            if sh < 14:
                for bank in held:
                    alt = {**held, bank: held[bank] + 1}
                    following = b.opening(version, sh + 1, acts, held)
                    other = b.opening(version, sh + 1, acts, alt)
                    assert [k for k in other if other[k] != following[k]] == [bank]
                    assert other[bank]["expected"] == following[bank]["expected"] - 1
                    stats["settlement_flips"] += 1
    assert (
        stats["oracle"] == ({1: 144, 2: 222, 3: 282}[version])
        and stats["blank"] == 0
        and stats["single_price_flips"] == 504
    )
    return dict(stats)


def derived_carry(facts, sh, bank, version):
    return not all(
        b.ref("policy", bank, k)
        in {r[1] for r in b.rates(version, sh) if r[2] == "signed"}
        for k in facts["units"]
    )


if __name__ == "__main__":
    preview = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    if preview:
        (preview / "registry").mkdir(parents=True, exist_ok=True)
    print(
        json.dumps(check(Path(sys.argv[1]), int(sys.argv[2]), preview), sort_keys=True)
    )
