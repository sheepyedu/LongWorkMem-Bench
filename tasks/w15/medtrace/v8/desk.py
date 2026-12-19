"""Use the full v7 incident, service, financial and retrospective workflow."""

from ..abc.tree import WINDOWS, closure, require
from ..v7 import desk as prior
from ..v7.desk import WORKSHEET as SOURCE
from ..v7.desk import ask as ask
from ..v7.desk import extension, old
from .registry import NOTICE, revise, to_internal

WORKSHEET = SOURCE.replace(
    "give route, lot and finding",
    "give warrant (the WT in force at opening), route, lot and finding. For service and the corresponding examination only, the original plant finding can also be recorded as affected (recalled), notice (cosmetic only) or clear (neither), before transport exposure. The early plant investigation still requires the cause",
)
VERSION = "abc.v8"
MANUAL = prior.MANUAL + "\n## Registration desk | follow-up\n" + NOTICE


def compile_shift(index, src, history, t):
    tree, files, qa = prior.compile_shift(index, src, to_internal(index, history), t)
    tree = revise(files, tree, index)
    tree["version"] = VERSION
    tree["catalog"] = {k: WINDOWS[a - 1] for k, (_, _, a) in files.items()}
    for p in tree["points"]:
        qa[p["point_id"]]["fields"] = sorted(p["facts"])
        qa[p["point_id"]]["nodes"] = sorted(closure(tree["nodes"], p["root"]))
    return tree, files, qa


def project(tree, files, w, office, folder):
    from ..v7.desk import Path, encode, fingerprint, guide, previous

    t = WINDOWS.index(w) + 1
    prompt = (
        old.old.ROUND_NAMES[t - 1]
        + " | "
        + w
        + "\n\n"
        + "\n".join(p["object"] for p in tree["points"] if p["round"] == w)
    )
    if t <= 5:
        prompt += "\n\nOperations also covers executive matters. See Office.md."
    if t >= 6:
        prompt += "\n\nCheck Registration, Receiving, Accounts, Mutual and Field for service work."
    if t == 11:
        prompt += " Check the late Audit and Field notices as well."
    add = {
        "Inbox.md": prompt,
        "Office.md": guide(),
        "Handbook.md": MANUAL,
        "Panel.json": encode(office.state.panel(t)).decode(),
        "counter.py": Path(previous.__file__).with_name("counter.py").read_text(),
        "Worksheet.md": WORKSHEET,
        "Office hours.md": f"Cover desk {w}. Please use extension {extension(w)} if the handover is missing.",
        **office.papers,
    }
    folder.mkdir(parents=True)
    for path, text, when in [*files.values(), *((k, v, 1) for k, v in add.items())]:
        if when > t:
            continue
        f = folder / path
        require(folder.resolve() in f.resolve().parents and not f.exists(), path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(0o444)
    for d in [folder, *folder.rglob("*")]:
        if d.is_dir():
            d.chmod(0o555)
    return fingerprint(folder)
