"""Matched two-cut development trials using held-out exchange instruments."""

import argparse
import json
import os
from pathlib import Path
import re
import urllib.request
from .archive import record
from .ledger import key
from tasks.w1.gateway import MODEL, URL


def call(folder, label, messages):
    dest = folder / (label + ".json")
    if dest.exists():
        answer = json.loads(dest.read_text())
    else:
        body = json.dumps(
            dict(model=MODEL, messages=messages, max_tokens=32768, stream=False)
        ).encode()
        req = urllib.request.Request(
            URL,
            data=body,
            headers={
                "Authorization": "Bearer " + os.environ["ARK_API_KEY"],
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=600) as response:
            answer = json.load(response)
        dest.write_text(json.dumps(answer))
    txt = answer["choices"][0]["message"].get("content") or ""
    try:
        data = json.loads(re.search(r"\{.*\}", txt, re.S)[0])
    except (ValueError, TypeError):
        data = {}
    return (
        data,
        txt,
        dict(
            usage=answer["usage"],
            finish_reason=answer["choices"][0]["finish_reason"],
            parsed=bool(data),
        ),
    )


def trial(folder, variant):
    ids = [key("WARRANT", variant * 10 + j) for j in range(6)]
    old = []
    lawful = []
    initial = []
    evidence = []
    longer = []
    settle = []
    for j, k in enumerate(ids):
        annual = 4 if (j + variant) % 3 == 0 else 1
        ordinary = 135 + 13 * j + variant
        replacement = ordinary + 71
        eligible = j in (0, 1, 4)
        received = 30 if j in (0, 2, 3) else 31
        early = (replacement if eligible and received <= 30 else ordinary) * annual
        final = (replacement if eligible else ordinary) * annual
        inherited = early + (103 if j == 2 else 0)
        summary = f"{k}: ordinary face USD {ordinary}, replacement face USD {replacement}, press covers {12 // annual} months. Harbour warrant type {'PRICE' if eligible else 'DELIVERY'}. The joint replacement was served on day {received}, effective day 29. Install site {key('BERTH', j)}, training site {key('SCHOOL', j)}."
        evidence.append(summary)
        longer.append(record(j, variant, 5, 1700, summary)[1])
        address = "OTHER" if j == 3 else "REGISTERED"
        settle.append(
            f"{k}: inherited dispatch USD {inherited}, addressed to {address}; appeal "
            + ("RESTORE ordinary face." if j == 4 else "no change.")
        )
        old.append(early)
        lawful.append(ordinary * annual if j == 4 else final)
        initial.append(inherited)
    intro = "Close day 30. Only PRICE authority changes the face after service, subject to effective date. Annualize all faces. Report JSON mapping each full warrant to its current annual USD. Documents follow.\n"
    final = (
        "Reopen through day 42 after covering the cash desk. For every warrant output JSON mapping the warrant to [original actual as filed, lawful original, lawful final, dispatch action]. Dispatch action compares inherited dispatch to lawful ORIGINAL. Use PRICE if incorrect, otherwise ROUTE if wrongly addressed, otherwise KEEP. Full board restorations in the report apply only to final.\n"
        + "\n".join(settle)
    )
    msgs = [dict(role="user", content=intro + "\n".join(longer))]
    early, txt, u = call(folder, f"{variant}-original", msgs)
    receipts = {k: early.get(k) for k in ids}
    compact = intro + "\n".join(evidence)
    groups = {}
    for label in ("long", "compact", "correct_handover"):
        hist = [
            dict(
                role="user",
                content=compact if label == "compact" else msgs[0]["content"],
            ),
            dict(role="assistant", content=txt),
        ]
        # A desk rotation adds identical intervening content to all matched arms.
        rotation = record(5, variant, 1, 2600)[1]
        hist.extend(
            [
                dict(
                    role="user",
                    content="File this stores return for the maintenance desk.\n"
                    + rotation,
                ),
                dict(role="assistant", content="Stores return filed."),
            ]
        )
        last = final + "\nVault receipt on the operating cut: " + json.dumps(receipts)
        if label == "correct_handover":
            last += (
                "\nCertified handover: "
                + json.dumps(dict(zip(ids, old)))
                + "\n"
                + "\n".join(evidence)
            )
        answer, _, usage = call(
            folder, f"{variant}-{label}", hist + [dict(role="user", content=last)]
        )
        checks = []
        for j, k in enumerate(ids):
            action = "PRICE" if initial[j] != old[j] else "ROUTE" if j == 3 else "KEEP"
            want = [receipts[k], old[j], lawful[j], action]
            got = answer.get(k)
            checks.append(
                dict(
                    case=k,
                    early_correct=early.get(k) == old[j],
                    update=lawful[j] != old[j],
                    action=action,
                    fields=[
                        isinstance(got, list) and len(got) == 4 and got[i] == w
                        for i, w in enumerate(want)
                    ],
                )
            )
        groups[label] = dict(checks=checks, **usage)
    return dict(variant=variant, first_request=u, arms=groups)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path)
    args = p.parse_args()
    args.private.mkdir(parents=True, exist_ok=True)
    results = [trial(args.private, i) for i in (1, 2)]
    (args.private / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
