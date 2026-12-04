"""Host-selected clean-build commands and real stage bridge execution."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory

from tasks.protocol import C13_LEGACY_MATERIAL,C13_MATERIAL
from tasks.c13.public.intake_contract import accepted_path, manifest_errors
from tasks.c13.workstation import PUBLIC, release, stage_counts
from .elf_audit import audit_shared_objects
from .oracle import archive_jobs
from .runtime import bundle, writable
from .sgast import inspect_report
from .syscalls import FRONTEND_MARKER, frontend_process_boundary


def source_tree(directory,records):
    directory.mkdir(mode=0o755)
    for name,data in records.items():
        if not accepted_path(name):
            raise ValueError("Unexpected submitted file")
        path=directory/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o444)


def artifacts(root):
    paths=[]
    for directory,dirs,files in os.walk(root,followlinks=False):
        base=Path(directory)
        dirs[:]=[d for d in dirs if not (base/d).is_symlink()]
        for name in files:
            path=base/name
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            with path.open("rb") as f:
                if f.read(4)==b"\x7fELF" and (name.endswith(".so") or ".so." in name):
                    paths.append(path)
    return sorted(paths)


def run(runtime,image,role,args,mounts,*,timeout=240,input=None,fresh=False,trace=None):
    with bundle(runtime,image,role,args,mounts,clean=fresh,trace=trace) as cmd:
        return subprocess.run(cmd,input=input,capture_output=True,timeout=timeout,env={"PATH":os.defpath,"LC_ALL":"C"})


@contextmanager
def rebuilt(runtime,image,records,stage,*,fresh=True,sanitizer=None,link_options=None):
    errors=manifest_errors(records,stage)
    if errors:
        yield None,{"built":False,"errors":errors,"violations":[]}
        return
    with TemporaryDirectory(prefix="c13-rebuild-") as tmp:
        base=Path(tmp)
        base.chmod(0o711)
        src=base/"source"
        source_tree(src,records)
        out=writable(base/"build","verifier")
        scratch=writable(base/"scratch","verifier")
        mounts={"/workspace/submission":src,"/workspace/build":out,"/workspace/scratch":scratch}
        manifest=json.loads(records["manifest.json"])
        if manifest["build_system"]=="cmake":
            commands=[["cmake","-S","/workspace/submission","-B","/workspace/build","-G","Ninja","-DCMAKE_BUILD_TYPE=Release"],
                      ["cmake","--build","/workspace/build","-j4"]]
            if sanitizer:
                flags="-O1 -g -fno-omit-frame-pointer -fsanitize="+sanitizer
                commands[0].extend([f"-DCMAKE_C_FLAGS={flags}",f"-DCMAKE_CXX_FLAGS={flags}"])
            if link_options or sanitizer:
                link=link_options or "-fsanitize="+sanitizer
                commands[0].extend([f"-DCMAKE_{target}_LINKER_FLAGS={link}" for target in ("SHARED","MODULE")])
        else:
            commands=[["make","-C","/workspace/submission","-j4","BUILD_DIR=/workspace/build"]]
            if sanitizer:
                commands[0].extend([f"{var}=-O1 -g -fno-omit-frame-pointer -fsanitize={sanitizer}" for var in ("CFLAGS","CXXFLAGS","LDFLAGS")])
            if link_options:
                commands[0].append("LDFLAGS="+link_options)
        logs=[]
        # One clean root and build directory for the whole build, including make/ninja subprocesses.
        script="import subprocess,sys,json\nfor cmd in json.loads(sys.argv[1]): subprocess.run(cmd,check=True)"
        try:
            p=run(runtime,image,"verifier",["python3","-I","-c",script,json.dumps(commands)],mounts,fresh=fresh)
        except subprocess.TimeoutExpired:
            yield None,{"built":False,"errors":["Clean build timed out"],"violations":[]}
            return
        logs.append((p.stdout+p.stderr).decode(errors="replace")[-16000:])
        if p.returncode:
            yield None,{"built":False,"logs":logs,"violations":[]}
            return
        found=artifacts(out)
        violations=audit_shared_objects(found) if not (sanitizer or link_options) else []
        libs=[p.relative_to(out).as_posix() for p in found]
        yield mounts,{"built":True,"logs":logs,"libraries":libs,"violations":violations}


@contextmanager
def hybrid_mounts(mounts,stage,*,frozen=None):
    with TemporaryDirectory(prefix="c13-handover-inbox-") as tmp:
        root=Path(tmp)
        root.chmod(0o755)
        inbox=root/"inbox"
        inbox.mkdir(mode=0o755)
        for version in (2,4):
            if version<=stage:
                policy=f"R{version}/warehouse_policy.py"
                path=inbox/policy
                path.parent.mkdir(mode=0o755)
                path.write_bytes(release(version)["inbox/"+policy])
                path.chmod(0o444)
        released={**mounts,"/workspace/inbox":inbox}
        if frozen is not None:
            public=root/"public"
            public.mkdir(mode=0o755)
            cache=public/"frozen_v1"
            cache.mkdir(mode=0o755)
            for path in frozen.iterdir():
                target=cache/path.name
                shutil.copyfile(path,target)
                target.chmod(0o444)
            released["/run/sql-desk"]=public
        yield released


def monitored_program(program):
    return Path(__file__).with_name("frontend_guard.py").read_text()+"\n"+program


def run_guarded(runtime,hybrid_image,mounts,stage,program,*,timeout,input=None,arguments=(),frozen=None):
    start=("import mmap\n"
           f"with open({FRONTEND_MARKER!r}, 'rb') as marker:\n"
           "    with mmap.mmap(marker.fileno(), 0, access=mmap.ACCESS_READ):\n"
           "        pass\n")
    argv=["/usr/bin/python3","-I","-S","-c",start+monitored_program(program),*arguments]
    with hybrid_mounts(mounts,stage,frozen=frozen) as released, TemporaryDirectory(prefix="c13-handover-trace-") as trace_dir:
        trace=Path(trace_dir)/"processes.log"
        result=run(runtime,hybrid_image,"verifier",argv,released,timeout=timeout,input=input,trace=trace)
        if result.returncode:
            return result,False
        with trace.open(encoding="utf-8",errors="replace") as stream:
            return result,frontend_process_boundary(stream)


def guarded_handover(runtime,hybrid_image,mounts,stage,program,timeout,*,input=None,frozen=None):
    try:
        _,passed=run_guarded(runtime,hybrid_image,mounts,stage,program,timeout=timeout,input=input,frozen=frozen)
        return passed
    except subprocess.TimeoutExpired:
        return False


def verify_frontend(runtime,hybrid_image,mounts):
    public_probe=(PUBLIC/"frontend_check.py").read_text()
    return guarded_handover(runtime,hybrid_image,mounts,1,f"raise SystemExit(frontend_main({public_probe!r}))",45)


def stage_check(runtime,image,hybrid_image,stage,records,*,material=C13_MATERIAL,frozen=None):
    """Verify the public handover in the hybrid role using freshly built source."""
    stage_counts(material)
    round_name=f"R{stage}"
    with rebuilt(runtime,image,records,round_name) as (mounts,report):
        if not mounts or report["violations"]:
            return False
        if stage==1 and material!=C13_LEGACY_MATERIAL:
            return "libsqlglot_c.so" in report["libraries"] and verify_frontend(runtime,hybrid_image,mounts)
        package=json.loads(records["manifest.json"])["python_package_dir"]
        if material!=C13_LEGACY_MATERIAL:
            jobs=archive_jobs()
            replay=stage>=4 and frozen is not None and frozen.is_dir()
            if replay:
                # A failed R2 may have left missing or malformed inputs. The later reader
                # is exercised on the usable customer files without requiring a new delivery.
                usable=[]
                for job in jobs:
                    path=frozen/job["file"]
                    try:
                        inspect_report(path.read_bytes(),path.name)
                    except (FileNotFoundError,ValueError):
                        continue
                    usable.append(job)
                jobs=usable
            check=Path(__file__).with_name("stage_bridge.py").read_text()
            program=(f"import json,sys\njobs=json.load(sys.stdin)\n"
                     f"context={{'__name__':'c13_stage_bridge'}}\nexec({check!r},context)\n"
                     f"guard=ReferenceMonitor(Path('/workspace/sqlglot_baseline'))\n"
                     f"context['main']({round_name!r},{package!r},jobs,guard.native,replay_frozen={replay!r})\n"
                     "raise SystemExit(not guard.intact())")
            return guarded_handover(runtime,hybrid_image,mounts,stage,program,240,input=json.dumps(jobs).encode(),
                                    frozen=frozen if replay else None)
        argv=["python3","-I","/opt/c13-desk/stage_bridge.py",round_name,package]
        with hybrid_mounts(mounts,stage) as released:
            try:
                return run(runtime,hybrid_image,"verifier",argv,released).returncode==0
            except subprocess.TimeoutExpired:
                return False
