"""Keep import evidence independent of the submitted program's stdout and stderr."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys

# crun's --preserve-fds=1 expects descriptor 3. Remap in a fresh host process
# so parallel evaluations never replace one another's descriptors.
REMAP = """
import os, sys
fd = int(sys.argv[1])
os.dup2(fd, 3, inheritable=True)
if fd == 3:
    os.set_inheritable(3, True)
else:
    os.close(fd)
os.execv(sys.argv[2], sys.argv[2:])
"""

DRAIN = """
import os, sys
with os.fdopen(int(sys.argv[1]), 'rb') as pipe:
    while block := pipe.read(65536):
        sys.stdout.buffer.write(block)
        sys.stdout.buffer.flush()
"""


@contextmanager
def channel(destination):
    read_fd,write_fd = os.pipe()
    process = None
    try:
        with Path(destination).open("xb") as journal:
            process = subprocess.Popen([sys.executable,"-I","-c",DRAIN,str(read_fd)],
                                       stdout=journal,pass_fds=(read_fd,))
        os.close(read_fd)
        read_fd = -1
        yield write_fd
    finally:
        os.close(write_fd)
        if read_fd >= 0:
            os.close(read_fd)
        if process is not None:
            try:
                status = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError("Import evidence pipe did not close")
            if status:
                raise RuntimeError("Import evidence collector exited unexpectedly")


def command_with_channel(command,fd):
    return [sys.executable,"-I","-c",REMAP,str(fd),*command]
