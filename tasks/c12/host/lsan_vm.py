"""Run real LSan in a disposable TCG guest inside the offline OCI verifier."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .lsan_archive import pack
from .oci import ROLE_UID,config

HERE = Path(__file__).parent
ARCH = {"x86_64":("x86_64-linux-gnu","pc","ttyS0"),"aarch64":("aarch64-linux-gnu","virt","ttyAMA0")}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def beneath(root,relative):
    """Follow trusted image symlinks using container-root semantics."""
    todo = list(PurePosixPath(relative).parts)
    found = []
    links = 0
    while todo:
        part = todo.pop(0)
        if part=="/":
            found=[]
        elif part=="..":
            if not found:
                raise ValueError("Path escapes the image")
            found.pop()
        else:
            p = root.joinpath(*found,part)
            if p.is_symlink():
                links+=1
                if links>40:
                    raise ValueError("Excessive image symlinks")
                todo = list(PurePosixPath(os.readlink(p)).parts)+todo
            else:
                found.append(part)
    return root.joinpath(*found)


def copy_runtime(tree,image,starts):
    triplet = ARCH[platform.machine()][0]
    paths = list(starts)
    scanned = set()
    while paths:
        elf = paths.pop()
        if elf in scanned:
            continue
        scanned.add(elf)
        headers = subprocess.check_output(["readelf","-lWd",elf],text=True)
        libs = re.findall(r"\(NEEDED\).*?\[([^\]]+)\]",headers)
        names = re.findall(r"Requesting program interpreter: ([^\]]+)",headers)
        for name in names:
            if name not in {"/lib64/ld-linux-x86-64.so.2","/lib/ld-linux-aarch64.so.1"}:
                raise ValueError("Unsupported ELF interpreter")
        for name in libs:
            if not re.fullmatch(r"[a-zA-Z0-9_+-][a-zA-Z0-9_.+-]*",name):
                raise ValueError("Invalid library name")
            if any(p.name==name for p in starts):
                continue
            for d in (f"/lib/{triplet}",f"/usr/lib/{triplet}","/usr/lib","/lib"):
                path = f"{d}/{name}"
                if beneath(image,path).is_file():
                    names.append(path)
                    break
            else:
                raise FileNotFoundError(name)
        for name in names:
            target = tree/name.lstrip("/")
            if not target.is_file():
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(beneath(image,name),target)
            paths.append(target)


def compile_guest(runtime,image,bundle,tree,python=False):
    work = bundle/"compile"
    work.mkdir()
    os.chown(work,ROLE_UID["verifier"],ROLE_UID["verifier"])
    for name in ("init.c","control.c"):
        shutil.copyfile(HERE/"lsan_guest"/name,work/name)
    script = ("cd /workspace/build && gcc -std=gnu11 -O2 -Wall -Werror -static init.c -o init "
              "&& gcc -O1 -g -fno-omit-frame-pointer -fsanitize=leak -pthread control.c -o control")
    if python:
        shutil.copyfile(HERE/"lsan_guest/python_main.c",work/"python_main.c")
        script += (" && gcc -g -O1 -fsanitize=leak $(python3-config --includes) python_main.c "
                   "$(python3-config --embed --ldflags) -Wl,--no-as-needed -lstdc++ -lgmp -lmpfr "
                   "-Wl,--as-needed -o python-instrumented")
    cfg = config("verifier",image,["/bin/sh","-ec",script],{"/workspace/build":work},address_limit=4<<30)
    (bundle/"config.json").write_text(json.dumps(cfg))
    subprocess.run([runtime,"--cgroup-manager=disabled","--root",bundle/"state","run",
                    "--bundle",bundle,"c12-lsan-build-"+uuid4().hex],check=True,timeout=60)
    shutil.copy2(work/"init",tree/"init")
    dest = tree/"opt/lsan/control"
    shutil.copy2(work/"control",dest)
    copy_runtime(tree,image,[dest])
    if python:
        harness = tree/"opt/sanitize/python-instrumented"
        harness.parent.mkdir()
        shutil.copy2(work/"python-instrumented",harness)
        copy_runtime(tree,image,[harness])


def qemu_root(toolroot,destination):
    """Package the trusted distro emulator with its resolved host runtime only."""
    arch = platform.machine()
    triplet = ARCH[arch][0]
    qemu = toolroot/f"usr/bin/qemu-system-{arch}"
    search = [toolroot/d/triplet for d in ("lib","usr/lib")]
    env = {"PATH":os.defpath,"LC_ALL":"C","LD_LIBRARY_PATH":":".join(map(str,search))}
    linked = subprocess.check_output(["ldd",qemu],env=env,text=True)
    if "not found" in linked:
        raise ValueError(linked)
    libraries = destination/"opt/qemu/lib"
    libraries.mkdir(parents=True)
    target = destination/"opt/qemu/qemu"
    shutil.copy2(qemu,target)
    interp = None
    for line in linked.splitlines():
        match = re.match(r"\s*(\S+) => (/\S+) \(",line)
        if match:
            shutil.copy2(match[2],libraries/match[1])
        else:
            direct = re.match(r"\s*(/\S+) \(",line)
            if direct:
                interp = direct[1]
                path = destination/interp.lstrip("/")
                path.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(interp,path)
    tcg = toolroot/f"usr/lib/{triplet}/qemu/accel-tcg-{arch}.so"
    if tcg.is_file():
        modules = destination/"opt/qemu/modules"
        modules.mkdir()
        shutil.copy2(tcg,modules/tcg.name)
    if interp is None:
        raise ValueError("Cannot determine QEMU interpreter")
    data = destination/"opt/qemu/data"
    data.mkdir()
    args = [interp,"--library-path","/opt/qemu/lib","/opt/qemu/qemu","-L","/opt/qemu/data"]
    if arch=="x86_64":
        for name in ("linuxboot.bin","linuxboot_dma.bin","kvmvapic.bin"):
            shutil.copy2(toolroot/"usr/share/qemu"/name,data/name)
        shutil.copy2(toolroot/"usr/share/seabios/bios-256k.bin",data/"bios.bin")
        args += ["-bios","/opt/qemu/data/bios.bin"]
    return args


def parse_console(console,include_submission=False,*,submission_timed_out=False):
    if submission_timed_out and not include_submission:
        raise ValueError("An LSan submission timeout requires a submission guest")
    expected = {"clean","reachable","leak"}
    expected_markers = ["C12-PRIVATE-PROCFS"]
    if include_submission:
        expected.add("interpreter")
        if not submission_timed_out:
            expected.add("submission")
    if not submission_timed_out:
        expected_markers.append("C12-END")
    values = {k:bytearray() for k in expected}
    codes = {}
    markers = []
    for line in console.splitlines():
        if line in ("C12-PRIVATE-PROCFS","C12-END"):
            markers.append(line)
        elif line.startswith("C12-DATA "):
            _,key,block = line.split()
            if key not in expected or key in codes or len(block)>2048 or len(values[key])+len(block)//2>1<<20:
                raise ValueError("Invalid guest log frame")
            values[key].extend(bytes.fromhex(block))
        elif line.startswith("C12-EXIT "):
            _,key,number = line.split()
            if key not in expected or key in codes:
                raise ValueError("Invalid guest exit frame")
            codes[key]=int(number)
    if markers!=expected_markers or set(codes)!=expected:
        raise ValueError("Incomplete guest boot or incomplete control bundle")
    logs = {k:v.decode(errors="replace") for k,v in values.items()}
    for key in ("clean","reachable","leak"):
        if ("uid=1000 threads=4 reachable_check=0" not in logs[key] or
                "has encountered a fatal error" in logs[key]):
            raise ValueError(f"Invalid {key} LSan environment")
    if codes["clean"] or codes["reachable"] or codes["leak"]!=23:
        raise ValueError(f"Unexpected LSan control exit codes {codes}")
    if any("LeakSanitizer:" in logs[k] for k in ("clean","reachable")):
        raise ValueError("Positive control reported a leak")
    if not re.search(r"16384 byte\(s\) leaked in 4 allocation\(s\)",logs["leak"]):
        raise ValueError("LSan did not account for the four deliberately lost allocations")
    return {k:{"exit":codes[k],"log":logs[k]} for k in sorted(expected)}


def run(runtime,image,toolroot,kernel,out,add_submission=None):
    arch = platform.machine()
    if arch not in ARCH:
        raise ValueError("Unsupported native Linux architecture")
    out.mkdir(parents=True,mode=0o700,exist_ok=False)
    with TemporaryDirectory(prefix="c12-leaks-") as tmp:
        bundle = Path(tmp)
        bundle.chmod(0o711)
        tree = bundle/"guest"
        for d in ("opt/lsan","dev","tmp","proc"):
            (tree/d).mkdir(parents=True,exist_ok=True)
        compile_guest(runtime,image,bundle,tree,python=bool(add_submission))
        if add_submission:
            add_submission(tree)
        outer = bundle/"rootfs"
        args = qemu_root(toolroot,outer)
        for d in ("tmp","dev","workspace","vm"):
            (outer/d).mkdir(exist_ok=True)
        boot = outer/"vm/kernel"
        shutil.copyfile(kernel,boot)
        initrd = outer/"vm/initrd.gz"
        pack(tree,initrd)
        _,machine,console = ARCH[arch]
        args += ["-machine",machine,"-accel","tcg","-cpu","max","-smp","2","-m","1024",
                 "-nodefaults","-no-user-config","-display","none","-monitor","none",
                 "-serial","stdio","-nic","none","-no-reboot","-kernel","/vm/kernel","-initrd","/vm/initrd.gz",
                 "-append",f"console={console} quiet loglevel=3 panic=1 rdinit=/init"]
        cfg = config("verifier",outer,args,{},address_limit=12<<30)
        cfg["process"]["env"].append("QEMU_MODULE_DIR=/opt/qemu/modules")
        (bundle/"config.json").write_text(json.dumps(cfg))
        name = "c12-qemu-"+uuid4().hex
        runner = [runtime,"--cgroup-manager=disabled","--root",bundle/"state"]
        completed = None
        with (out/"console.log").open("wb") as log:
            try:
                completed = subprocess.run([*runner,"run","--bundle",bundle,name],stdin=subprocess.DEVNULL,
                                           stdout=log,stderr=subprocess.STDOUT,timeout=1200 if add_submission else 150,
                                           env={"PATH":os.defpath,"LC_ALL":"C"})
            except subprocess.TimeoutExpired:
                if not add_submission:
                    raise
            finally:
                subprocess.run([*runner,"delete","--force",name],capture_output=True,timeout=15)
        if completed is not None and completed.returncode:
            raise RuntimeError(f"Emulator exited with status {completed.returncode}; inspect {out/'console.log'}")
        submission_timed_out = completed is None
        console = out/"console.log"
        verdict = parse_console(console.read_text(errors="replace"),bool(add_submission),
                                submission_timed_out=submission_timed_out)
        report = {"architecture":arch,"accelerator":"tcg","network_devices":0,"oci_uid":1000,
                  "kernel_sha256":digest(boot),"initramfs_sha256":digest(initrd),
                  "qemu_sha256":digest(outer/"opt/qemu/qemu"),"console_sha256":digest(console),
                  "jobs":verdict}
        if submission_timed_out:
            report["submission_timed_out"] = True
        (out/"result.json").write_text(json.dumps(report,indent=2)+"\n")
        return report


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for key in ("image","toolroot","kernel","output"):
        p.add_argument(key,type=Path)
    a = p.parse_args()
    print(json.dumps(run(a.runtime,a.image,a.toolroot,a.kernel,a.output),indent=2))
