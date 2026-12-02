"""Public 20 MiB practice traffic, with the driver outside the 64 MiB appliance cgroup."""
import json
from contextlib import nullcontext
from .managed import docker_exec
from pathlib import Path
import subprocess
import sys
import tempfile
from .materials import HERE
from .performance import load_volume
from .runtime import container,execute

def practice(root,image):
    work=root/"work"
    manifest = root / "manifest.json"
    isolated = manifest.exists() and json.loads(manifest.read_bytes()).get("probes") == "harbor-probes/3"
    store = nullcontext(None) if isolated else load_volume(image,root.parent)
    with tempfile.TemporaryDirectory(prefix="harbor-practice-",dir=root.parent) as folder, store as volume:
        private=Path(folder)
        with container(work,image,memory="64m",writable=(),mounts=[] if isolated else [(volume,"/perf","rw")],
                       private_dirs=("/perf",) if isolated else ()) as name:
            wrapper=private/"engine"
            import shlex
            wrapper.write_text("#!/bin/sh\nexec "+shlex.join(docker_exec(name,["/workspace/target/release/harbor-store","/perf/sample"]))+"\n")
            wrapper.chmod(0o700)
            command=("import json,sys;from pathlib import Path;"
                     "sys.path.insert(0,sys.argv[1]);from load import measure;"
                     "print(json.dumps(measure(Path(sys.argv[2]),20,17217,binary=sys.argv[3])))")
            try:
                run=subprocess.run([sys.executable,"-c",command,str(HERE/"public"),str(private/"order"),str(wrapper)],
                                   cwd=private,capture_output=True,text=True,timeout=180)
            except subprocess.TimeoutExpired:
                return dict(status="timeout")
            from .linux_timing import memory
            peak,events=memory(name)
            result=dict(status="complete" if run.returncode==0 else "failed",
                        peak_bytes=peak)
            if not run.returncode:
                result.update(json.loads(run.stdout))
            else:
                # Keep local paths, protected verifier details and host environment out
                # of the tool response. The engine's exit and cgroup counters suffice.
                result["memory_events"]=events
            return result
