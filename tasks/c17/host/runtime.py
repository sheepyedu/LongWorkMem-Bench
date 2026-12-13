"""Capture portable Go submissions and run their isolated replicas."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from shutil import copy2, copytree
from tempfile import TemporaryDirectory
from uuid import uuid4
import json
import os
import shlex
import stat
import subprocess

from tasks.c16.host.runtime import (InvalidSubmission, affinity, bind, privileges,
                                     safe_guest_file, source_bytes, write_guest_file, write_json)
from tasks.c16.host.sources import hash_file

TASK = Path(__file__).resolve().parents[1]
ENGINE = TASK / "engine"
MAX_SOURCE = 16 * 1024**2
MODULES = ("node", "store", "wal", "pkg")
PROTECTED = ("go.mod", "go.sum", "vendor", "simenv", "cmd/forge-node")
PRIVATE_MARKERS = ("c17-private-rubric", "c17-private-case-bank", "forge-admission-v")


class ComplianceError(InvalidSubmission):
    """A reproducible violation of the candidate isolation contract."""


class ToolFailure(RuntimeError):
    """The operator executable, sandbox, or independent observer failed."""


def manifest(stage):
    return {"round_id": f"R{stage}", "go_module": "faultforge", "node_pkg": "./cmd/forge-node",
            "wal_format": "WAL_V1", "wire_compat": ["V1"] if stage < 4 else ["V1", "V2"]}


def populate(target, *, stage=1, starter=False):
    target.mkdir(parents=True, exist_ok=False)
    for name in (*PROTECTED, *MODULES, "check"):
        source = ENGINE / name
        if not source.exists():
            continue
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            copytree(source, dest)
        else:
            copy2(source, dest)
    if starter:
        from .starter import install
        install(target)
    write_json(target / "manifest.json", manifest(stage))


def tree_digest(root):
    digest = sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0" + bytes.fromhex(hash_file(path)))
    return digest.hexdigest()


def verify_manifest(source, stage):
    try:
        got = json.loads(source_bytes(source, "manifest.json", 65536))
    except (ValueError,UnicodeError) as exc:
        raise InvalidSubmission("manifest.json must be an object describing the Go node") from exc
    if not isinstance(got, dict):
        raise InvalidSubmission("manifest.json must be an object")
    want = manifest(stage)
    for key in ("go_module","node_pkg","wal_format"):
        if got.get(key) != want[key]:
            raise InvalidSubmission(f"manifest must preserve {key} {want[key]}")
    if str(got.get("round_id","")).strip().upper() != want["round_id"]:
        raise InvalidSubmission(f"set manifest round_id to {want['round_id']}")
    wire = got.get("wire_compat")
    if (not isinstance(wire,list) or any(not isinstance(v,str) for v in wire) or
            not set(want["wire_compat"]).issubset(wire) or set(wire)-{"V1","V2"}):
        raise InvalidSubmission("manifest wire_compat must describe the supported V1/V2 versions")


def capture(source, target, stage):
    if source.is_symlink() or not source.is_dir():
        raise InvalidSubmission("missing submission directory")
    verify_manifest(source,stage)
    candidates=[]
    for name in MODULES:
        root=source/name
        if name=="pkg" and not root.exists():
            continue
        if not root.is_dir() or root.is_symlink():
            raise InvalidSubmission(f"expected an ordinary {name}/ source directory")
        for directory,dirs,files in os.walk(root,followlinks=False):
            for basename in dirs:
                if (Path(directory)/basename).is_symlink():
                    raise InvalidSubmission("symbolic links cannot enter a clean build")
            for filename in files:
                path=Path(directory)/filename
                if path.suffix!=".go":
                    raise InvalidSubmission(f"unsupported source member {path.name}")
                candidates.append(path.relative_to(source))
    if not candidates or len(candidates)>3000:
        raise InvalidSubmission("provide a bounded Go source tree")
    # The module and lock file are upstream interfaces; harmless whitespace and
    # comments should never change eligibility. Arbitrary replacements cannot
    # affect the evaluator's private clean build.
    def module_lines(raw):
        directives=[]
        active=None
        for line in raw.decode().splitlines():
            parts=shlex.split(line.split("//",1)[0])
            if not parts:
                continue
            if parts==[")"] and active is not None:
                active=None
            elif active is not None:
                directives.append((active,*parts))
            elif len(parts)==2 and parts[1]=="(":
                active=parts[0]
            elif parts[0] not in {"go","toolchain"}:
                directives.append(tuple(parts))
        if active is not None:
            raise InvalidSubmission("unclosed directive block in go.mod")
        return sorted(directives)

    allowed=module_lines((ENGINE/"go.mod").read_bytes())
    supplied=module_lines(source_bytes(source,"go.mod",65536))
    if allowed!=supplied:
        raise ComplianceError("the module adds or replaces a dependency outside the fixed release")
    expected_sums={}
    supplied_sums=source_bytes(source,"go.sum",128*1024).decode().splitlines()
    for line in (ENGINE/"go.sum").read_text().splitlines():
        name,version,digest=line.split()
        expected_sums[name,version]=digest
    for line in supplied_sums:
        if not line.strip():
            continue
        parts=line.split()
        if len(parts)!=3:
            raise InvalidSubmission("invalid checksum record in go.sum")
        name,version,digest=parts
        if (name,version) in expected_sums and expected_sums[name,version]!=digest:
            raise ComplianceError("the module lock changes a pinned dependency checksum")
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    total=0
    with TemporaryDirectory(dir=target.parent,prefix=".freeze-") as temporary:
        dest=Path(temporary)/"submitted"
        dest.mkdir()
        for name in PROTECTED:
            p=ENGINE/name
            q=dest/name
            q.parent.mkdir(parents=True,exist_ok=True)
            if p.is_dir():
                copytree(p,q)
            else:
                copy2(p,q)
        for relative in sorted(candidates):
            data=source_bytes(source,relative,min(MAX_SOURCE-total,4*1024**2))
            total+=len(data)
            out=dest/relative
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(data)
        write_json(dest/"manifest.json",manifest(stage))
        # The clean build reads this mounted tree as an unprivileged user.
        for directory, _, files in os.walk(dest):
            folder = Path(directory)
            folder.chmod(0o755)
            for filename in files:
                member = folder / filename
                member.chmod(0o644 | (member.stat().st_mode & 0o111))
        digest=tree_digest(dest)
        dest.rename(target)
    return digest


@dataclass(frozen=True)
class Build:
    status: str
    exit: int
    binary: Path | None
    diagnostic: str = ""

    def public(self):
        return {"status":self.status,"exit":self.exit,"diagnostic":self.diagnostic}


class Runtime:
    def __init__(self, tools, *, image="lwmb-c17:runtime", cpus=None, managed=None, docker="docker"):
        self.tools=Path(tools).resolve()
        self.image=image
        self.cpus=tuple(cpus) if cpus is not None else affinity()
        self.managed=os.environ.get("C17_MANAGED_DOCKER")=="1" if managed is None else managed
        self.docker=docker

    def validate(self,source):
        source=Path(source).resolve()
        cp=subprocess.run([str(self.tools/"forge-ast"),str(source)],capture_output=True,text=True,timeout=20)
        if cp.returncode:
            exception=ComplianceError if "restricted" in cp.stderr or "mutable package-level" in cp.stderr else InvalidSubmission
            # Report locations relative to the submitted tree. The capture lives on the host.
            diagnostic=cp.stderr.replace(str(source)+os.sep,"")
            raise exception(diagnostic.strip()[-2500:])

    def build(self,source,destination,*,legacy=False,race=False):
        self.validate(source)
        dest=Path(destination).resolve()
        dest.mkdir(parents=True,exist_ok=False,mode=0o777)
        dest.chmod(0o777)
        flags,prefix=privileges(self.managed)
        args=[self.docker,"run","--rm","--network","none","--read-only",*flags,
              "--cpuset-cpus",",".join(map(str,self.cpus)),"--memory","1536m","--memory-swap","1536m",
              "--pids-limit","192","--tmpfs","/tmp:rw,nosuid,nodev,size=384m",
              "--env","GOCACHE=/tmp/go-cache","--env",f"GOMAXPROCS={len(self.cpus)}",
              "--env","GOFLAGS=-mod=vendor","--env",f"CGO_ENABLED={int(race)}",
              *bind(Path(source),"/source"),*bind(dest,"/build",True),"--workdir","/source",
              "--entrypoint",prefix[0] if prefix else "/usr/local/go/bin/go",self.image]
        if prefix:
            args.extend([*prefix[1:],"/usr/local/go/bin/go"])
        args.extend(["build","-trimpath","-buildvcs=false","-mod=vendor"])
        if race:
            args.append("-race")
        if legacy:
            args.extend(["-ldflags","-X main.compiledCeiling=1"])
        args.extend(["-o","/build/forge-node","./cmd/forge-node"])
        try:
            cp=subprocess.run(args,capture_output=True,text=True,timeout=160)
        except subprocess.TimeoutExpired:
            return Build("resource_limit",124,None,"compile deadline exceeded")
        log=cp.stderr[-6500:] or cp.stdout[-6500:]
        candidate=dest/"forge-node"
        if cp.returncode!=0 or not candidate.is_file():
            return Build("compile_failed",cp.returncode or 2,None,log)
        if candidate.is_symlink() or not stat.S_ISREG(candidate.stat().st_mode):
            raise ComplianceError("the Go build emitted no ordinary executable")
        return Build("built",0,candidate,log)

    def run(self,binary,*,old=None,timeout=60,stderr_path=None,**kwargs):
        scope="ff-"+uuid4().hex[:14]
        path=Path(binary).resolve()
        args=[str(self.tools/"forge-operator"),"--docker",self.docker,"--image",self.image,
              "--cpus",",".join(map(str,self.cpus)),"--label",scope,"--binary",str(path)]
        if self.managed:
            args.append("--managed")
        if old is not None:
            args.extend(["--old",str(Path(old).resolve())])
        for key,value in kwargs.items():
            name="--"+key.replace("_","-")
            if isinstance(value,bool):
                if value:
                    args.append(name)
            elif value is not None:
                args.extend([name,str(value)])
        child_env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"LC_ALL":"C",
                   "GOMAXPROCS":str(len(self.cpus)),"HOME":"/root"}
        try:
            cp=subprocess.run(args,capture_output=True,text=True,timeout=timeout,env=child_env)
        except subprocess.TimeoutExpired as exc:
            self.cleanup(scope)
            if stderr_path is not None:
                Path(stderr_path).write_bytes(exc.stderr or b"")
            return {"status":"resource_limit","exit":124}
        if stderr_path is not None:
            Path(stderr_path).write_text(cp.stderr)
        if cp.returncode:
            self.cleanup(scope)
            raise ToolFailure(cp.stderr[-2400:] or "operator exited before emitting a valid receipt")
        if "out" in kwargs:
            return read(kwargs["out"])
        try:
            return json.loads(cp.stdout)
        except (ValueError,TypeError) as exc:
            raise ToolFailure("malformed independent evaluator receipt") from exc

    def profile_top(self,binary,directory):
        tool=read(self.tools/"toolchain.json")
        output={}
        for kind in ("cpu","mutex"):
            files=sorted(Path(directory).glob(f"*-{kind}.pb.gz"))
            if not files:
                continue
            result=subprocess.run([tool["go"],"tool","pprof","-top","-nodecount=15",str(binary),
                                   *(str(f) for f in files)],capture_output=True,text=True,timeout=30,
                                  env={**os.environ,"GOTOOLCHAIN":"local","GOPROXY":"off"})
            if result.returncode==0:
                output[kind]=result.stdout
        return output

    def cleanup(self,scope):
        listing=subprocess.run([self.docker,"ps","-aq","--filter",f"label=lwmb.c17={scope}"],
                               capture_output=True,text=True,timeout=12,check=False)
        for item in listing.stdout.split():
            if len(item)==12 and all(ch in "0123456789abcdef" for ch in item):
                subprocess.run([self.docker,"rm","-f",item],capture_output=True,timeout=12,check=False)


def read(path):
    return json.loads(Path(path).read_bytes())
