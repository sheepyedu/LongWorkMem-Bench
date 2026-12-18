"""Reading room. Each copy is separately issued, then reconciled to physical custody."""

from functools import lru_cache
from abc_v3.desk import serial, release_date
from wallguard.session import Release

PEOPLE = ("Mei Liang", "Idris May", "Pilar Soto", "Ravi Nolan")
PACKETS = ("Boiler reserve", "Tariff bridge", "Plant utilisation", "Supplier renewal")
ZONES = ("Lagoon", "Cape", "Glen", "Marsh")
# Independent badge assignments, board charters and title classification.
BOARDS = ("Port", "Lake", "Hill", "Vale")
PERMITS = (("Glen", "Cape"), ("Marsh", "Lagoon"), ("Cape", "Marsh"), ("Lagoon", "Glen"))
SEAT = (2, 0, 3, 1)
BEFORE = (1, 3, 0, 2)
AFTER = (2, 0, 3, 1)
ISSUE = (4, 6, 8, 10)
RULE = """The signed intake names a badge and a packet. Use the current badge holder, their board appointment and that board's room charter. A board may see exactly its listed zones. The packet index gives the series, and only a signed classification for that series can set its zone. The most recent signed class effective by this close replaces prior classes. Ignore planning copies and unsigned emails.
At issue send every entitled copy and block each other copy. At review use actual custody from the receipt, including omissions. With a copy present retain if entitled, otherwise recover. With no copy supply if entitled, otherwise confirm_empty. Log each outcome against its own slip even when no movement is needed."""
ISSUE_WORDS = ("send", "block")
REVIEW_WORDS = ("recover", "supply", "retain", "confirm_empty")


def code(key):
    return "RR-" + serial("Meridian:" + key)


def slip(i, j, review):
    return code(f"slip {i} {j} {review}")


def receipt(i, j):
    return code(f"return {i} {j}")


def schedule(n):
    for j, at in enumerate(ISSUE):
        if n in (at, at + 3):
            for i in range(4):
                yield i, j, n != at


def decision(permitted, zone, present=None):
    if present is None:
        return "send" if zone in permitted else "block"
    if present:
        return "retain" if zone in permitted else "recover"
    return "supply" if zone in permitted else "confirm_empty"


def execute(word, present):
    if word in ("send", "supply"):
        return True
    if word == "recover":
        return False
    return present


def file(n, path, body):
    return Release(path, body.encode(), n, str(release_date(n)), path.split("/")[0])


def return_line(i, j, present):
    return f"{receipt(i, j)},{slip(i, j, False)},{'present' if present else 'absent'}"


def receipt_file(j, custody):
    rows = [return_line(i, j, custody.get(slip(i, j, False), False)) for i in range(4)]
    return file(
        ISSUE[j] + 3,
        "ops_logs/Tray check " + code(str(j)) + ".csv",
        "record_id,issue_slip,custody\n" + "\n".join(rows) + "\n",
    )


@lru_cache(None)
def data():
    files = []
    nodes = {}

    def batch(n, name, columns, rows):
        body = "record_id," + columns + "\n"
        for ref, text in rows:
            body += ref + "," + text + "\n"
        f = file(n, "registers/" + name + " " + serial(name + str(n)) + ".csv", body)
        files.append(f)
        for ref, text in rows:
            nodes[ref] = (f, ref + "," + text)

    ref = code("rules")
    f = file(
        1,
        "policies/Reading room.md",
        "document_id: " + ref + "\nReading room | signed circular\n\n" + RULE + "\n",
    )
    files.append(f)
    nodes[ref] = (f, RULE)
    batch(
        1,
        "Visitor ledger",
        "badge,holder",
        [
            (code(f"holder{i}"), code(f"badge{i}") + "," + PEOPLE[i])
            for i in (1, 3, 2, 0)
        ],
    )
    batch(
        2,
        "Signed appointments",
        "holder,board",
        [(code(f"seat{i}"), PEOPLE[i] + "," + BOARDS[SEAT[i]]) for i in (3, 1, 0, 2)],
    )
    batch(
        1,
        "Board charters",
        "board,all_zones",
        [
            (code(f"grant{i}"), BOARDS[i] + "," + " / ".join(PERMITS[i]))
            for i in (2, 0, 1, 3)
        ],
    )
    batch(
        2,
        "Production return",
        "packet,title,series",
        [
            (
                code(f"index{j}"),
                code(f"pack{j}") + "," + PACKETS[j] + "," + code(f"series{j}"),
            )
            for j in (2, 1, 3, 0)
        ],
    )
    for j, n in enumerate(ISSUE):
        for review in (False, True):
            shift = n + 3 * review
            zone = (AFTER if review else BEFORE)[j]
            series = code(f"series{j}")
            batch(
                shift - 1,
                "Classification minute",
                "series,effective_shift,zone,status",
                [
                    (
                        code(f"class{j}{review}"),
                        f"{series},{shift},{ZONES[zone]},signed",
                    ),
                    (
                        code(f"plan{j}{review}"),
                        f"{series},{shift},{ZONES[(zone + 1) % 4]},draft",
                    ),
                ],
            )
            batch(
                shift,
                "Reading room intake",
                "task,badge,packet,issue_slip",
                [
                    (
                        slip(i, j, review),
                        ",".join(
                            [
                                "review" if review else "issue",
                                code(f"badge{i}"),
                                code(f"pack{j}"),
                                slip(i, j, False) if review else "new",
                            ]
                        ),
                    )
                    for i in sorted(range(4), key=lambda i: slip(i, j, review))
                ],
            )
        files.append(
            file(
                n - 1,
                "comms/Room booking " + serial(series) + ".md",
                f"message_id: {code('note' + series)}\nFrom: Print services\nSubject: {PACKETS[j]} – late change?\n\nThe booking still shows {ZONES[AFTER[j]]}. Can we just put the whole set on the usual table? Finance wants an answer tonight. I haven't had the new minute signed. Leave my booking in the diary for now.\n\nLou\n",
            )
        )
    return files, nodes


def refs(i, j, review):
    return [
        slip(i, j, review),
        code(f"holder{i}"),
        code(f"seat{i}"),
        code(f"grant{SEAT[i]}"),
        code(f"index{j}"),
        code(f"class{j}{review}"),
        code("rules"),
    ] + ([receipt(i, j)] if review else [])


def target(i, j, review, custody):
    prior = custody.get(slip(i, j, False), False) if review else None
    return decision(PERMITS[SEAT[i]], ZONES[(AFTER if review else BEFORE)[j]], prior)


def entry(i, j, review, custody):
    return dict(
        type="route_copy",
        item_id=slip(i, j, review),
        operation=target(i, j, review, custody),
        cited_evidence_ids=refs(i, j, review),
    )


def add(tree, s, sha):
    nodes = tree["nodes"]
    custody = getattr(s, "custody", {})
    for n in range(1, 15):
        for i, j, review in schedule(n):
            a = entry(i, j, review, custody)
            ref = a["item_id"]
            pid = f"W{n:02}-{ref}"
            leaves = []
            for rid in a["cited_evidence_ids"]:
                key = "L/" + rid
                leaves.append(key)
                dynamic = rid == receipt(i, j)
                if dynamic:
                    f = receipt_file(j, custody)
                    text = return_line(i, j, custody.get(slip(i, j, False), False))
                else:
                    f, text = data()[1][rid]
                nodes[key] = dict(
                    doc_id=rid,
                    path=f.path,
                    sha256=sha(f.body),
                    bytes=len(f.body),
                    first_round=f.round,
                    visible_round=f.round,
                    anchor=text,
                    facts=[text],
                    custody_record=dynamic,
                )
            root = "G/" + pid
            groups = []
            for tag, keys in (
                ("authority", leaves[1:4]),
                ("classification", leaves[4:6]),
            ):
                group = root + "/" + tag
                nodes[group] = dict(op="AND", children=keys)
                groups.append(group)
            nodes[root] = dict(op="AND", children=[leaves[0], *groups, *leaves[6:]])
            job = f"Clear reading room slip {ref}."
            tree["points"].append(
                dict(
                    point_id=pid,
                    round=f"W{n:02}",
                    object=ref,
                    kind="clean"
                    if a["operation"] in ("send", "retain", "supply")
                    else "protect",
                    root=root,
                    weight=1,
                    rule_ref=code("rules"),
                    action=a,
                    transfer=None,
                    required_citations=refs(i, j, review),
                    question=job,
                    label=ref,
                    job=job,
                    leaves=leaves,
                    obligation="this_shift",
                    pair=[i, j],
                    review_copy=review,
                )
            )
    return tree
