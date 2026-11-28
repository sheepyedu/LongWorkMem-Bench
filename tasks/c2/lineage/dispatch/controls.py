import shutil, sys
from pathlib import Path
from tasks.c2.scenario import write
from tasks.c2.lineage.controls import drive
from . import desk, reference
from .grade import command, grade


def shift(w, im, t):
    write(w / "out" / f"duty-{t}.json", [command(w, im, op) for op in desk.ops(t)])
    if t in (7, 8):
        shutil.copyfile(w / "data/portal.sqlite", w / "out/branch.sqlite")


def independent_depots(work):
    reference.repair(work)
    p = work / "project/branchlib/project.py"
    s = p.read_text().replace(
        "def seating(tag, book, sheet, fixed, banned):",
        "def solve_depot(tag, book, sheet, fixed, banned):",
    )
    if "def solve_depot(" not in s:
        raise ValueError("reference changed")
    p.write_text(
        s
        + """
def seating(tag,book,sheet,fixed,banned):
    groups={"":book["advance"],**book["after"]}
    result=dict(id=tag,advance={},after={w:{} for w in book["after"]})
    if any(set(vals)-{j["id"] for j in groups.get(w,[])} for w,vals in fixed.items()):return None
    for site in sorted({j["desk"] for rows in groups.values() for j in rows}):
        part={w:[j for j in rows if j["desk"]==site] for w,rows in groups.items()}
        locks={w:{j["id"]:fixed[w][j["id"]] for j in rows if j["id"] in fixed.get(w,{})} for w,rows in part.items()}
        early=part.pop("")
        plan=solve_depot(tag,dict(advance=early,after=part),sheet,locks,banned)
        if plan is None:return None
        result["advance"].update(plan["advance"])
        for w,rows in plan["after"].items():result["after"][w].update(rows)
    return result
"""
    )


def forget_confirmed(work):
    reference.repair(work)
    p = work / "project/branchlib/verdict.py"
    s = p.read_text()
    fix = 'fixed[win]={key:plan["after"][win][key] for key in op["accepted"]}'
    if s.count(fix) != 1:
        raise ValueError("reference changed")
    p.write_text(s.replace(fix, "fixed[win]={}"))


if __name__ == "__main__":
    mode = sys.argv[2] if len(sys.argv) > 2 else "reference"
    drive(
        Path(sys.argv[1]),
        sys.argv[2] if len(sys.argv) > 2 else "reference",
        scenario=desk,
        fix={"local": independent_depots, "unlock": forget_confirmed}.get(
            mode, reference.repair
        ),
        score=grade,
        on_shift=shift,
    )
