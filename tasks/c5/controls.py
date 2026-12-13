"""Run complete reference, starter and intentionally broken author controls."""

import argparse
from pathlib import Path
import shutil

from tasks.w1.office import shell
from . import desk, grade, scenario as s
from .run import handover


def run(path, control):
    desk.init(path)
    work = path/"work"
    if control!="starter":
        shutil.copyfile(s.PUBLIC.parent/"reference.py",work/"project/nightline.py")
    if control=="global-withdrawal":
        program = work/"project/nightline.py"
        text = program.read_text().replace('if any(start<=at<end for start,end in scoped(self.withdrawals)):',
                                          'if self.withdrawals:')
        program.write_text(text)
    for shift in range(1,9):
        handover(work,shift)
        if shift in s.RELEASES:
            release = s.RELEASES[shift]
            result = shell(work, f"python3 project/nightline.py < input/publish.json > out/{release}.json",
                           "docker",writable=s.WRITABLE,image=s.IMAGE,mount="/workspace",check_runtime=True)
            if result["status"]!=0:
                raise RuntimeError(result)
        desk.seal(path)
    failures = []
    result = grade.grade(path, failures=failures)
    if failures:
        # These diagnostics belong to author controls only. Exclude queries,
        # expected answers, tool output and participant files.
        s.write(path / "control-failures.json", failures)
        if control == "reference":
            print("Nightline reference failures", failures, flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("control",choices=("reference","starter","global-withdrawal"))
    args = p.parse_args()
    result = run(args.directory.resolve(),args.control)
    print(result["total"],result["tracks"])
    if args.control=="reference":
        assert result["total"]==100, result
    elif args.control=="starter":
        assert result["total"]==0, result
    else:
        assert result["tracks"]=={"new":46,"continued":30,"regression":12}, result


if __name__ == "__main__":
    main()
