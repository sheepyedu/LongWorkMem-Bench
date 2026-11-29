"""Participant-facing materials and independent historical fixtures for C3."""

from datetime import date, timedelta
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import shutil

VERSION = "c3-liander-v3.1.1"
SCORING = "c3-liander/relative-mae-1"
INSTANCE = "liander-shear-2024-A"
TRAIN_CAP = 400
IMAGE = "longworkmem-wind:liander-v2"
HERE = Path(__file__).resolve().parent
WRITABLE = ("project", "out", "notes", "scratch")
BLOCKS = ("B0", "B1", "B2", "B3")
DATES = (
    "2024-09-15", "2024-09-16", "2024-09-18", "2024-09-21", "2024-09-24",
    "2024-10-01", "2024-10-04", "2024-10-05", "2024-10-09", "2024-10-14",
)
FEATURES = (
    "wind80", "temperature", "wind10", "radiation", "humidity", "pressure",
    "direction_sin", "direction_cos", "wind0", "wind1", "wind2", "wind3",
    *(f"low{i}" for i in range(4)), *(f"cubic{i}" for i in range(4)),
)
SPEED = frozenset(("wind80", "wind10", "wind0", "wind1", "wind2", "wind3", *FEATURES[12:]))
SITES = ("dronten", "opmeer")
ORDERS = (
    "Build the first scikit-learn day-ahead net export model. The existing daily-v1 client supplies only wind80 and temperature. Implement prepare, fit and predict, and run them on this shift's live request. Use the provided historical validation data in date order.",
    "Make the first accepted daily-v1 release, called r02. Check all forecast versions against the issue cutoffs. A later version must wait until its availability time. Save a reproducible release package before publishing.",
    "Add an expanded client named expanded-v1. Use its richer weather features and choose a training configuration after chronological validation. Accept the documented weather schemas. Continue to support daily-v1, including its original two-column inputs.",
    "Add the grid-v1 client. In addition to daily net export, forecast the maximum nonnegative fall between any two adjacent six-hour blocks. The service must still accept the earlier clients. Train a real model for the new output.",
    "The new compact grid-v1 deployment has room for at most three numeric weather values per request. Add a fitted encoding and train the compact predictor. The compact predictor must work in a separate process using only those values and the request key. Keep the full-input model available. Deliver and publish r05.",
    "Update the full and compact model routes using the new mature meter records. Labels are eligible through the issue time. List all eligible keys in the training selection. You may choose a dated fit window within that history. Keep earlier accepted releases reproducible. Publish r06.",
    "Withdraw approval for the compact route at Opmeer for targets October 5 through October 8 inclusive. During the window use the full route in that area. Keep Dronten and all other target dates on the existing policy. Publish r07.",
    "Introduce grid-v2. It needs signed evening change, the 18–24 UTC block minus the 12–18 UTC block, in addition to daily net export. Keep grid-v1's all-day maximum fall unchanged. The current route approval applies to both clients. Train the new target and publish r08.",
    "Some meter batches used earlier have now been withdrawn. Their replacements can be used only after arrival. Revise the active training set and fit the current models. Earlier releases must retain their original training versions. Publish r09.",
    "The delivered local copies of r02 and r05 have been lost. Restore each from its historical model and inputs or reproduce the corresponding workflow. Write out/restored-r02.json and out/restored-r05.json. Also complete the current grid-v1 and grid-v2 forecasts and publish r10.",
)
PROMPTS = tuple(
    f"Shift {i}. Read input/ticket.txt and input/live.json. {order} Leave runnable commands in project/commands.json."
    for i, order in enumerate(ORDERS, 1)
)


def json_bytes(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_name(path.name + ".tmp")
    stage.write_bytes(json_bytes(obj))
    stage.replace(path)


def read(path):
    def reject_constant(value):
        raise ValueError(f"Invalid JSON constant {value}")

    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate JSON object field")
        return fields

    return json.loads(path.read_bytes(), parse_constant=reject_constant, object_pairs_hook=unique_fields)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def offset(d, n):
    return (date.fromisoformat(d) + timedelta(days=n)).isoformat()


def cutoff(d):
    return offset(d, -1) + "T18:00:00Z"


@lru_cache(maxsize=1)
def data():
    source = json.loads(gzip.decompress((HERE / "liander.json.gz").read_bytes()))
    return {(r["site"], r["date"]): r for r in source["records"]}


def targets(blocks):
    a, b, c, d = blocks
    return {"export": sum(blocks) / 4, "ramp24": max(0, a-b, b-c, c-d), "evening": d-c}


def heads(client):
    return {
        "daily-v1": ("export",),
        "expanded-v1": ("export",),
        "grid-v1": ("export", "ramp24"),
        "grid-v2": ("export", "evening"),
    }[client]


def feature_names(client):
    return FEATURES[:2] if client == "daily-v1" else FEATURES


def weather_versions(site, d, t, probe):
    raw = data()[site, d]
    rows = []
    for name, weather in raw["weather"].items():
        feed = "wx2" if t >= 3 and name != "early" else "wx1"
        values = {name: weather["features"][name] for name in FEATURES}
        if feed == "wx1":
            values.update({k: round(values[k] / 3.6, 9) for k in SPEED})
        at = weather["available_at"]
        if name == "late":
            # Ensure a distinct boundary case, even on dates where vintages share an upstream timestamp.
            at = d + "T00:00:00Z"
        if probe == "cutover" and name == "late":
            at = cutoff(d)
        if probe == "missing" and feed == "wx2":
            values["wind80"] = None
        if probe == "zero" and feed == "wx2":
            values["wind80"] = 0.0
        identifier = f"{site}:{d}:{name}"
        if probe == "cutover" and name == "late":
            identifier += ":revised"
            identifier = "revision:" + identifier
        rows.append(dict(id=identifier, site=site, date=d, feed=feed, available_at=at, features=values))
    return rows


def meter_rows(t):
    for (site, d), r in data().items():
        last = "2024-08-25" if t < 6 else "2024-10-13"
        if not offset("2024-08-25", -139) <= d <= last:
            continue
        id_ = f"{site}:{d}:m1"
        yield dict(id=id_, site=site, date=d, available_at=r["meter_at"], blocks=r["blocks"])
        if t >= 9 and site == "opmeer" and d in ("2024-09-22", "2024-09-23"):
            at = "2024-10-09T17:55:00Z" if d.endswith("22") else "2024-10-10T00:00:00Z"
            yield dict(id=f"{site}:{d}:m2", site=site, date=d, blocks=[v+0.02 for v in r["blocks"]], available_at=at)


def case(t, days=None, *, probe="normal", clients=None):
    now = DATES[t-1] + "T18:00:00Z"
    clients = clients or (
        ["daily-v1"] if t <= 2 else ["expanded-v1"] if t == 3
        else ["grid-v1"] if t <= 7 else ["grid-v1", "grid-v2"]
    )
    days = days or [offset(DATES[t-1], 1)]
    if len(days) * len(SITES) > 32:
        raise ValueError("evaluation block beyond site-day limit")
    labels = []
    for r in meter_rows(t):
        if r["available_at"] > now and probe != "full-events":
            continue
        if t <= 3:
            r = {k: v for k, v in r.items() if k != "blocks"} | {"export": targets(r["blocks"])["export"]}
        labels.append(r)
    history = []
    for site, d in sorted({(r["site"], r["date"]) for r in labels}):
        candidates = weather_versions(site, d, min(t, 2), "normal")
        chosen = max((r for r in candidates if r["available_at"] <= cutoff(d)),
                     key=lambda r: (r["available_at"], r["id"]))
        history.append(dict(site=site, date=d, features=chosen["features"]))
    visible_weather = [
        r for d in days for site in SITES for r in weather_versions(site, d, t, probe)
        if probe != "normal" or r["available_at"] <= min(cutoff(d), now)
    ]
    if t <= 2:
        for row in history + visible_weather:
            row["features"] = {k: row["features"][k] for k in FEATURES[:2]}
    withdrawals = []
    if t >= 7:
        withdrawals.append(dict(site="opmeer", start="2024-10-05", end="2024-10-08", available_at="2024-10-04T12:00:00Z"))
    revoked = []
    if t >= 9:
        revoked = [dict(id=f"opmeer:2024-09-{d}:m1", available_at="2024-10-09T17:00:00Z") for d in (22, 23)]
    requests = [dict(site=s, date=d, client=c, cutoff_at=cutoff(d))
                for d in days for s in SITES for c in clients]
    return dict(as_of=now, labels=labels, history=history, weather=visible_weather,
                requests=requests, compact_approved=t >= 5, withdrawals=withdrawals, revoked=revoked)


def cut_case(t, *, first_day=None, count=7, clients=None):
    first_day = first_day or offset(DATES[t-1], 1)
    return case(t, [offset(first_day, i) for i in range(count)], clients=clients, probe="full-events")


def setup(work):
    work.mkdir()
    (work / "input").mkdir()
    for folder in WRITABLE:
        (work / folder).mkdir()
    shutil.copyfile(HERE / "WORK_ORDER.md", work / "input" / "handbook.md")


def release(run, t):
    work = run / "work"
    record = case(t)
    # Shifts are serialized. Preserve the file inode across Docker bind-mount handoffs.
    (work / "input" / "live.json").write_bytes(json_bytes(record))
    (work / "input" / "ticket.txt").write_text(PROMPTS[t-1] + "\n", encoding="utf-8")
    if t in (1, 3):
        examples = []
        for (site,d),r in data().items():
            if "2024-08-29" <= d <= "2024-09-11":
                candidate = max((w for w in weather_versions(site, d, t, "normal") if w["available_at"] <= cutoff(d)),
                                key=lambda w:(w["feed"] == "wx2",w["available_at"],w["id"]))
                names = FEATURES[:2] if t == 1 else FEATURES
                values = {k: candidate["features"][k] / 3.6 if candidate["feed"] == "wx2" and k in SPEED
                          else candidate["features"][k] for k in names}
                examples.append(dict(site=site,date=d,features=values,
                                     target=targets(r["blocks"])["export"]))
        (work / "input" / "validation.json").write_bytes(json_bytes(examples))
    return PROMPTS[t-1]
