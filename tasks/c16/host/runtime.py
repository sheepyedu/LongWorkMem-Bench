 ____  ______        __
|  _ \/ ___\ \      / /
| | | \___ \\ \ /\ / / 
| |_| |___) |\ V  V /  
|____/|____/  \_/\_/   
                       

Welcome to PAI DSW!

Default python environment: (files in site_packages_path will be committed in image)
╭────────────────────────┬─────────────────────────────────────────┬───────────────────╮
│ path                   │ site_packages_path                      │ commit_to_image   │
├────────────────────────┼─────────────────────────────────────────┼───────────────────┤
│ /usr/local/bin/python3 │ /usr/local/lib/python3.11/site-packages │ yes               │
╰────────────────────────┴─────────────────────────────────────────┴───────────────────╯

Mounted datasets: (mount_path is where you could access dataset in dsw instance, files in mount_path will not be committed in image)
╭────────┬───────────┬────────────────┬────────────────────────────────────────┬───────────────────╮
│ type   │ name      │ mount_path     │ dataset_info                           │ commit_to_image   │
├────────┼───────────┼────────────────┼────────────────────────────────────────┼───────────────────┤
│ BMCPFS │ workspace │ /mnt/workspace │ cpfs-03001u70faecthn4bkib9:/           │ no                │
├────────┼───────────┼────────────────┼────────────────────────────────────────┼───────────────────┤
│ BMCPFS │           │ /mnt/data/     │ cpfs-03001u70faecthn4bkib9:/           │ no                │
├────────┼───────────┼────────────────┼────────────────────────────────────────┼───────────────────┤
│ OSS    │           │ /mnt/oss/      │ oss://ai-pai-jyy-beijing-oss/skillRSI/ │ no                │
╰────────┴───────────┴────────────────┴────────────────────────────────────────┴───────────────────╯

Hint: 使用内置的 pai-dsw connect 命令可进入到运行中 DLC 任务的 Pod 内，用于问题排查，Agent 内可以结合 /pai-dsw-connect skill 使用。

"""Clean-room compiler, measured process runner and bounded submission capture."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from uuid import uuid4

from .sources import hash_file

MEMORY = 2560 * 1024**2
ALLOWED_SUFFIXES = {".cpp",".cxx",".cc",".h",".hxx",".hpp",".ipp",".inl",".tpp",".inc",".cmake"}
ALLOWED_DYNAMIC = {
    "libstdc++.so.6","libgcc_s.so.1","libm.so.6","libc.so.6","libgomp.so.1",
    "libomp.so.5","libpthread.so.0","ld-linux-x86-64.so.2","ld-linux-aarch64.so.1",
}
SANITIZER_DYNAMIC={"libasan.so.8","libubsan.so.1","liblsan.so.0"}
PRIVATE_MARKERS={"c16-private-rubric-v","c16-independent-truth-v"}
SOURCE_LIMIT = 16*1024**2
SET_PRIV = ("/usr/bin/setpriv","--reuid=1000","--regid=1000","--clear-groups",
            "--no-new-privs","--bounding-set=-all","--inh-caps=-all","--ambient-caps=-all")


def privileges(managed):
    if managed:
        return ["--user","0:0"],list(SET_PRIV)
    return ["--cap-drop","ALL","--security-opt","no-new-privileges","--user","1000:1000"],[]


class InvalidSubmission(ValueError):
    """User-actionable contract failure."""


class ForbiddenDependency(InvalidSubmission):
    """Observed violation of the submitted-solver contract."""


def write_json(path,value):
    path=Path(path)
    tmp=path.with_name(path.name+f".{uuid4().hex}.partial")
    try:
        tmp.write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+"\n")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def safe_guest_file(workspace,value,base="/workspace"):
    proposed=Path(value)
    if not proposed.is_absolute() or not proposed.is_relative_to(base) or ".." in proposed.parts:
        raise InvalidSubmission("path must be inside the writable workspace")
    target=workspace/proposed.relative_to(base)
    for part in (target,*target.parents):
        if part==workspace:
            break
        if part.is_symlink():
            raise InvalidSubmission("symbolic links cannot cross the public file interface")
    return target


def write_guest_file(workspace,target,source,mode=0o644):
    """Publish a result within an open workspace directory."""
    relative=target.relative_to(workspace)
    if not relative.parts or ".." in relative.parts:
        raise InvalidSubmission("choose a file inside the workspace")
    flags=os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY | os.O_CLOEXEC
    directory=os.open(workspace,flags)
    try:
        for part in relative.parts[:-1]:
            created=False
            try:
                os.mkdir(part,dir_fd=directory)
                created=True
            except FileExistsError:
                pass
            child=os.open(part,flags,dir_fd=directory)
            os.close(directory)
            directory=child
            if created:
                os.fchown(directory,1000,1000)
        temporary=uuid4().hex+".partial"
        fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC,mode,dir_fd=directory)
        try:
            with os.fdopen(fd,"wb") as out:
                shutil.copyfileobj(source,out)
                os.fchmod(out.fileno(),mode)
                os.fchown(out.fileno(),1000,1000)
            os.replace(temporary,relative.name,src_dir_fd=directory,dst_dir_fd=directory)
        finally:
            try:
                os.unlink(temporary,dir_fd=directory)
            except FileNotFoundError:
                pass
    finally:
        os.close(directory)


def _bytes(path,limit,*,dir_fd=None):
    flags=os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        fd=os.open(path,flags,dir_fd=dir_fd)
    except OSError as error:
        raise InvalidSubmission(f"cannot read {Path(path).name}") from error
    with os.fdopen(fd,"rb") as src:
        shape=os.fstat(src.fileno())
        if not stat.S_ISREG(shape.st_mode) or shape.st_size>limit or shape.st_nlink!=1:
            raise InvalidSubmission(f"file is not an ordinary bounded submission member: {Path(path).name}")
        data=src.read(limit+1)
        if len(data)>limit:
            raise InvalidSubmission("submission size exceeded")
        return data


def source_bytes(root, relative, limit):
    directory = os.open(root,os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        parts=Path(relative).parts
        for unit in parts[:-1]:
            child=os.open(unit,os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY | os.O_CLOEXEC,dir_fd=directory)
            os.close(directory)
            directory=child
        return _bytes(Path(parts[-1]),limit,dir_fd=directory)
    except OSError as error:
        raise InvalidSubmission("submission directory changed during intake") from error
    finally:
        os.close(directory)


def capture(source,target,round_number=None):
    """Copy only portable source inputs into a private, atomic ledger member."""
    source=Path(source)
    target=Path(target)
    if source.is_symlink() or not source.is_dir():
        raise InvalidSubmission("submission directory missing")
    try:
        manifest=json.loads(source_bytes(source,"manifest.json",65536))
    except (ValueError,UnicodeError) as error:
        raise InvalidSubmission("invalid manifest.json") from error
    if (not isinstance(manifest,dict) or manifest.get("abi_version")!="AERO3D_V1" or
        manifest.get("solver_binary")!="build/aerocore" or not isinstance(manifest.get("build_commands"),list) or
        not all(isinstance(cmd,str) and cmd.strip() for cmd in manifest["build_commands"])):
        raise InvalidSubmission("manifest must describe the AERO3D_V1 single CMake target")
    if round_number and str(manifest.get("round_id","")).strip().upper()!=f"R{round_number}":
        raise InvalidSubmission(f"set manifest round_id to R{round_number}")
    names=["CMakeLists.txt","manifest.json"]
    for directory in ("src","include","cmake"):
        item=source/directory
        if not item.exists() and directory=="cmake":
            continue
        if item.is_symlink() or not item.is_dir():
            raise InvalidSubmission(f"expected {directory}/")
        for parent,dirs,files in os.walk(item,followlinks=False):
            if any((Path(parent)/d).is_symlink() for d in dirs):
                raise InvalidSubmission("symlinks cannot enter a sealed release")
            for name in files:
                path=Path(parent)/name
                if path.suffix not in ALLOWED_SUFFIXES and name!="CMakeLists.txt":
                    raise InvalidSubmission(f"unsupported source member {path.name}")
                names.append(path.relative_to(source).as_posix())
    if len(names)>4000:
        raise InvalidSubmission("too many source members")
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".intake-",dir=target.parent))
    temp.chmod(0o755)
    size=0
    seal=sha256()
    try:
        for name in sorted(names):
            data=source_bytes(source,name,min(SOURCE_LIMIT-size,4*1024**2))
            size+=len(data)
            seal.update(name.encode()+b"\0"+sha256(data).digest())
            filename=temp/name
            filename.parent.mkdir(parents=True,exist_ok=True)
            filename.write_bytes(data)
        if target.exists():
            raise InvalidSubmission("release already sealed")
        temp.rename(target)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return seal.hexdigest()


CMAKE_RISK=re.compile(r"(?i)(?:find_package|target_link_libraries|find_library|add_subdirectory)\s*\([^)]*"
                      r"(?:OpenFOAM|SU2(?:_CFD)?|PETSc|Hypre|Trilinos|AMGCL|FEniCS|SuiteSparse|Firedrake|Palabos|deal\.II)")
IMPORT_RISK=re.compile(r"(?im)^\s*#\s*include\s*[\x22<](?:[^\x22>]*[/\\])?"
                       r"(?:petsc\w*|amgcl[/\\]\w+|HYPRE\w*|fvCFD|OpenFOAM|SU2_\w+|Kokkos_\w+)\.(?:h|hpp)[\x22>]")
LOAD_RISK=re.compile(r"\b(?:dlopen|dlsym|popen|execve|posix_spawn)\s*\(")
LIB_SYMBOLS=re.compile(r"\b(?:Foam::|SU2::|Petsc(?:Initialize|Finalize|Object)|MatCreateAIJ|HYPRE_|amgcl::|Tpetra::|dealii::)")


def syntax_audit(source):
    for path in source.rglob("*"):
        if not path.is_file():
            continue
        try:
            code=path.read_text()
        except UnicodeError as error:
            raise ForbiddenDependency("source input contains a binary dependency") from error
        if path.name=="CMakeLists.txt" or path.suffix==".cmake":
            content=re.sub(r"(?m)^\s*#.*$","",code)
            if CMAKE_RISK.search(content) or re.search(r"(?:-march|-mtune)=native\b",content):
                raise ForbiddenDependency("CMake selects a prohibited library or native-only switch")
        if path.suffix in ALLOWED_SUFFIXES and path.suffix!=".cmake":
            content=re.sub(r"/\*.*?\*/|(?m://[^\n]*)","",code,flags=re.S)
            if IMPORT_RISK.search(content) or LOAD_RISK.search(content):
                raise ForbiddenDependency("direct import, dynamic library loading or process launch detected")


def bind(source,target,writable=False):
    source=Path(source).resolve()
    if not source.exists() or "," in str(source) or source.is_relative_to("/mount-data") or source.is_relative_to("/mnt"):
        raise ValueError("bind path must exist on the system disk")
    return ["--mount",f"type=bind,source={source},target={target}"+("" if writable else ",readonly")]


def affinity():
    allowed=os.sched_getaffinity(0)
    distinct=[]
    seen=set()
    for cpu in sorted(allowed):
        top=Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        try:
            key=((top/"physical_package_id").read_text(),(top/"core_id").read_text())
        except OSError:
            key=cpu
        if key not in seen:
            seen.add(key)
            distinct.append(cpu)
    if len(distinct)<4:
        raise RuntimeError("at least four physical CPU cores required")
    return tuple(distinct[:4])


@dataclass
class Result:
    status: str
    exit: int
    detail: str=""
    cpu: float=0.
    wall: float=0.
    rss: int=0
    stdout: str=""
    stderr: str=""

    def details(self):
        return {"status":self.status,"exit":self.exit,"diagnostic":self.detail,
                "cpu_core_seconds":self.cpu,"wall_seconds":self.wall,"rss_bytes":self.rss,
                "stdout":self.stdout,"stderr":self.stderr}


class Runtime:
    def __init__(self,image,*,cpus=None,docker="docker",managed=None):
        self.image=image
        self.cpus=tuple(cpus) if cpus is not None else affinity()
        self.docker=docker
        self.managed=(os.environ.get("C16_MANAGED_DOCKER")=="1") if managed is None else managed

    def _guest(self, mode, output, mounts, args, budget):
        output=Path(output)
        output.mkdir(parents=True,exist_ok=True)
        output.chmod(0o777)
        name="lwmb-c16-"+uuid4().hex
        flags,exec_prefix=privileges(self.managed)
        command=[self.docker,"run","--rm","--name",name,"--init","--network","none","--read-only",
                 *flags,
                 "--pids-limit","128","--memory",str(MEMORY),"--memory-swap",str(MEMORY),
                 "--cpuset-cpus",",".join(map(str,self.cpus)),"--tmpfs","/tmp:rw,nosuid,nodev,size=192m",
                 "--workdir","/output",*bind(output,"/output",True)]
        for item in mounts:
            command.extend(bind(*item))
        command.extend([self.image,*exec_prefix,"python3","/opt/aero/guest.py",mode,*args])
        try:
            proc=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                timeout=budget+20,text=True)
        except subprocess.TimeoutExpired:
            try:
                subprocess.run([self.docker,"rm","-f",name],check=False,capture_output=True,timeout=15)
            except subprocess.TimeoutExpired:
                return Result("infrastructure",70,"Docker cleanup timed out after the container deadline")
            return Result("resource_limit",124,"container deadline reached",wall=budget)
        errors=proc.stderr[-4500:]
        if proc.returncode in (124,137) and not proc.stdout.strip():
            return Result("resource_limit",124,"container memory or time limit reached",stderr=errors)
        try:
            data=json.loads(proc.stdout.strip().splitlines()[-1])
        except (IndexError,ValueError):
            return Result("infrastructure",70,"clean container did not return a resource receipt",stderr=errors)
        lognames={"build":["configure","build"],"elf":["dynamic","symbols"],"run":["solver"]}[mode]
        def snippet(ext):
            chunks=[]
            for label in lognames:
                path=output/(label+"."+ext)
                if path.is_file() and not path.is_symlink():
                    with path.open("rb") as source:
                        source.seek(max(0,path.stat().st_size-4800))
                        chunks.append(source.read(4800).decode(errors="replace"))
            return "\n".join(chunks)[-6500:]
        return Result(data["status"],data["exit"],data.get("detail",""),data["cpu"],data["wall"],
                      data["rss"],snippet("stdout"),snippet("stderr") or errors)

    def build(self,source,output,*,sanitize=False,profile=False):
        syntax_audit(source)
        flags=(["--sanitizers"] if sanitize else [])+(["--profile"] if profile else [])
        result=self._guest("build",output,[(source,"/submission")],flags,180)
        if result.exit:
            return result,None
        binary=output/"build"/"aerocore"
        if not binary.is_file() or binary.is_symlink() or binary.stat().st_nlink!=1:
            return Result("failed",2,"CMake must build build/aerocore"),None
        compdb=output/"build"/"compile_commands.json"
        if compdb.is_file() and re.search(r"-(?:march|mtune)=native\b",compdb.read_text()):
            raise ForbiddenDependency("binary compilation used a native-only switch")
        candidate=output/"candidate"
        candidate.mkdir(exist_ok=False)
        (candidate/"aerocore").write_bytes(binary.read_bytes())
        (candidate/"aerocore").chmod(0o755)
        scan=output/"elf"
        audit=self._guest("elf",scan,[(candidate,"/candidate")],[],25)
        if audit.exit:
            raise ForbiddenDependency("executable is not a portable ELF solver")
        linking=(scan/"dynamic.stdout").read_text()
        seen=set(re.findall(r"Shared library: \[([^\]]+)\]",linking))
        if not seen or seen-ALLOWED_DYNAMIC-(SANITIZER_DYNAMIC if sanitize else set()):
            raise ForbiddenDependency(f"non-allowlisted ELF dependencies: {sorted(seen-ALLOWED_DYNAMIC)}")
        symbols=(scan/"symbols.stdout").read_text()
        if LIB_SYMBOLS.search(symbols) or re.search(r"\bU (?:dlopen|dlsym|popen|system|fork|execve)@",symbols):
            raise ForbiddenDependency("ELF contains forbidden library fingerprints or delegation primitives")
        write_json(output/"elf-receipt.json",{"needed":sorted(seen),"sha256":hash_file(candidate/"aerocore")})
        return result,candidate

    def run(self,candidate,case,output,*,threads=4,restart=None,steps=None,timeout=150,profile=False):
        mounts=[(candidate,"/candidate"),(case,"/inputs")]
        flags=["--threads",str(threads),"--timeout",str(timeout)]
        if restart is not None:
            mounts.append((restart,"/restart/seed.afld"))
            flags.append("--restart")
        if steps is not None:
            flags.extend(["--steps",str(steps)])
        if profile:
            flags.append("--profile")
        return self._guest("run",output,mounts,flags,timeout)
