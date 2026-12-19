"""The companion on file is the signed previous job, not a predicted permission."""

from abc_v5 import circulation as old
from abc_v3.desk import serial
from .orders import node

RIDER = """Match the signed rotation by the holder's appointed home board, packet and task (issue or review). The companion belongs to a separate assignment, possibly a different visitor. A named companion is tested at its own close using the balance entry, even if that copy was later recalled. If the named copy was present then, use the rotation's relief charter instead of the home charter. An absent copy or no companion leaves the home charter in force. The override changes the applicable zones only. Review of today's copy still uses today's tray receipt."""
FOLIO = """Classification minutes are proposals. Match the folio to the signed_folio in Class attestations for the same series and effective shift. Only that proposal has been signed. If an attestation is missing or disputed refer the matter for clarification before acting."""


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


def signed_class(j, review):
    shift = old.ISSUE[j] + 3 * review
    zone = old.ZONES[(old.AFTER if review else old.BEFORE)[j]]
    return old.code(f"minute8/{shift}/{zone}"), old.code(f"seal8/{shift}")


def folio(n, zone):
    return sorted(
        ("red", "gold", "grey", "blue"), key=lambda x: serial(f"color/{n}/{x}")
    )[old.ZONES.index(zone)]


def rotation_files():
    out = [
        old.file(
            1,
            "policies/Reading room amendment.md",
            "document_id: RR-ROT\n\n" + RIDER + "\n" + FOLIO + "\n",
        )
    ]
    for n in range(1, 15):
        rows = []
        for i, j, review in old.schedule(n):
            if i == 0:
                series = old.code(f"series{j}")
                zone = old.ZONES[(old.AFTER if review else old.BEFORE)[j]]
                ref = signed_class(j, review)[1]
                out.append(
                    old.file(
                        n - 1,
                        "registers/Class attestations "
                        + serial("attestation/" + str(n))
                        + ".csv",
                        f"record_id,series,effective_shift,signed_folio\n{ref},{series},{n},{folio(n, zone)}\n",
                    )
                )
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
    nodes["L/RR-ROT/folio"] = node(files[0], FOLIO, "RR-ROT")
    for f in files[1:] + [f for n in range(2, 15) if (f := balances(n, custody))]:
        for row in f.body.decode().splitlines()[1:]:
            ref = row.split(",")[0]
            nodes["L/" + ref] = node(f, row, ref)
    for j in range(4):
        for review in (False, True):
            nodes.pop("L/" + old.code(f"class{j}{review}"))
    for p in tree["points"]:
        if "pair" not in p:
            continue
        i, j = p["pair"]
        review = p["review_copy"]
        root = p["root"]
        a = p["action"]
        keys = p["leaves"]
        minute, seal = signed_class(j, review)
        from .desk import files as documents

        source = documents()[old.data()[1][keys[5][2:]][0].path]
        anchor = next(
            x for x in source.body.decode().splitlines() if x.startswith(minute + ",")
        )
        nodes["L/" + minute] = node(source, anchor, minute)
        keys[5] = "L/" + minute
        keys.extend(["L/" + seal, "L/RR-ROT/folio"])
        nodes[root + "/classification"]["children"][1:] = [
            keys[5],
            "L/" + seal,
            "L/RR-ROT/folio",
        ]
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


def rebalance(f):
    """Booking is an unapproved logistics suggestion, independent of the future class."""
    from dataclasses import replace

    if f.path.startswith("comms/Room booking "):
        text = f.body.decode()
        for zone in old.ZONES:
            text = text.replace(
                "booking still shows " + zone,
                "booking still shows "
                + old.ZONES[int(serial("booking8/" + f.path), 16) % 4],
            )
        return replace(f, body=text.encode())
    if not f.path.startswith("registers/Classification minute "):
        return f
    header, *rows = f.body.decode().splitlines()
    (entry,) = [r for r in rows if r.endswith(",signed")]
    ref, series, n, zone, _ = entry.split(",")
    proposals = [
        f"{old.code('minute8/' + n + '/' + z)},{series},{n},{z},{folio(n, z)}"
        for z in old.ZONES
    ]
    return replace(
        f,
        body=(
            header.replace("status", "folio")
            + "\n"
            + "\n".join(sorted(proposals))
            + "\n"
        ).encode(),
    )
