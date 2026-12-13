"""Freeze an offline workspace, retaining build artifacts linked wholly within the tree."""
from collections import defaultdict
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import stat
import shutil
from tasks.c1.runstate import freeze

def checkout(source,destination):
    omitted=freeze(source,destination)
    groups=defaultdict(list)
    for relative in omitted:
        path=source/relative
        info=path.lstat()
        if stat.S_ISREG(info.st_mode) and info.st_nlink>1:
            groups[(info.st_dev,info.st_ino,info.st_nlink)].append(relative)
    restored=set()
    for (_,_,count),members in groups.items():
        if len(members)!=count:
            continue
        first=members[0]
        shutil.copy2(source/first,destination/first)
        for relative in members[1:]:
            os.link(destination/first,destination/relative)
        restored.update(members)
    return sorted(set(omitted)-restored)


HANDOVER = "harbor-freeze/3"


def checkout_paused(desk, destination):
    """Capture the daemon's view, including nested writable bind mounts."""
    paused = subprocess.check_output(["docker", "inspect", "-f", "{{.State.Paused}}", desk], text=True)
    if paused.strip() != "true":
        raise RuntimeError("A handover requires a paused desk")
    destination.parent.mkdir(parents=True, exist_ok=True)
    omitted = []

    def safe_member(member, target):
        try:
            return tarfile.data_filter(member, target)
        except (tarfile.LinkOutsideDestinationError, tarfile.AbsoluteLinkError, tarfile.SpecialFileError):
            omitted.append(str(Path(member.name)))
            return None

    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".handover-") as temporary:
        stage = Path(temporary) / "work"
        stage.mkdir()
        with subprocess.Popen(["docker", "cp", desk + ":/workspace/.", "-"], stdout=subprocess.PIPE) as copy:
            try:
                with tarfile.open(fileobj=copy.stdout, mode="r|*") as archive:
                    archive.extractall(stage, filter=safe_member)
                # Consume the archive's end padding before checking the producer.
                while copy.stdout.read(65536):
                    pass
            finally:
                copy.stdout.close()
            if copy.wait() != 0:
                raise RuntimeError("Docker could not archive the paused participant workspace")
        stage.rename(destination)
    return sorted(omitted)
