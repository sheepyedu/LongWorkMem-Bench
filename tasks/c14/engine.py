"""Start the nonprivileged, networkless worker and publish bounded diagnostics."""

from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess

from .common import ContractError, ROOT, load, run, write_json


IMAGE = "siliconeco-physical:dev"
USER_ID = 1000
DOCKER = shutil.which("docker") or "docker"


def system_disk(path):
    path = Path(path).resolve()
    if "mount-data" in path.parts or path.parts[:2] == ("/", "mnt"):
        raise ContractError("path", "SiliconECO requires system disk storage")
    return path


def mount(source, destination, *, write=False):
    source = system_disk(source)
    if "," in str(source):
        raise ContractError("path", "A container mount path contains an unsupported comma")
    return ["--mount", f"type=bind,source={source},target={destination}" + ("" if write else ",readonly")]


def name_for(prefix, location):
    return f"siliconeco-{prefix}-{sha256(os.fsencode(location)).hexdigest()[:16]}"


def remove_container(name):
    subprocess.run([DOCKER, "rm", "-f", name], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=False, timeout=25)


def base_container(name, image=IMAGE, memory="12g"):
    return [DOCKER, "run", "--rm", "--name", name, "--label", "benchmark=siliconeco-c14",
            "--network", "none", "--read-only", "--user", f"{USER_ID}:{USER_ID}",
            "--pids-limit", "512", "--memory", memory,
            "--tmpfs", "/tmp:rw,exec,nosuid,nodev,mode=1777,size=1280m"]


class Worker:
    def __init__(self, case, pdk, archive_root, image=IMAGE):
        self.case = system_disk(case)
        self.pdk = system_disk(pdk)
        self.archive_root = system_disk(archive_root)
        self.image = image

    def __call__(self, action, number, job, opts):
        out = job / "output"
        out.mkdir(exist_ok=True)
        os.chown(out, USER_ID, USER_ID)
        (job / "args.json").write_text("{}\n")
        write_json(job / "args.json", opts)
        (job / "args.json").chmod(0o644)
        name = name_for(action, job)
        binds = [
            *mount(ROOT.parent, "/bench/tasks"),
            *mount(self.case, "/case"),
            *mount(self.pdk, "/opt/pdk/sky130"),
            *mount(job, "/job"),
            *mount(out, "/job/output", write=True),
        ]
        option = []
        if (self.archive_root / "sealed" / "B0-layout.json").is_file():
            binds += mount(self.archive_root / "sealed", "/manufacturing")
            option = ["--sealed", "/manufacturing"]
        command = [
            *base_container(name, self.image), *binds, "--workdir", "/bench",
            self.image, "setpriv", "--no-new-privs", "python3", "-m", "tasks.c14.worker",
            action, str(number), *option,
        ]
        timeout = 1600 if action == "verify" else 585
        try:
            run(command, job, timeout=timeout, output=job / "container.log")
        finally:
            remove_container(name)
        response = load(out / "worker.json")
        if response.get("worker_error"):
            raise ContractError(response["worker_error"], response.get("message", "EDA job failed"))
        if action == "sim" or action == "synth-sta":
            self._publish(action, job)
            response["report_dir"] = f"/workspace/reports/{job.name}"
        return response

    def _publish(self, action, job):
        base = self.archive_root / "workspace" / "reports"
        if base.is_symlink():
            raise ContractError("path", "The public reports directory must be a real directory")
        target = base / job.name
        target.mkdir(parents=True, exist_ok=False)
        for path in (job / "output").rglob("*"):
            permit = {".rpt", ".json"} if action == "synth-sta" else {".csv", ".vcd"}
            if path.is_file() and not path.is_symlink() and path.suffix in permit and path.name != "mapped.json":
                relative = path.relative_to(job / "output")
                dest = target / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
