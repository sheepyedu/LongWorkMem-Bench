"""Public 20 MiB practice traffic, with the driver outside the 64 MiB appliance cgroup."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from .materials import HERE
from .performance import load_volume
from .runtime import container,execute

def practice(root,image):
    work=root/"work"
    with tempfile.TemporaryDirectory(prefix="harbor-practice-",dir=root.parent) as folder, load_volume(image) as volume:
        private=Path(folder)
        with container(work,image,memory="64m",writable=(),mounts=[(volume,"/perf","rw")]) as name:
            wrapper=private/"engine"
            wrapper.write_text(f"#!/bin/sh\nexec docker exec -i {name} /workspace/target/release/harbor-store /perf/sample\n")
            wrapper.chmod(0o700)
            command=("import json,sys;from pathlib import Path;"
                     "sys.path.insert(0,sys.argv[1]);from load import measure;"
                     "print(json.dumps(measure(Path(sys.argv[2]),20,17217,binary=sys.argv[3])))")
            try:
                run=subprocess.run([sys.executable,"-c",command,str(HERE/"public"),str(private/"order"),str(wrapper)],
                                   cwd=private,capture_output=True,text=True,timeout=180)
            except subprocess.TimeoutExpired:
                return dict(status="timeout")
            peak=execute(name,["cat","/sys/fs/cgroup/memory.peak"])
            result=dict(status="complete" if run.returncode==0 else "failed",
                        peak_bytes=int(peak["stdout"].strip()) if peak["status"]==0 else None)
            if not run.returncode:
                result.update(json.loads(run.stdout))
            else:
                # Keep local paths, protected verifier details and host environment out
                # of the tool response. The engine's exit and cgroup counters suffice.
                result["memory_events"]=execute(name,["cat","/sys/fs/cgroup/memory.events"])["stdout"]
            return result
