"""Run the private symbolic workloads against a frozen OCI rebuild."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..plugins import stage_plugins
from .functional import run
from .fuzz_transport import Worker
from .intake import restore
from .import_journal import channel, command_with_channel
from .measure import resident_kib
from .oci import config
from .syscalls import audit_trace, traced_command, write_journal

ADAPTERS = ("query_worker","checkpoint_worker","import_trap","assumption_worker","calculus_worker","core_worker",
            "matrix_worker","poly_worker","simplify_worker","solver_worker","hotpath_worker","cpu_profile","rule_worker","plugin_worker","dossier_worker","archive_worker","bridge_worker","fuzz_worker","edge_worker","stability_worker")


def stage_rebuild(bundle,db,sid,build_dir,binaries):
    source = bundle/"submission"
    restore(db,sid,source)
    for relative,digest in binaries.items():
        path = Path(build_dir)/"artifacts"/relative
        with path.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest() != digest:
                raise ValueError("Clean-build artifact digest mismatch")
        target = source/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,target)
    return source


@contextmanager
def open_worker(runtime,image,db,sid,build_dir,binaries,errors,trace_dir,*,archives=None,bridge_packages=None):
    with TemporaryDirectory(prefix="c12-functional-") as tmp:
        bundle = Path(tmp)
        bundle.chmod(0o711)
        source = stage_rebuild(bundle,db,sid,build_dir,binaries)
        rootfs = bundle/"rootfs"
        subprocess.run(["cp","-a","--reflink=auto",image,rootfs],check=True)
        drivers = rootfs/"opt/c12-verifier"
        drivers.mkdir()
        stage_plugins(drivers/"legacy_plugins")
        if archives is not None:
            from .frozen import NAMES
            target = drivers/"frozen_v1"
            target.mkdir()
            for name in NAMES:
                path = archives/name
                if path.is_file() and not path.is_symlink():
                    shutil.copyfile(path,target/name)
        (drivers/"measurement-start").write_bytes(b"C12")
        for name in ADAPTERS:
            shutil.copyfile(Path(__file__).with_name(name+".py"),drivers/(name+".py"))
        subprocess.run(["/usr/bin/cc","-std=c11","-O2","-shared","-fPIC",
                        Path(__file__).with_name("cpu_sampler.c"),"-Wl,-Bstatic","-lunwind",
                        "-Wl,-Bdynamic","-llzma","-ldl","-o",drivers/"cpu_sampler.so"],
                       check=True)
        argv = ["/usr/bin/python3","-I","-S","/opt/c12-verifier/query_worker.py"]
        if bridge_packages is not None:
            if not sid.startswith(("c12-r1-round-","c12-r2-round-","c12-r3-round-")):
                raise ValueError("Baseline bridge is restricted to frozen intermediate deliveries")
            for pkg in ("sympy","mpmath"):
                shutil.copytree(bridge_packages/pkg,drivers/"hybrid"/pkg)
            argv.append("hybrid")
        cfg = config("verifier",rootfs,argv,
                     {"/workspace/submission":source},address_limit=4<<30)
        (bundle/"config.json").write_text(json.dumps(cfg))
        runner = [str(runtime),"--cgroup-manager=disabled","--root",str(bundle/"state")]
        traces = []
        current = None

        def command():
            nonlocal current
            current = "c12-queries-"+uuid4().hex
            trace = Path(trace_dir)/f"syscalls-{len(traces):04d}.trace"
            traces.append(trace)
            traced = traced_command([*runner,"run","--preserve-fds=1","--bundle",str(bundle),
                                     "--pid-file",str(bundle/"worker.pid"),current],trace)
            return command_with_channel(traced,witness_fd)

        def cleanup():
            if current:
                subprocess.run([*runner,"delete","--force",current],capture_output=True,timeout=15)

        try:
            with channel(Path(trace_dir)/"imports.jsonl") as witness_fd, Worker(command,env={"PATH":os.defpath,"LC_ALL":"C.UTF-8"},cwd=bundle,
                        stderr=errors,cleanup=cleanup,pass_fds=(witness_fd,)) as w:
                def query(group,case,timeout=10):
                    result = w.query({"group":group,"case":case},timeout)
                    if type(result) is not dict or set(result)!={"value"}:
                        raise ValueError("Malformed verifier result")
                    if group=="steady":
                        pid = int((bundle/"worker.pid").read_text())
                        return result["value"],resident_kib(pid)
                    return result["value"]
                yield query
        finally:
            findings = []
            files = set()
            mapped_archives = set()
            for trace in traces:
                records = audit_trace(trace,binaries)
                findings.extend(records["findings"])
                files.update(records["executable_files"])
                mapped_archives.update(records["mapped_archives"])
            (Path(trace_dir)/"mapped-archives.json").write_text(json.dumps(sorted(mapped_archives))+"\n")
            write_journal({"findings":findings},Path(trace_dir)/"syscalls.jsonl")
            (Path(trace_dir)/"executable-files.json").write_text(json.dumps(sorted(files))+"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("runtime","image","database","submission_id","build_dir","build_report","mpfr_probe","output"):
        p.add_argument(arg)
    p.add_argument("--seed",type=int,required=True)
    a = p.parse_args()
    output = Path(a.output)
    output.mkdir(parents=True,mode=0o700,exist_ok=False)
    build = json.loads(Path(a.build_report).read_bytes())
    if not build["build_ok"] or build["L3"]:
        raise SystemExit("A successful audited rebuild is required")
    with (output/"worker.stderr").open("wb") as errors:
        with open_worker(a.runtime,a.image,a.database,a.submission_id,a.build_dir,build["artifacts"],errors,output) as query:
            evidence = run(query,a.seed,a.mpfr_probe)
    (output/"functional.json").write_text(json.dumps(evidence,indent=2)+"\n")
