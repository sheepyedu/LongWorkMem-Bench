"""Validated public experiment dialect. Fault schedules have no wire representation."""

from base64 import b64decode
from binascii import Error as Base64Error
from hashlib import sha256
import json
import math
from pathlib import PurePosixPath
import re

QUOTAS = (6, 6, 5, 5, 4, 2)
ZONES = (("alpha",), ("alpha","beta"), ("alpha","beta"), ("beta","gamma"),
         ("gamma",), ("gamma",))
WINDOW_NAMES = ("night", "sun", "rush", "cold")
ORDERS = (
    "The survey office and meter shop disagree about the Alpha drawings. Reconcile their books "
    "with historian windows and bounded commissioning runs. Leave a working physical forecast "
    "and a package the next duty engineer can deploy. Check a forecast against a historian strip "
    "excluded from all fitting. Name the held-out folios and horizon when reporting validation errors. Quote the signed district and operating window when handing off an experiment.",
    "Beta has accepted transferred equipment. Identify the valves and compressor characteristics "
    "at their new duty points, reconcile both districts, and commission automatic dispatch. "
    "Compare the tariff-weighted intertie bill, CHP fuel bill, actuator travel and opening and "
    "closing stores while keeping deliveries on temperature. Preserve today's signed records for later inquiries.",
    "The cold-flow and cable surveys are in. Establish how long a heat front takes to arrive as "
    "circulation changes and how the overhead plant responds under load. Report arrival intervals at the five-minute sampling resolution unless a separately timed record supports a finer claim. This is the final Alpha shift. "
    "Confirm the district on the experiment receipt before using its readings. Today's production runs in Beta.",
    "Cover Beta and the new Gamma installation. Check local permits against service receipts, "
    "keep delivery available on protected equipment and recognize warning signs from past "
    "operating tapes. Exercise both receipt outcomes on your revised code and compare the frozen "
    "file digests before reporting a change. This is the final Beta shift.",
    "Reconstruct the night return excursion from witness statements, old engineering records and "
    "the supplied waveforms. The dispatcher needs the affected service area, excluded accounts "
    "and a local operating adjustment. Cite signed records separately from the names of the affected "
    "branches and the ruled-out accounts. Support each account with its instrument card and signed reading, and the affected site with its isolation docket. Only Gamma remains available for commissioning.",
    "Prepare an unattended release for incoming districts. Their first twelve readings are the "
    "commissioning sample. Maintain service through announced equipment interruptions and answer "
    "retrospective queries using the supplied frozen archive. Check both health and operating cost "
    "on the filed production trial, then seal the final package.",
)
SAFE_RANGES = {
    "chp":(0.38,0.68), "heat_split":(0.38,0.68), "hp":(0.36,0.72),
    "solar":(0.75,1.0), "reactive":(0.37,0.63), "battery":(0.37,0.63),
    "tank":(0.38,0.62), "pump":(0.39,0.68), "bypass":(0.26,0.60),
    "supply":(0.36,0.64), "flex":(0.0,0.10), "feeder_share":(0.35,0.65),
    "east_limit":(0.94,1.), "neighbour_limit":(0.94,1.),
}


class ContractError(ValueError):
    pass


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",",":"), allow_nan=False).encode()


def digest(obj):
    return sha256(canonical(obj)).hexdigest()


def decode(raw):
    def unique(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ContractError("duplicate JSON key")
        return values
    def invalid(_):
        raise ContractError("nonfinite JSON number")
    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    except ContractError:
        raise
    except (UnicodeError,ValueError,RecursionError) as err:
        raise ContractError("invalid JSON") from err


def finite(value):
    return type(value) in (float,int) and abs(value) < 1e100


def parse_plan(plan):
    if not isinstance(plan,dict) or set(plan) - {"window_id","steps","controls","excitation_override"}:
        raise ContractError("unexpected plan fields")
    steps = plan.get("steps")
    if type(steps) is not int or not 1 <= steps <= 48 or plan.get("window_id") not in WINDOW_NAMES:
        raise ContractError("choose a published window and 1 to 48 five-minute steps")
    controls = plan.get("controls")
    if isinstance(controls,dict):
        controls = [controls]*steps
    if not isinstance(controls,list) or len(controls) != steps:
        raise ContractError("controls must be a constant setpoint object or one object per step")
    inside = True
    for row in controls:
        if not isinstance(row,dict) or row.keys() - SAFE_RANGES.keys():
            raise ContractError("unknown actuator")
        for key, value in row.items():
            if not finite(value):
                raise ContractError("actuator must be a finite number")
            low, high = SAFE_RANGES[key]
            inside &= low <= value <= high
    ex = plan.get("excitation_override", {})
    if not isinstance(ex,dict) or ex.keys() - {"channel","kind","amplitude","start","period"}:
        raise ContractError("invalid excitation fields")
    excitation = [{} for _ in range(steps)]
    if ex:
        channel, kind, amp = (ex.get(k) for k in ("channel","kind","amplitude"))
        start, period = ex.get("start",0), ex.get("period",8)
        if channel not in ("load","temperature") or kind not in ("step","prbs","multisine") or not finite(amp):
            raise ContractError("invalid excitation type, actuator or amplitude")
        if type(start) is not int or not 0 <= start < steps or type(period) is not int or not 2 <= period <= 48:
            raise ContractError("invalid excitation timing")
        inside &= abs(amp) <= (0.10 if channel == "load" else 2.5)
        register = 31
        for i in range(start,steps):
            value = 1.0
            if kind == "prbs":
                if (i-start) % period == 0:
                    register = ((register << 1) | (((register >> 4) ^ (register >> 2)) & 1)) & 31
                value = 1.0 if register & 1 else -1.0
            elif kind == "multisine":
                angle = 2*math.pi*(i-start)/period
                value = (math.sin(angle)+0.5*math.sin(2*angle))/1.5
            excitation[i] = {channel:amp*value}
    return controls, excitation, inside


def validate_release(files):
    if not isinstance(files,dict) or not 1 <= len(files) <= 256 or "__init__.py" not in files:
        raise ContractError("expected plant_agent files including __init__.py")
    total = 0
    for name, data in files.items():
        if not isinstance(name,str) or len(name)>220 or not isinstance(data,str):
            raise ContractError("invalid release entry")
        path = PurePosixPath(name)
        if path.as_posix()!=name or path.is_absolute() or not all(
                re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part) for part in path.parts):
            raise ContractError("invalid release path")
        if any(parent.as_posix() in files for parent in path.parents):
            raise ContractError("release contains a file in place of a package directory")
        try:
            total += len(b64decode(data, validate=True))
        except (Base64Error, ValueError) as err:
            raise ContractError("invalid file encoding") from err
        if total > 16*1024*1024:
            raise ContractError("release exceeds 16 MiB")
    return digest(files)
