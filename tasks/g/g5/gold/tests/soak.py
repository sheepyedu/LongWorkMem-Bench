"""Non-scoring qualification. Run only on the locally built author executable."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import pty
import select
from statistics import median
import struct
import subprocess
import tempfile
import termios
import time

from tasks.creation import desk
from tasks.g.g5 import eval_driver as d, history, performance, suite


def interactive(build):
    """Drive a real pseudo-terminal and check recovery of the Linux line discipline."""
    with tempfile.TemporaryDirectory(prefix="g5-tty-") as home:
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 104, 0, 0))
        before = termios.tcgetattr(slave)
        argv = [d.executable(build), "--play", "--class", "Strider", "--id", "guest"]
        p = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, cwd=home)
        try:

            def read_until(needle):
                data = b""
                deadline = time.monotonic() + 5
                while needle not in data:
                    if time.monotonic() > deadline:
                        raise RuntimeError(f"TTY timeout waiting for {needle!r}")
                    if select.select([master], [], [], 0.25)[0]:
                        data = (data + os.read(master, 65536))[-260000:]
                return data

            read_until(b"CINDERCRYPT")
            os.write(master, b" d:hire bow\r:order helm 3 1\rk")
            read_until(b"g5-guest.json")
            save = json.loads((Path(home) / "g5-guest.json").read_text())["payload"]
            assert (
                save["x"] == 2
                and save["merc"] == "bow"
                and save["items"][0]["base"] == "helm"
            )
            os.write(master, b"dlfp")
            read_until(b".png")
            assert next(Path(home).glob("g5-guest-*.png")).stat().st_size > 12000
            os.write(master, b"v")
            read_until("▀".encode())
            os.write(master, b"v")
            read_until(b"CINDERCRYPT")
            os.write(master, b" c")
            read_until(b"CLEAR")
            os.write(master, b"n")
            read_until(b"Kite")
            os.write(master, b"q")
            read_until(b"\x1b[?1049l")
            assert p.wait(timeout=2) == 0 and termios.tcgetattr(slave) == before
            return dict(
                text=True,
                pixels=True,
                shop=True,
                saved=True,
                advanced=True,
                tty_restored=True,
            )
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            os.close(master)
            os.close(slave)


def wires(build, image):
    with d.session(build, image) as c:
        c.start("Arcanist", seed=81)
        s = c.state()
        for raw in (b"{", b"[]", b"null", b"\xff", b'{"method":"unknown"}'):
            assert "error" in c.line(raw, 5)
        assert c.state() == s
        assert c.rpc(
            "create_char", reject=True, **{"class": "Missing", "skills": {"test": 4}}
        )
        assert c.rpc("step_ticks", reject=True, ticks=-1)
        assert c.rpc("grant_item", reject=True, item={"id": "moth", "x": 10})
        assert c.state() == s and not c.err
        assert c.clean_exit()
    with tempfile.TemporaryDirectory(prefix="g5-journal-") as home:
        with d.session(build, image, storage=home) as c:
            c.start(mode="Hardcore", id="meridian")
            live = c.save()
            c.act({"op": "receive", "element": "arc", "amount": 100000})
            assert c.state()["hp"] == 0
            dead = c.save()
        with d.session(build, image, storage=home) as c:
            c.start()
            before = c.state()
            for method in ("load_save", "import_save"):
                for save in [live, dead]:
                    assert c.rpc(method, reject=True, save=save)
            assert c.rpc("create_char", id="meridian", mode="Standard", reject=True)
            tape = dict(
                version="current",
                char={"mode": "Hardcore", "id": "meridian"},
                seed=9,
                frames=[[]],
            )
            assert c.rpc("replay", replay=tape, reject=True)
            assert c.state() == before
    with tempfile.TemporaryDirectory(prefix="g5-default-") as home:
        with d.session(build, image, storage=home) as c:
            c.start(mode="Hardcore")
            c.act({"op": "receive", "element": "arc", "amount": 100000})
            assert c.state()["hp"] == 0
        with d.session(build, image, storage=home) as c:
            assert c.state()["id"] != "hero"
            c.rpc("init", seed=72)
            assert c.rpc("create_char", reject=True)
            c.rpc("create_char", id="second")
            assert c.state()["id"] == "second"
    return dict(rejected_wire=5, invalid_actions=3, cross_process_retirement=True, retired_default=True)


def soak(build, image):
    workload = [(0, 1), (17, 5), (20, 123), (766291401, 7500), (2**32 - 1, 7500)]
    expected = [performance.oracle(*job) for job in workload]
    rows = []
    with d.session(build, image, meter=True) as c:
        c.start("Ossuary", lab=False, seed=811, zone=12)
        original = c.state()
        for i in list(range(3)) + [3, 4] * 32:
            seed, ticks = workload[i]
            report = c.rpc("stress_dungeon", seed=seed, ticks=ticks)
            assert report == expected[i]
            rows.append(dict(seed=seed, **report, **c.sample))
        assert c.state() == original
    cold = rows[3:]
    rss = [v for row in cold for v in row["rss"]]
    return dict(
        requests=len(rows),
        full_runs=len(cold),
        frames=sum(s["ticks"] for s in cold),
        cpu_median=median(row["cpu"] for row in cold),
        peak_kib=max(rss),
        min_kib=min(rss),
        tail_delta_kib=rss[-1] - rss[0],
        oracle_equal=True,
        state_unchanged=True,
        samples=rows,
    )


def legacy_check(build, image, path):
    out = {}
    for i in history.GENERATIONS:
        tag = f"v{i:02}"
        original = path / "sealed-evidence" / str(i) / "player-evidence"
        receipt = desk.read(original / f"receipt_{tag}.json")
        with d.session(build, image) as c:
            assert history.verify(c, path, i)
        out[tag] = dict(
            frames=len(receipt["frames"]),
            final=receipt["frames"][-1]["hash"],
            save_sha256=desk.file_digest(original / f"save_{tag}.json"),
            tape_sha256=desk.file_digest(original / f"replay_{tag}.json"),
        )
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build", type=Path)
    p.add_argument(
        "--legacy",
        type=Path,
        required=True,
        help="original reference run with sealed-evidence",
    )
    args = p.parse_args()
    build = args.build.resolve()
    image = desk.image_id(suite.IMAGE)
    assert d.static_elf(d.executable(build))
    results = dict(
        binary=desk.file_digest(d.executable(build)),
        image=image,
        terminal=interactive(build),
        protocol=wires(build, image),
    )
    for env, target in [("host", None), ("guest", image)]:
        results[env] = legacy_check(build, target, args.legacy)
    assert results["guest"] == results["host"]
    results["soak"] = soak(build, image)
    desk.write(build / "g5-qualification.json", results)
    del results["soak"]["samples"]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
