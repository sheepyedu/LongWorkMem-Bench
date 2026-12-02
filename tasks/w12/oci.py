"""W12 role-specific OCI profiles based on the validated offline C8 namespace layout."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from tasks.c8.oci import Container as BaseContainer, SOCKET_DIR, config

ROLE_UID={"participant":62421,"host-sim":62422}


class Container(BaseContainer):
    def __init__(self,runtime,state_dir,role,image,args,mounts,*,memory_limit=None,**popen_options):
        base=Path(state_dir).resolve()
        base.mkdir(parents=True,exist_ok=True)
        self.bundle=TemporaryDirectory(prefix="w12-bundle-",dir=base)
        path=Path(self.bundle.name)
        path.chmod(0o711)
        try:
            spec=config(role,image,args,mounts,memory_limit=memory_limit)
            if os.geteuid()==0:
                for mapping in ("uidMappings","gidMappings"):
                    spec["linux"][mapping][0]["hostID"]=ROLE_UID[role]
            # The office permits executing the participant's own files inside its namespace.
            if role=="participant":
                for m in spec["mounts"]:
                    if m["destination"]=="/work":
                        m["options"]=[o for o in m["options"] if o!="noexec"]
            (path/"config.json").write_text(json.dumps(spec))
            self.pidfile=path/"pid"
            self.name="gridspan-"+uuid4().hex
            self.runtime=[str(Path(runtime).resolve()),"--cgroup-manager=disabled","--root",str(base)]
            self.process=subprocess.Popen([*self.runtime,"run","--bundle",str(path),"--pid-file",
                                          str(self.pidfile),self.name],**popen_options)
        except BaseException:
            self.bundle.cleanup()
            raise

