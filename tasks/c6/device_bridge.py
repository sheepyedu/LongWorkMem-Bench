"""Forward device packets over two attached stdio streams on network-disabled desks."""
from contextlib import contextmanager
import subprocess
from .managed import docker_exec


# The appliance endpoint exposes only the existing newline-delimited device protocol.
COMMON = """
import socket, sys
def transfer(stream, dest):
    packet = stream.readline(8 << 20)
    if not packet.endswith(b'\\n'):
        raise EOFError('incomplete device packet')
    dest.write(packet)
    dest.flush()
"""
CONNECT = COMMON + """
for line in sys.stdin.buffer:
    with socket.socket(socket.AF_UNIX) as conn:
        conn.connect(sys.argv[1])
        conn.sendall(line)
        with conn.makefile('rb') as incoming:
            transfer(incoming, sys.stdout.buffer)
"""
LISTEN = COMMON + """
with socket.socket(socket.AF_UNIX) as listener:
    listener.bind(sys.argv[1])
    listener.listen()
    while True:
        conn, _ = listener.accept()
        with conn, conn.makefile('rwb') as client:
            transfer(client, sys.stdout.buffer)
            transfer(sys.stdin.buffer, client)
"""


@contextmanager
def bridge(recorder, appliance, path):
    with subprocess.Popen(docker_exec(recorder, ["python3", "-u", "-c", CONNECT, path]),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as remote:
        try:
            with subprocess.Popen(docker_exec(appliance, ["python3", "-u", "-c", LISTEN, path]),
                                  stdin=remote.stdout, stdout=remote.stdin) as local:
                try:
                    yield
                finally:
                    local.terminate()
        finally:
            remote.terminate()
