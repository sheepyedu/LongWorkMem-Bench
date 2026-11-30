"""Independent device process. Only the Unix endpoint is shared with the appliance."""
import json
from pathlib import Path
import signal
import sys
from .device import serve

def main(endpoint,log):
    from .vfs import Disk
    class RecordingDisk(Disk):
        def execute(self, op,*args):
            super().execute(op,*args)
            with log.open("a") as stream:
                values=[list(x) if isinstance(x,bytes) else x for x in args]
                stream.write(json.dumps([op,*values])+"\n")
    with serve(endpoint, RecordingDisk()):
        endpoint.chmod(0o777)
        signal.pause()

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
