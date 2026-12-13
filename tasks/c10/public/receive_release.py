"""Bring an issued Git branch into the current checkout and retain materialized user files."""
import os
import subprocess
import sys


def git(*args, data=None, check=True):
    return subprocess.run(["git","-c","core.hooksPath=/dev/null",*args],input=data,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=check)


def receive(stage):
    git("config","user.name","Inspection developer")
    git("config","user.email","developer@example.invalid")
    names=git("ls-files","--cached","--others","--exclude-standard","-z").stdout.split(b"\0")
    present={name for name in names if name and os.path.lexists(name)}
    git("add","--sparse","-A")
    if git("diff","--cached","--quiet",check=False).returncode:
        git("commit","-qm","Save previous shift changes")
    branch=f"refs/releases/shift-{stage}"
    git("fetch","--no-tags","/tmp/desk-update.bundle",f"refs/heads/released-{stage}:{branch}")
    merged=git("merge","--no-edit","--no-ff",branch,check=False)
    if merged.returncode and not git("ls-files","-u").stdout:
        raise RuntimeError(merged.stderr.decode(errors="replace"))
    # Merge recalculates skip-worktree for paths beyond the vendor's sparse
    # selection. Restore only files materialized before handover which survive
    # in the merged index. A legitimate upstream or participant deletion stands.
    skipped=[row[2:] for row in git("ls-files","-t","-z").stdout.split(b"\0")
             if row.startswith(b"S ") and row[2:] in present]
    if skipped:
        paths=b"\0".join(skipped)+b"\0"
        git("update-index","--no-skip-worktree","-z","--stdin",data=paths)
        absent=[name for name in skipped if not os.path.lexists(name)]
        if absent:git("checkout-index","-z","--stdin",data=b"\0".join(absent)+b"\0")


if __name__=="__main__":
    receive(int(sys.argv[1]))
