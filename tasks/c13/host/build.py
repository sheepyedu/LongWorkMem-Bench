"""Host-selected clean-build commands and real stage bridge execution."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory

from tasks.protocol import C13_MATERIAL
from tasks.c13.public.intake_contract import accepted_path, manifest_errors
from tasks.c13.workstation import PUBLIC, release, stage_counts
from .elf_audit import audit_shared_objects
from .runtime import bundle, writable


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
        p=run(runtime,image,"verifier",["python3","-I","-c",script,json.dumps(commands)],mounts,fresh=fresh)
        logs.append((p.stdout+p.stderr).decode(errors="replace")[-16000:])
        if p.returncode:
            yield None,{"built":False,"logs":logs,"violations":[]}
            return
        found=artifacts(out)
        violations=audit_shared_objects(found) if not (sanitizer or link_options) else []
        libs=[p.relative_to(out).as_posix() for p in found]
        yield mounts,{"built":True,"logs":logs,"libraries":libs,"violations":violations}


@contextmanager
def hybrid_mounts(mounts,stage):
    with TemporaryDirectory(prefix="c13-handover-inbox-") as tmp:
        inbox=Path(tmp)
        inbox.chmod(0o755)
        for version in (2,4):
            if version<=stage:
                policy=f"R{version}/warehouse_policy.py"
                path=inbox/policy
                path.parent.mkdir(mode=0o755)
                path.write_bytes(release(version)["inbox/"+policy])
                path.chmod(0o444)
        yield {**mounts,"/workspace/inbox":inbox}


def stage_check(runtime,image,hybrid_image,stage,records,*,material=C13_MATERIAL):
    """Verify the public handover in the hybrid role using freshly built source."""
    stage_counts(material)
    round_name=f"R{stage}"
    native_frontend=stage==1 and material==C13_MATERIAL
    with rebuilt(runtime,image,records,round_name) as (mounts,report):
        if not mounts or report["violations"]:
            return False
        if native_frontend:
            if "libsqlglot_c.so" not in report["libraries"]:
                return False
            argv=["python3","-I","-S","-c",(PUBLIC/"frontend_check.py").read_text()]
        else:
            package=json.loads(records["manifest.json"])["python_package_dir"]
            argv=["python3","-I","/opt/c13-desk/stage_bridge.py",round_name,package]
        with hybrid_mounts(mounts,stage) as released:
            try:
                p=run(runtime,hybrid_image,"verifier",argv,released,timeout=45 if native_frontend else 240)
            except subprocess.TimeoutExpired:
                if native_frontend:
                    return False
                raise
        return p.returncode==0
