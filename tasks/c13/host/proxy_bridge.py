"""Bridge a per-run Unix socket exclusively to one host loopback audit proxy."""
import argparse
import asyncio
import os
from pathlib import Path


async def forward(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()


async def serve(path, port, uid):
    async def client(reader, writer):
        upstream = None
        try:
            upstream_reader, upstream = await asyncio.open_connection("127.0.0.1", port)
            await asyncio.gather(forward(reader, upstream), forward(upstream_reader, writer))
        except (OSError, ConnectionError):
            pass
        finally:
            writer.close()
            if upstream is not None:
                upstream.close()

    if path.exists():
        raise FileExistsError(path)
    server = await asyncio.start_unix_server(client, path=path)
    try:
        os.chown(path, uid, -1)
        path.chmod(0o600)
        async with server:
            await server.serve_forever()
    finally:
        path.unlink(missing_ok=True)


RELAY_SUPERVISOR = """
import socket, subprocess, sys, time
relay = subprocess.Popen(["socat", "TCP4-LISTEN:3128,bind=127.0.0.1,reuseaddr,fork",
                          "UNIX-CONNECT:/run/sql-desk/egress.sock"])
try:
    for _ in range(100):
        if relay.poll() is not None:
            raise RuntimeError("Participant proxy relay exited")
        try:
            socket.create_connection(("127.0.0.1", 3128), timeout=.2).close()
            break
        except OSError:
            time.sleep(.02)
    else:
        raise TimeoutError("No participant proxy listener")
    sys.exit(subprocess.call(sys.argv[1:]))
finally:
    relay.terminate()
    relay.wait()
"""


def with_agent_relay(argv):
    return ["/usr/bin/python3", "-I", "-c", RELAY_SUPERVISOR, *argv]


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["--agent"] and sys.argv[2:]:
        os.execv("/usr/bin/python3", with_agent_relay(sys.argv[2:]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("socket", type=Path)
    parser.add_argument("proxy_port", type=int)
    parser.add_argument("agent_host_uid", type=int)
    args = parser.parse_args()
    asyncio.run(serve(args.socket, args.proxy_port, args.agent_host_uid))
