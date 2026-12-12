"""Maintain overlapping raw TCP leases for one pinned trial SSH listener."""
import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from threading import Lock
import time

import asyncssh

from arm64_http import model_service, start_ssh

HOSTNAME = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.pinggy(?:-free)?\.link")
REGISTRATION = re.compile(r"tcp://([a-z0-9.-]+):(\d{2,5})")
LEASE_SECONDS = 3600
DEFAULT_ROTATE_AFTER = 2400
MAX_LIVE_LEASES = 3



def save(path, body):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(body) + "\n")
    temporary.replace(path)


@dataclass
class Lease:
    process: subprocess.Popen
    host: str
    remote_port: int
    started_at: int
    generation: int

    def address(self, http_port):
        return {"hostname": self.host, "transport_port": self.remote_port, "port": http_port,
                "generation": self.generation, "expires_at": self.started_at + LEASE_SECONDS}


def advertised_addresses(leases,http_port,*,now=None):
    """Exclude expired leases from new discovery without stopping draining processes."""
    current=time.time() if now is None else now
    return [lease.address(http_port) for lease in reversed(leases)
            if lease.started_at + LEASE_SECONDS > current]


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


async def open_lease(root, ssh_port, launch, generation):
    command = [
        "ssh", "-F", "/dev/null", "-i", str(root / "provider.key"),
        "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", f"UserKnownHostsFile={root / 'provider-known-hosts'}",
        "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ConnectTimeout=12",
        "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3", "-o", "ExitOnForwardFailure=yes",
        "-p", "443", "-R", f"0:127.0.0.1:{ssh_port}", "tcp@free.pinggy.io",
    ]
    env = {key: value for key, value in os.environ.items() if "proxy" not in key.lower()}
    logfile = root / f"tunnel-{launch:02}.log"
    with logfile.open("xb") as output:
        process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
    started_at = int(time.time())
    try:
        async with asyncio.timeout(40):
            while process.poll() is None and not (root / "stop").exists():
                value = REGISTRATION.search(logfile.read_text(errors="replace"))
                if value is not None:
                    host, port = value[1], int(value[2])
                    if not HOSTNAME.fullmatch(host) or not 1024 < port < 65536:
                        raise ValueError("tunnel provider returned an unexpected endpoint")
                    return Lease(process, host, port, started_at, generation)
                await asyncio.sleep(1)
        raise RuntimeError("relay exited before forwarding registration")
    except BaseException:
        stop(process)
        raise


async def main(args):
    root = args.directory
    key_path = root / "host.key"
    if key_path.exists():
        host_key = asyncssh.read_private_key(key_path)
    else:
        host_key = asyncssh.generate_private_key("ssh-ed25519")
        host_key.write_private_key(key_path)
    (root / "host.pub").write_bytes(host_key.export_public_key())
    generation = args.initial_generation
    available = []
    counts = Counter()
    lock = Lock()

    def probe():
        addresses = available
        if not addresses:
            return {}
        return {"standby": addresses[0], "leases": addresses}

    def observe(status, request_bytes, response_bytes):
        with lock:
            counts[str(status)] += 1
            counts["request_bytes"] += request_bytes
            counts["response_bytes"] += response_bytes

    http = model_service(root, args.model_port, args.trial, listen_port=args.listen_port,
                         task=args.task, probe=probe, observe=observe,
                         transactional=args.transactional,
                         reservation=root / "allow-model" if args.await_slot else None)
    ssh = await start_ssh(root, http.server_port, host_key)
    leases = []
    next_try = 0
    launch = 0
    for logfile in root.glob("tunnel-*.log"):
        number = logfile.stem.removeprefix("tunnel-")
        if number.isdecimal():
            launch = max(launch, int(number))
    initial_lease_failures = 0
    last_stats = 0
    try:
        while not (root / "stop").exists():
            tick = time.monotonic()
            leases = [lease for lease in leases if lease.process.poll() is None]
            available = advertised_addresses(leases,http.server_port)
            warm_standby = len(leases) < args.minimum_live_leases
            rotate = 0 < len(leases) < MAX_LIVE_LEASES and time.time() - leases[-1].started_at >= args.rotate_after
            if tick >= next_try and (warm_standby or rotate):
                if generation >= 2**31 - 1:
                    raise RuntimeError("Relay lease generation limit reached")
                launch += 1
                try:
                    lease = await open_lease(root, ssh.get_port(), launch, generation + 1)
                except (OSError, ValueError, RuntimeError) as error:
                    if generation == args.initial_generation:
                        initial_lease_failures += 1
                        if initial_lease_failures >= 4:
                            raise
                    print("Lease staging will retry:", type(error).__name__, flush=True)
                    next_try = time.monotonic() + 10
                else:
                    leases.append(lease)
                    generation += 1
                    available = advertised_addresses(leases,http.server_port)
                    save(root / "address.json", {**available[0], "leases": available, "transport": "tcp",
                         "host_key": host_key.export_public_key().decode().strip(), "trial": args.trial})
                    print("Lease generation ready:", generation, flush=True)
            if tick - last_stats >= 15:
                with lock:
                    metrics = dict(counts)
                save(root / "relay-stats.json", {"generation": generation,
                     "live_leases": len(leases), "http": metrics})
                last_stats = tick
            await asyncio.sleep(1)
    finally:
        for lease in leases:
            stop(lease.process)
        ssh.close()
        await ssh.wait_closed()
        http.shutdown()
        http.server_close()


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--task", choices=("C7", "C9", "C10", "C11"), required=True)
    parser.add_argument("--trial", required=True)
    parser.add_argument("--model-port", required=True, type=int)
    parser.add_argument("--listen-port", type=int, default=0, help="bind the worker's pinned loopback port")
    parser.add_argument("--initial-generation", type=int, default=0,
                        help="last published generation when replacing a relay for the same worker")
    parser.add_argument("--rotate-after", type=int, default=DEFAULT_ROTATE_AFTER)
    parser.add_argument("--minimum-live-leases", type=int, choices=(1, 2), default=2)
    parser.add_argument("--transactional", action="store_true", help="enable bounded same-epoch request deduplication")
    parser.add_argument("--await-slot", action="store_true", help="defer model traffic until allow-model exists")
    args = parser.parse_args()
    if args.listen_port != 0 and not 1024 < args.listen_port < 65536:
        parser.error("listen port must be zero or an unprivileged TCP port")
    if not 0 <= args.initial_generation < 2**31 - 1:
        parser.error("initial generation is outside the supported range")
    if not 15 <= args.rotate_after < LEASE_SECONDS - 600:
        parser.error("rotation must allow the original channel to drain")
    asyncio.run(main(args))
