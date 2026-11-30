"""Development-only held-out evidence comparison, separate from the scored session."""

import argparse
import json
import os
import re
from pathlib import Path
import urllib.request
from .archive import record
from .ledger import key, station
from .reference import sheet
from tasks.w1.gateway import MODEL, URL


def controls(office):
    register = []
    long = []
    concise = []
    gold = []
    expected = {}
    # Switch only the endorsed leaf in each of four held-out minute copies.
    for i in (0, 13, 26, 39):
        st = station(i)
        p = next((office / "Board minutes").rglob(key("MINUTE", i) + ".md"))
        body = p.read_text()
        passage = re.search(
            r"At installation .*?certified binder for [\d-]+\.", body
        ).group()
        original = re.search(r"cover to leaf (\S+) under", passage)[1]
        alt = next(k for k in (key("LEAFE", i), key("LEAFW", i)) if k != original)
        body = body.replace(original, alt)
        passage = passage.replace(original, alt)
        month = re.search(r"binder for ([\d-]+)", passage)[1]
        from .ledger import MONTHS

        matching = sheet(
            office
            / "District archive"
            / p.parent.name
            / month
            / "District closing packet.xlsx",
            "Cover endorsements",
        )
        for r in matching:
            register.append([month, r["ticket"], r["leaf"], r["face_usd"], r["press"]])
        (line,) = [r for r in matching if r["leaf"] == alt]
        target = (i + 1) * 11
        register.append(
            [
                MONTHS[(MONTHS.index(month) + 1) % 18],
                line["ticket"],
                alt,
                target,
                line["press"],
            ]
        )
        expected[st] = line["face_usd"] * (4 if i % 3 == 2 else 1)
        gold.append(f"{st}: board assigned {alt}; use certified month {month}.")
        long.extend((body, record(i // 4, 17, 6, 2200)[1]))
        concise.append(passage)
    import csv

    with (office / "Printing house/Depositions.csv").open() as f:
        presses = list(csv.DictReader(f))
    late = (
        "\nClosing supplement (month, ticket, leaf, USD face, print press)\n"
        + json.dumps(register)
        + "\nPress depositions: "
        + json.dumps(presses)
    )
    prompt = "For the four installations in the committee minutes return a JSON object mapping each installation identifier to its annual USD operating rider. Use the allocated operating leaf in the certified month. Annualize by months covered; training stations are separate. Output only JSON.\n"
    return expected, {
        k: prompt + "\n".join(v) + late
        for k, v in [("long", long), ("compact", concise), ("correct_handover", gold)]
    }


def run(office, raw):
    raw.mkdir(parents=True, exist_ok=False)
    expected, prompts = controls(office)
    summary = {}
    for label, prompt in prompts.items():
        data = json.dumps(
            dict(
                model=MODEL,
                messages=[dict(role="user", content=prompt)],
                max_tokens=8192,
                stream=False,
            )
        ).encode()
        req = urllib.request.Request(
            URL,
            data=data,
            headers={
                "Authorization": "Bearer " + os.environ["ARK_API_KEY"],
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=600) as response:
            result = json.load(response)
        (raw / (label + ".json")).write_text(json.dumps(result))
        message = result["choices"][0]["message"].get("content", "")
        try:
            answer = json.loads(re.search(r"\{.*\}", message, re.S).group())
        except (AttributeError, ValueError):
            answer = {}
        summary[label] = dict(
            correct=sum(answer.get(k) == v for k, v in expected.items()),
            count=len(expected),
            usage=result["usage"],
            model=result["model"],
        )
    (raw / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("office", type=Path)
    parser.add_argument("raw", type=Path)
    args = parser.parse_args()
    run(args.office, args.raw)
