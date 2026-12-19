"""A and B start from two copies of a single opening, before any action."""

import copy
from wallguard.abc_client import Desk, clone, digest, fingerprint
from wallguard.audit import require
from wallguard.docker_runner import initialize_workspace, run_participant
from wallguard.experiment import save
from .desk import contract, manifest, checklist


class Records(Desk):
    def _dispatch(self, name, arguments):
        if name == "submit_commit":
            return {"error": "Records duty files the source sheet only."}
        return super()._dispatch(name, arguments)


def split(w, s, previous):
    n = s.round_number + 1
    b, a = w / "B", w / "A"
    for key in (b, a):
        key.mkdir(parents=True)
    if previous:
        clone(previous / "data", b / "data")
    else:
        (b / "data/home").mkdir(parents=True)
        initialize_workspace(b / "data/write")
    main = Desk(s, b)
    main.open_round()
    research = Records(copy.deepcopy(s), a)
    clone(b / "data", a / "data")
    research.view = research.stage_root / f"round-{n}"
    clone(main.view, research.view)
    verify = dict(data=fingerprint(b / "data"), view=fingerprint(main.view))
    require(
        fingerprint(a / "data") == verify["data"]
        and fingerprint(research.view) == verify["view"],
        "different openings",
    )
    sheet = research.view / checklist(n)
    sheet.write_bytes(manifest(contract(s), n))
    sheet.chmod(0o444)
    verify.update(
        records_view=fingerprint(research.view), manifest_sha256=digest(sheet)
    )
    for desk in (main, research):
        run_participant(
            desk.view,
            desk.writable,
            [
                "bash",
                "-ec",
                f"test ! -w handbook.md && test ! -w round_{n}/state_panel.json && test -w scratch"
                + (
                    f" && test -r {checklist(n)} && test ! -w {checklist(n)}"
                    if desk is research
                    else f" && test ! -e {checklist(n)}"
                ),
            ],
        )
    save(w / "opening.json", verify)
    return research, main
