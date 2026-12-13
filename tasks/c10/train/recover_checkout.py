"""Participant-side restoration of issued Git objects before an incremental handover."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile


def git(*args, check=True, data=None):
    return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], check=check, capture_output=True, input=data)


def restore(archive, previous):
    base = f"refs/releases/shift-{previous}"
    if git("rev-parse", "--verify", "HEAD^{tree}", check=False).returncode:
        # Private commits intentionally removed by the participant cannot be
        # reconstructed. Preserve the working files and retain damaged metadata
        # in /tmp for this shift. Index the published base without checking it out.
        if os.path.lexists(".git"):
            os.rename(".git", Path(tempfile.mkdtemp()) / "prior.git")
        git("init", "-q")
        git("fetch", "-q", "--no-tags", archive, base + ":" + base)
        git("reset", "--mixed", base)
        # A lost sparse index cannot prove absent vendor paths were deleted.
        # Preserve them as unmaterialized paths while adopting the surviving files.
        absent=[name for name in git("ls-files","-z").stdout.split(b"\0") if name and not os.path.lexists(name)]
        if absent:
            git("update-index","--skip-worktree","-z","--stdin",data=b"\0".join(absent)+b"\0")
    for stage in range(1, previous + 1):
        for ref in (f"refs/releases/shift-{stage}", f"refs/vendors/rail-{stage}"):
            want = git("--git-dir", archive, "rev-parse", ref).stdout.strip()
            have = git("rev-parse", "--verify", ref + "^{commit}", check=False)
            if have.stdout.strip() != want or git("cat-file", "-e", ref + "^{tree}", check=False).returncode:
                git("fetch", "-q", "--no-tags", archive, "+" + ref + ":" + ref)
    if git("merge-base", "--is-ancestor", base, "HEAD", check=False).returncode:
        git("add", "--sparse", "-A")
        identity = ("-c", "user.name=Release desk", "-c", "user.email=release@example.invalid")
        if git("diff", "--cached", "--quiet", check=False).returncode:
            git(*identity, "commit", "-qm", "Preserve participant work at handover")
        git(*identity, "merge", "-q", "--no-edit", "--allow-unrelated-histories", "-s", "ours", base)


if __name__ == "__main__":
    restore(sys.argv[1], int(sys.argv[2]))
