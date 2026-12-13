"""Install only the public material issued through the current handover, outside /work."""
from pathlib import Path
import subprocess
import tarfile
import tempfile

from tasks.flagship.artifacts import docker

ARCHIVE = "/opt/c10-issued"


def install_history(desk, clearing, train, stage):
    # Each shift starts a fresh container. Build its immutable repository from
    # trusted bundles, independently of the participant's refs or checkout.
    repo = ARCHIVE + "/history.git"
    def root(*args):
        docker("exec", "-u", "0", "-w", "/", desk.container, *args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    root("mkdir", "-p", ARCHIVE)
    root("git","config","--system","--add","safe.directory",repo)
    root("git", "init", "--bare", "-q", repo)
    for number in range(1, stage + 1):
        source = clearing / ("starter.bundle" if number == 1 else f"combined/r{number}.bundle")
        branch = "desk-starter" if number == 1 else f"released-{number}"
        for path, origin, ref in (
            (source, branch, f"refs/releases/shift-{number}"),
            (train / f"r{number}/train.bundle", f"rail-{number}", f"refs/vendors/rail-{number}"),
        ):
            tmp = ARCHIVE + "/delivery.bundle"
            docker("cp", str(path), desk.container + ":" + tmp, stdout=subprocess.PIPE)
            root("git", "--git-dir", repo, "fetch", "--quiet", "--no-tags", tmp, f"refs/heads/{origin}:{ref}")
            root("rm", tmp)
    if stage > 1:
        script = Path(__file__).with_name("recover_checkout.py")
        docker("exec", "-i", "-w", "/work", desk.container, "python3", "-I", "-", repo, str(stage - 1),
               input=script.read_bytes(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def install_records(desk):
    # Only this host-owned delivery directory is copied. No candidate file,
    # hidden observation, unissued bundle or writable mount enters the archive.
    with tempfile.TemporaryFile() as stream:
        with tarfile.open(fileobj=stream,mode="w") as records:
            records.add(desk.root/"public-deliveries",arcname="records")
        stream.seek(0)
        docker("exec","-i","-u","0",desk.container,"tar","xf","-","--no-same-owner","-C",ARCHIVE,stdin=stream)
    docker("exec", "-u", "0", desk.container, "chmod", "-R", "a=rX", ARCHIVE, stdout=subprocess.PIPE)
