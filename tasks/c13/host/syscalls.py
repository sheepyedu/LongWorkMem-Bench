"""Host-owned exec and executable file-mapping journal for a single OCI run."""
import json
from pathlib import Path, PurePosixPath
import re

from .elf_audit import SYSTEM_LIBRARY

MARKER = "/opt/c13-verifier/measurement-start"
FRONTEND_MARKER = "/opt/c13-desk/stage_bridge.py"
RECORD = re.compile(r"^(\d+)\s+(.*)$")
MAPPING = re.compile(r"^mmap(?:2)?\([^,]*,[^,]*,\s*([^,]*),[^,]*,\s*(-?\d+)(?:<([^>]*)>)?,")
SYSTEM_PATH = re.compile(r"/(?:usr/)?lib(?:64)?(?:/[\w.-]+-linux-gnu(?:eabihf)?)?")
PLATFORM_DECIMAL = re.compile(r"/usr/lib/python3\.12/lib-dynload/_decimal\.cpython-312-(?:x86_64|aarch64)-linux-gnu\.so")
THREAD_RESUME = re.compile(r"^<\.\.\. (\w+) resumed>(.*)")


def traced_command(runtime_command, trace_path):
    return ["/usr/bin/strace","-f","-qq","-yy","-s","256","-e","trace=%memory,%process",
            "-o",str(trace_path),*runtime_command]


def audit_trace(trace_path, artifacts):
    admitted = {"/workspace/submission/"+p for p in artifacts}
    with Path(trace_path).open(encoding="utf-8",errors="replace") as stream:
        return _scan(stream,admitted)


def completed_calls(stream):
    pending = {}
    for line in stream:
        match = RECORD.match(line.rstrip())
        if not match:
            continue
        pid,call = match.groups()
        if call.endswith("<unfinished ...>"):
            pending[pid] = call.removesuffix("<unfinished ...>")
            continue
        resume = THREAD_RESUME.match(call)
        if resume:
            if pid not in pending:
                raise ValueError("Trace resumed without corresponding syscall")
            call = pending.pop(pid) + resume[2]
        yield call


def frontend_process_boundary(stream):
    """Require one frontend process after the trusted OCI interpreter starts."""
    calls = completed_calls(stream)
    for call in calls:
        mapping = MAPPING.match(call)
        if mapping and mapping[3]==FRONTEND_MARKER and re.search(r"\)\s+=\s+0x[0-9a-f]+$",call):
            break
    else:
        raise ValueError("Missing trusted frontend start in syscall trace")
    for call in calls:
        if call.startswith(("execve(", "execveat(", "fork(", "vfork(")):
            return False
        if call.startswith(("clone(", "clone3(")) and "CLONE_THREAD" not in call:
            return False
    return True


def _scan(stream,admitted):
    active = False
    findings = []
    mappings = set()
    archives = set()
    for call in completed_calls(stream):
        mapped = MAPPING.match(call)
        success = bool(re.search(r"\)\s+=\s+0x[0-9a-f]+$",call))
        if mapped and success and mapped[3] == MARKER:
            active = True
            continue
        if not active:
            continue
        if call.startswith(("execve(","execveat(")):
            # Attempting a post-bootstrap exec is itself a contract violation.
            findings.append({"layer":"L5","kind":"illegal_exec","syscall":call.partition("(")[0]})
        if mapped and success and mapped[3] and "PROT_READ" in mapped[1] and "PROT_WRITE" not in mapped[1]:
            match = re.fullmatch(r"/opt/c13-verifier/frozen_v1/(report-\d\d\.sgast)", mapped[3])
            if match:
                archives.add(match[1])
        if not mapped or not success or "PROT_EXEC" not in mapped[1] or mapped[2] == "-1":
            continue
        path = mapped[3]
        if not path:
            raise ValueError("Trace lost the path of an executable file mapping")
        mappings.add(path)
        parsed = PurePosixPath(path)
        if path in admitted:
            continue
        # The image's CPython decimal extension is part of the interpreter boundary.
        if PLATFORM_DECIMAL.fullmatch(path):
            continue
        if SYSTEM_PATH.fullmatch(str(parsed.parent)) and SYSTEM_LIBRARY.fullmatch(parsed.name):
            continue
        findings.append({"layer":"L5","kind":"illegal_library","path":path})
    if not active:
        raise ValueError("Missing trusted workload start in syscall trace")
    return {"findings":findings,"executable_files":sorted(mappings),"mapped_archives":sorted(archives)}


def write_journal(result,path):
    with Path(path).open("w",encoding="utf-8") as out:
        for finding in result["findings"]:
            out.write(json.dumps(finding,sort_keys=True)+"\n")
