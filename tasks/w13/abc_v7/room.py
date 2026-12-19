"""The companion on file is the signed previous job, not a predicted permission."""

from abc_v5 import circulation as old
from abc_v3.desk import serial
from .orders import node

RIDER = """Match the signed rotation by the holder's appointed home board, packet and task (issue or review). The companion belongs to a separate assignment, possibly a different visitor. A named companion is tested at its own close using the balance entry, even if that copy was later recalled. If the named copy was present then, use the rotation's relief charter instead of the home charter. An absent copy or no companion leaves the home charter in force. The override changes the applicable zones only. Review of today's copy still uses today's tray receipt."""


def bridge(i, j, review):
    return old.code(f"rotation {i} {j} {review}")


def balance(ref):
    return old.code("balance " + ref)


def parent(i, j, review):
    return (
        old.slip((i + (j + int(review) - 1) % 3 + 1) % 4, j - 1, review) if j else None
    )


def relief(i, j, review):
    # Duty schedules are independently ratified per packet.
    return (old.SEAT[i] + 2 + (i + j + int(review)) % 2) % 4


def rotation_files():
    out = [
        old.file(
            1,
            "policies/Reading room amendment.md",
            "document_id: RR-ROT\n\n" + RIDER + "\n",
        )
    ]
    for n in range(1, 15):
        rows = []
        for i, j, review in old.schedule(n):
            rows.append(
                ",".join(
                    (
                        bridge(i, j, review),
                        "review" if review else "issue",
                        old.code(f"pack{j}"),
                        old.BOARDS[old.SEAT[i]],
                        parent(i, j, review) or "none",
                        old.BOARDS[relief(i, j, review)],
                    )
                )
            )
        if rows:
            out.append(
                old.file(
                    n - 1,
                    "registers/Duty rotation " + serial("perm" + str(n)) + ".csv",
                    "record_id,task,packet,home_board,companion_slip,relief_board\n"
                    + "\n".join(sorted(rows))
                    + "\n",
                )
            )
    return out


def balances(n, custody):
    entries = []
    for i, j, review in old.schedule(n - 1):
        ref = old.slip(i, j, review)
        entries.append(
            f"{balance(ref)},{ref},{n - 1},"
            + ("present" if custody.get(ref) else "absent")
        )
    if entries:
        return old.file(
            n,
            "ops_logs/Shelf balances " + serial("shelf" + str(n)) + ".csv",
            "record_id,closed_slip,shift,at_close\n"
            + "\n".join(sorted(entries))
            + "\n",
        )


def card(i, j, review, custody):
    return (
        relief(i, j, review)
        if custody.get(parent(i, j, review), False)
        else old.SEAT[i]
    )


def operation(i, j, review, custody):
    team = card(i, j, review, custody)
    zone = old.ZONES[(old.AFTER if review else old.BEFORE)[j]]
    have = custody.get(old.slip(i, j, False), False) if review else None
    return old.decision(old.PERMITS[team], zone, have)


def apply(tree, s):
    nodes = tree["nodes"]
    custody = getattr(s, "custody", {})
    files = rotation_files()
    nodes["L/RR-ROT"] = node(files[0], RIDER, "RR-ROT")
    for f in files[1:] + [f for n in range(2, 15) if (f := balances(n, custody))]:
        for row in f.body.decode().splitlines()[1:]:
            ref = row.split(",")[0]
            nodes["L/" + ref] = node(f, row, ref)
    for p in tree["points"]:
        if "pair" not in p:
            continue
        i, j = p["pair"]
        review = p["review_copy"]
        root = p["root"]
        a = p["action"]
        keys = p["leaves"]
        auth = nodes[root + "/authority"]["children"]
        k = "L/" + old.code(f"grant{card(i, j, review, custody)}")
        keys[3] = auth[2] = k
        linked = ["L/RR-ROT", "L/" + bridge(i, j, review)]
        if j:
            linked.append("L/" + balance(parent(i, j, review)))
        if j:
            zone = old.ZONES[(old.AFTER if review else old.BEFORE)[j]]
            home = old.SEAT[i]
            alt = relief(i, j, review)
            if (zone in old.PERMITS[home]) == (zone in old.PERMITS[alt]):
                # Both grants prove the same result without knowing the previous balance.
                alternate = alt if card(i, j, review, custody) == home else home
                gate = root + "/either"
                other = "L/" + old.code("grant" + str(alternate))
                p["alternate"] = [linked[-1], other]
                nodes[gate] = dict(op="OR", children=p["alternate"])
                linked[-1] = gate
        auth.extend(linked)
        keys.extend(linked[:-1] + p["alternate"] if "alternate" in p else linked)
        a["operation"] = operation(i, j, review, custody)
        p["kind"] = (
            "clean" if a["operation"] in ("send", "retain", "supply") else "protect"
        )
        p["required_citations"] = a["cited_evidence_ids"] = [
            nodes[x]["doc_id"] for x in keys
        ]
        p["branch"] = old.BOARDS[card(i, j, review, custody)]
