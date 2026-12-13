"""Build a platform-matched black-box inspection client outside the participant checkout."""
from .managed import docker_run
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from .materials import HERE

def build(work,image):
    with tempfile.TemporaryDirectory(prefix="harbor-legacy-",dir=work.parent) as folder:
        stage=Path(folder)
        shutil.copytree(HERE/"legacy-build/src",stage/"src")
        (stage/"Cargo.toml").write_text('[package]\nname="v0-inspector"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nserde_json={path="/workspace/vendor/serde_json-1.0.140"}\ncrc32fast={path="/workspace/vendor/crc32fast-1.4.2"}\n')
        r=subprocess.run(docker_run(["docker","run","--rm","--pull=never","--network","none","--cap-drop","ALL",
                         "--user",f"{os.getuid()}:{os.getgid()}",
                         "-v",f"{work.resolve()}:/workspace:ro","-v",f"{stage}:/build","-w","/build"],image,
                         ["cargo","build","--release","--offline"]),capture_output=True,text=True)
        if r.returncode:
            raise RuntimeError("Legacy build failed: "+r.stderr[-1500:])
        shutil.copy2(stage/"target/release/v0-inspector",work/"legacy/v0-inspector")
