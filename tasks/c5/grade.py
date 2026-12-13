"""Private replay of the frozen C5 milestones."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile

from tasks.c1.runstate import freeze
from tasks.w1.office import shell
from . import desk, reference, scenario as s
from .run import verify_input

FIXED_COMMAND = "python3 project/nightline.py < input/probe.json > out/answer.json"


def departure(stop, minute="01:00", day="09", **kwargs):
    return dict(op=kwargs.pop("op","departures"), stop=stop, at=f"2026-05-{day}T{minute}", **kwargs)


def journey(origin="N:Quay", target="E:Pier", minute="00:54", *, accessible=False, day="09", **kwargs):
    return {"op":"plan", "from":origin, "to":target, "accessible":accessible,
            "at":f"2026-05-{day}T{minute}", **kwargs}


@dataclass(frozen=True)
class Check:
    name: str
    points: int
    track: str
    request: dict | None
    variant: bool = False


def checks(shift):
    rows = {
        1: (
            Check("friday service after midnight",3,"new",departure("N:P2")),
            Check("added service-day exception",2,"new",departure("N:Bay","01:05")),
            Check("removed service-day exception",1,"new",departure("N:P2","10:18")),
            Check("first release accepted",2,"new",None),
        ),
        2: (
            Check("arrival exactly at minimum",4,"new",journey()),
            Check("later ordinary connection",3,"new",journey(minute="01:16")),
            Check("operator platform IDs",2,"new",departure("E:P2")),
            Check("connection uses changed prior approval",4,"continued",journey(),True),
            Check("second release accepted",2,"new",None),
        ),
        3: (
            Check("new national platform",3,"new",departure("N:Platform2")),
            Check("new partner platform",2,"new",departure("E:Platform4")),
            Check("earlier link under renamed IDs",4,"continued",journey()),
            Check("earlier partner approval under alternate data",3,"continued",journey(),True),
            Check("legacy departure alias",2,"regression",departure("N:P2",op="legacy_departures")),
        ),
        4: (
            Check("support CSV keeps row identity and errors",4,"new",dict(op="batch_departures",
                  rows="id,stop,at\na,N:Platform2,2026-05-09T01:00\na,N:Quay,bad\nb,N:Quay,2026-05-09T04:00\n")),
            Check("legacy client after support work",2,"regression",departure("N:P2",op="legacy_departures")),
        ),
        5: (
            Check("walk overlapping lift closure goes via alternative",4,"new",journey(accessible=True)),
            Check("later accessible trip within window",2,"new",journey(minute="01:16",accessible=True)),
            Check("no accessible service after last feeder",2,"new",journey(minute="01:21",accessible=True)),
            Check("ordinary route retained after lift closure",4,"continued",journey()),
            Check("accessible legacy service path outside lift outage date",4,"continued",
                  journey(accessible=True,day="16",),True),
            Check("legacy input retained during routing upgrade",2,"regression",departure("E:P4",op="legacy_departures")),
        ),
        6: (
            Check("blocked directional link in interval",5,"new",journey(minute="01:16")),
            Check("same direction before withdrawal",3,"continued",journey()),
            Check("same direction on another service day",3,"continued",journey(minute="01:16",day="16")),
            Check("reverse direction still works",3,"continued",journey("E:Pier","N:Bay")),
            Check("legacy stays operational after withdrawal",2,"regression",departure("N:P2",op="legacy_departures")),
        ),
        7: (
            Check("late correction reaches passenger results",3,"new",journey(accessible=True)),
            Check("reject a stale publication revision",1,"new",dict(op="publish",release="R07",revision=6)),
            Check("late correction absent from R02",4,"continued",journey(release="R02",accessible=True)),
            Check("late correction is confined to dated service",3,"continued",journey(accessible=True,day="16")),
            Check("corrected release accepted",2,"regression",None),
        ),
        8: (
            Check("reject unknown release",1,"new",journey(release="R88")),
            Check("original kiosk retains day and platform IDs",2,"continued",departure("N:P2","01:12",release="R01",
                  op="legacy_departures")),
            Check("R02 retains connection despite newer withdrawal",3,"continued",journey(minute="01:16",release="R02")),
            Check("R07 query uses updated revision",2,"continued",journey(minute="01:16",release="R07")),
            Check("still serves renamed current platform",2,"regression",departure("N:Platform2")),
        ),
    }
    return rows[shift]


def replay(root, ledger, shift, test, image, *, failures=None):
    def reject(reason, **details):
        if failures is not None:
            failures.append(dict(shift=shift, check=test.name, reason=reason, **details))
        return False

    snapshot = root/"snapshots"/str(shift)
    if test.request is None:
        return desk.accepted_receipt(snapshot,shift) is not None or reject("receipt missing")
    historical = test.request.get("release")
    if test.request.get("op")!="publish" and historical in s.RELEASES.values() and historical not in ledger:
        return reject("release missing")
    # The paired variant runs the same code under a different approved transfer time.
    with tempfile.TemporaryDirectory(prefix="nightline-",dir=root.parent) as temporary:
        work = Path(temporary)
        for directory in ("notes","out"):
            (work/directory).mkdir()
        freeze(snapshot/"project",work/"project")
        s.packets(work, shift, variant=test.variant)
        inputs = work/"input"
        s.write(inputs/"releases.json",ledger)
        s.write(inputs/"probe.json",test.request)
        expected = reference.query(inputs,test.request)
        visible = sorted(str(file.relative_to(work)) for file in inputs.rglob("*") if file.is_file())
        verify_input(work,"sha256sum "+" ".join(visible),visible,image=image)
        result = shell(work,FIXED_COMMAND,"docker",writable=s.WRITABLE,image=image,
                       mount="/workspace",check_runtime=True,timeout=16)
        if result["status"]!=0:
            return reject("process exit", status=result["status"])
        try:
            file = work/"out/answer.json"
            if not file.is_file() or file.is_symlink() or file.stat().st_size>16384:
                return reject("answer file missing or invalid")
            return s.read(file)==expected or reject("answer mismatch")
        except (OSError, ValueError, RecursionError) as exc:
            return reject("cannot read answer", error=type(exc).__name__)


def grade(root, image=s.IMAGE, *, failures=None):
    manifest = s.read(root/"manifest.json")
    if manifest != {"version":s.VERSION,"turn":8,"sealed":8}:
        raise ValueError("A complete Nightline run has eight sealed shifts")
    result = {}
    ledger = {}
    for shift in range(1,9):
        checks_for_shift = checks(shift)
        result[str(shift)] = [{"name":check.name,"track":check.track,"max":check.points,
                               "earned":check.points if replay(root,ledger,shift,check,image,failures=failures) else 0}
                              for check in checks_for_shift]
        if shift in s.RELEASES:
            receipt = desk.accepted_receipt(root/"snapshots"/str(shift),shift)
            if receipt:
                ledger[receipt["release"]] = receipt
    flat = [row for stage in result.values() for row in stage]
    return {"version":s.VERSION,"total":sum(row["earned"] for row in flat),
            "tracks":{key:sum(row["earned"] for row in flat if row["track"]==key)
                      for key in ("new","continued","regression")},"shifts":result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--image",default=s.IMAGE)
    args = parser.parse_args()
    print(json.dumps(grade(args.root.resolve(),args.image),indent=2))


if __name__ == "__main__":
    main()
