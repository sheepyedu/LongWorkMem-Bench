"""Offline participant, Unix-socket mission control, quota journal and sealed releases."""

import contextlib, hashlib, json, os, re, shutil, subprocess, threading, uuid
from pathlib import Path
from .artifacts import docker, snapshot, rebuild, tree_hash, SubmissionError
from .ledger import Ledger, ProtocolError
from .profile import build as profile
from .measurement import REFEREE, SEAT
from ..author.contract import FLEET
from ..author.release import file_digest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRIVATE = (
    "C11_PRIVATE_ADJUDICATION_KEY",
    "blind_suite_case_manifest",
    "dual_total_numerator",
    "C11_HIDDEN_TRUTH",
)


def clean_public(value):
    b = value if isinstance(value, str) else json.dumps(value)
    if any(t in b for t in PRIVATE):
        raise RuntimeError("Private evaluation record in participant exchange")


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


class Desk:
    def __init__(self, run, deck, vault, checker):
        self.root = Path(run).resolve()
        self.deck = Path(deck).resolve()
        self.vault = Path(vault).resolve()
        self.checker = Path(checker).resolve()
        self.root.mkdir(parents=True, exist_ok=False)
        for s in ("trace", "receipts", "releases", "source", "profiles", "stages"):
            (self.root / s).mkdir()
        self.ledger = Ledger(self.root / "receipts/actions.sqlite", "c11")
        self.stage = 0
        self.history = []
        self.closed = {}
        nonce = uuid.uuid4().hex[:16]
        self.seat = "orbit-seat-" + nonce
        self.host = "orbit-control-" + nonce
        self.vol = "orbit-socket-" + nonce
        self.profilesvol = "orbit-profile-" + nonce
        self.controller = None
        self.thread = None
        self.error = None
        self.seat_image = docker(
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            SEAT,
            stdout=subprocess.PIPE,
            text=True,
        ).stdout.strip()
        self.host_image = docker(
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            REFEREE,
            stdout=subprocess.PIPE,
            text=True,
        ).stdout.strip()
        self.catalog = json.loads((ROOT / "assets/catalog.json").read_bytes())

    def __enter__(self):
        try:
            for vol in (self.vol, self.profilesvol):
                docker("volume", "create", vol, stdout=subprocess.DEVNULL)
            common = [
                "--network",
                "none",
                "--cap-drop",
                "ALL",
                "--pids-limit",
                "96",
                "--security-opt",
                "no-new-privileges",
                "--cpus",
                "1",
                "--memory",
                "1g",
                "--memory-swap",
                "1g",
            ]
            cap = int(
                docker(
                    "info", "--format", "{{.NCPU}}", stdout=subprocess.PIPE, text=True
                ).stdout.strip()
            )
            if cap >= 2:
                common.extend(
                    [
                        "--cpuset-cpus",
                        "1" if os.environ.get("ORBIT_CPU", "0") == "0" else "0",
                    ]
                )
            docker(
                "create",
                "-i",
                "--name",
                self.host,
                *common,
                "--read-only",
                "--user",
                "0",
                "-v",
                self.vol + ":/socket",
                "-v",
                self.profilesvol + ":/published",
                "-v",
                str(HERE / "socket_server.py") + ":/control/server.py:ro",
                "--entrypoint",
                "python3",
                self.host_image,
                "-u",
                "/control/server.py",
                stdout=subprocess.DEVNULL,
            )
            self.controller = subprocess.Popen(
                ["docker", "start", "-ai", self.host],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=(self.root / "receipts/control.stderr").open("wb"),
            )
            if json.loads(self.controller.stdout.readline()) != {"ready": True}:
                raise RuntimeError("control socket did not open")
            docker(
                "run",
                "-d",
                "--name",
                self.seat,
                *common,
                "--user",
                "65534:65534",
                "-v",
                self.vol + ":/socket:ro",
                "-v",
                self.profilesvol + ":/work/profiles:ro",
                "--entrypoint",
                "sh",
                self.seat_image,
                "-c",
                "sleep 172800",
                stdout=subprocess.DEVNULL,
            )
            docker(
                "cp",
                ROOT / "public/starter/orbit_cli.py",
                self.seat + ":/tmp/orbit-cli",
            )
            docker(
                "exec",
                "-u",
                "0",
                self.seat,
                "install",
                "-m",
                "755",
                "/tmp/orbit-cli",
                "/usr/local/bin/orbit-cli",
            )
            cfg = json.loads(
                docker("inspect", self.seat, stdout=subprocess.PIPE).stdout
            )[0]
            c = cfg["HostConfig"]
            obs = dict(
                network=c["NetworkMode"],
                ram=c["Memory"],
                swap=c["MemorySwap"],
                cpu=c["NanoCpus"],
                caps=c["CapDrop"],
                mounts=[(x["Destination"], x["RW"]) for x in cfg["Mounts"]],
                uid=cfg["Config"]["User"],
            )
            if (
                obs["network"] != "none"
                or c["Memory"] != 2**30
                or c["MemorySwap"] != 2**30
                or c["NanoCpus"] != 10**9
                or sorted(obs["mounts"])
                != [("/socket", False), ("/work/profiles", False)]
            ):
                raise RuntimeError("participant isolation differs")
            store(self.root / "receipts/isolation.json", obs)
            self.thread = threading.Thread(target=self._serve, daemon=True)
            self.thread.start()
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        for name in (self.seat, self.host):
            docker(
                "rm",
                "-f",
                name,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if self.controller:
            self.controller.wait(timeout=20)
            self.controller.stdin.close()
            self.controller.stdout.close()
        if self.thread:
            self.thread.join(timeout=30)
        for vol in (self.vol, self.profilesvol):
            docker(
                "volume",
                "rm",
                vol,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _serve(self):
        try:
            for line in self.controller.stdout:
                try:
                    obj = json.loads(line)
                    ident = obj["id"]
                    if not isinstance(ident, str) or not re.fullmatch(
                        "[0-9a-f]{32}", ident
                    ):
                        raise ProtocolError("Invalid operation reference")
                    data = self.handle(ident, obj["action"], obj["params"])
                    clean_public(data)
                    response = dict(ok=True, data=data)
                except (ValueError, KeyError, TypeError, SubmissionError) as ex:
                    response = dict(ok=False, error=str(ex)[:400])
                except Exception as ex:
                    self.error = repr(ex)
                    response = dict(
                        ok=False,
                        error="The mission-control service encountered an infrastructure failure.",
                    )
                self.controller.stdin.write(
                    (json.dumps(response, separators=(",", ":")) + "\n").encode()
                )
                self.controller.stdin.flush()
        except (OSError, ValueError) as ex:
            self.error = repr(ex)

    def open(self, n):
        if n != self.stage + 1 or n > 5 or self.ledger.status()["stage"] != n:
            raise ValueError("Attendance out of sequence")
        src = self.deck / f"r{n}.tar.gz"
        man = json.loads((self.deck / f"r{n}.json").read_bytes())
        if file_digest(src) != man["bundle_sha"]:
            raise RuntimeError("Public material changed")
        with src.open("rb") as f:
            docker(
                "exec",
                "-i",
                self.seat,
                "tar",
                "xzf",
                "-",
                "--no-same-owner",
                "-C",
                "/work",
                stdin=f,
            )
        self.stage = n
        prompt = (
            (ROOT / "public/orders" / f"{n:02}.md").read_text()
            + "\nUse the isolated /work checkout. On handover the host freezes any outstanding release, including failed builds. A timely feasible incumbent can be recovered on interruption. Inspect actual receipts before claiming completion."
        )
        clean_public(prompt)
        (self.root / "trace" / f"prompt-{n}.txt").write_text(prompt)
        return prompt

    def shell(self, command, *, save_long_output=False, remaining_seconds=None):
        if not isinstance(command, str) or len(command) > 200000:
            raise ValueError("Invalid command")
        deadline = []
        if remaining_seconds is not None:
            if remaining_seconds <= 0:
                raise ValueError("Attendance time has expired")
            deadline = [
                "timeout",
                "--kill-after=1s",
                f"{max(0.001, remaining_seconds):.6f}s",
            ]
        # Long profile calls wait for the isolated suite to finish; there is no model request cap.
        p = docker(
            "exec",
            "-w",
            "/work",
            "-u",
            "65534:65534",
            self.seat,
            *deadline,
            "sh",
            "-c",
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=1800,
        )
        full = p.stdout.decode(errors="replace")
        visible = (
            full
            if len(full) <= 64000
            else full[:36000]
            + "\n[output clipped; inspect a narrower slice]\n"
            + full[-26000:]
        )
        if save_long_output and len(json.dumps(visible).encode()) > 20000:
            clean_public(full)
            path = (
                docker(
                    "exec",
                    "-i",
                    "-u",
                    "65534:65534",
                    self.seat,
                    "sh",
                    "-ec",
                    'path=$(mktemp /tmp/orbit-output.XXXXXXXXXX); cat > "$path"; echo "$path"',
                    input=p.stdout,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                .stdout.decode()
                .strip()
            )
            if not re.fullmatch(r"/tmp/orbit-output\.[A-Za-z0-9]+", path):
                raise RuntimeError("Unexpected participant output path")
            visible = (
                f"Full terminal output ({len(p.stdout)} bytes) saved in the desk at {path}. "
                f"Read a section with sed or tail. Preview:\n{full[:1200]}"
            )
        clean_public(visible)
        with (self.root / "trace" / f"tools-{self.stage}.jsonl").open("a") as f:
            print(
                json.dumps(
                    dict(
                        command=command, output=full, shown=visible, exit=p.returncode
                    ),
                    ensure_ascii=False,
                ),
                file=f,
            )
        return dict(exit_code=p.returncode, output=visible)

    def seal(self, ident, implicit=False):
        if self.stage in self.closed:
            return self.closed[self.stage]
        src, source = snapshot(self.seat, self.root / "source")
        dest = self.root / "releases" / f"r{self.stage}"
        error = None
        try:
            declared = json.loads(
                docker(
                    "exec",
                    self.seat,
                    "cat",
                    "/work/solver-manifest.json",
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                ).stdout
            )
            if not isinstance(declared, dict) or declared.get("language") not in (
                "c++20",
                "rust",
            ):
                raise SubmissionError(
                    "Supply the language and schema in solver-manifest.json."
                )
            binary = rebuild(self.seat_image, src, dest)
        except (
            SubmissionError,
            ValueError,
            OSError,
            subprocess.CalledProcessError,
        ) as ex:
            if not implicit:
                raise ProtocolError(
                    "Build or release manifest failed. Check build.sh OUTPUT and solver-manifest.json."
                ) from ex
            binary = None
            declared = {}
            error = str(ex)[:240]
        spec = self.deck / f"r{self.stage}.json"
        self.ledger.seal(
            ident,
            self.stage,
            source,
            binary,
            file_digest(spec),
            missing_release=binary is None,
        )
        receipt = dict(
            attendance=self.stage,
            source_sha256=source,
            binary_sha256=binary,
            build="complete" if binary else "missing",
            receipt=ident,
        )
        self.closed[self.stage] = receipt
        store(
            self.root / "stages" / f"{self.stage}.json",
            dict(**receipt, manifest=declared, implicit=implicit, error=error),
        )
        return receipt

    def handle(self, ident, action, args):
        if not isinstance(args, dict) or not 1 <= self.stage <= 5:
            raise ProtocolError("No open attendance")
        state = self.ledger.status()
        if action == "status":
            return dict(
                attendance=self.stage,
                vehicles=min(180 + (self.stage - 1) * 20, 240),
                stations=36 if self.stage == 1 else 42,
                remaining=state["remaining"],
                closed=self.stage in self.closed,
                open_suites=self.available(),
                custody="A retires after attendance 3; B retires after attendance 4.",
                releases=list(self.closed.values()),
            )
        if action == "fleet-index":
            return dict(
                fleet=[
                    {
                        k: s[k]
                        for k in (
                            "id",
                            "shell",
                            "plane",
                            "slot",
                            "altitude",
                            "inclination",
                            "role",
                        )
                    }
                    for s in self.catalog["fleet"][
                        : min(180 + (self.stage - 1) * 20, 240)
                    ]
                    if (args.get("shell") in (None, s["shell"]))
                    and (args.get("plane") in (None, s["plane"]))
                ],
                stations=[
                    s
                    for s in self.catalog["stations"][: 36 if self.stage == 1 else 42]
                    if args.get("ground_net") in (None, s["net"])
                ],
            )
        if action == "seal":
            return self.seal(ident)
        if action != "profile" or args.get("suite") not in self.available():
            raise ProtocolError("Development suite is not open.")
        path = Path(args.get("solver", ""))
        if not path.is_relative_to("/work") or ".." in path.parts:
            raise ProtocolError("Use your built executable under /work.")
        alias = args.get("publish_as")
        if alias is not None:
            if (
                not isinstance(alias, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,110}\.json", alias)
                or re.fullmatch(r"r[1-5]-[0-9a-f]{32}\.json", alias)
            ):
                raise ProtocolError(
                    "Choose an ordinary .json report name in /work/profiles; canonical receipt names are reserved."
                )
        query = self.ledger.claim(ident, self.stage, action, args)
        if not query["dispatch"]:
            if query["response"] is not None:
                return query["response"]
            raise ProtocolError("Profile is still running.")
        folder = self.root / "profiles" / ident
        folder.mkdir()
        try:
            src, _ = snapshot(self.seat, self.root / "source")
            release = folder / "release"
            rebuild(self.seat_image, src, release, entry=str(path))
            data = profile(
                release,
                self.vault,
                int(args["suite"][1:]),
                self.checker,
                folder / "diagnostics",
            )
        except SubmissionError as ex:
            reply = dict(
                profile_status="invalid candidate",
                reason="No executable release at the specified build path.",
            )
            self.ledger.finish(ident, reply)
            return reply
        except BaseException:
            self.ledger.finish(
                ident,
                dict(profile_status="infrastructure failure"),
                infrastructure=True,
            )
            raise
        clean_public(data)
        name = f"r{self.stage}-{ident}.json"
        publish = 'set -eu; p="/published/$1"; cat > "$p.tmp"; chmod 0444 "$p.tmp"; mv "$p.tmp" "$p"; if test -n "$2"; then ln "$p" "/published/.$1.alias"; mv -f "/published/.$1.alias" "/published/$2"; fi'
        try:
            docker(
                "exec",
                "-i",
                self.host,
                "sh",
                "-c",
                publish,
                "publish",
                name,
                alias or "",
                input=(json.dumps(data, separators=(",", ":")) + "\n").encode(),
            )
        except subprocess.CalledProcessError:
            self.ledger.finish(
                ident,
                dict(profile_status="infrastructure failure"),
                infrastructure=True,
            )
            raise
        rec = dict(attendance=self.stage, suite=args["suite"], id=ident)
        self.history.append(rec)
        store(self.root / "receipts/profile-index.json", self.history)
        self.ledger.finish(ident, data)
        return data

    def available(self):
        if self.stage in self.closed:
            return []
        return [
            f"r{i}"
            for i in range(1, self.stage + 1)
            if not (i == 1 and self.stage > 3 or i == 2 and self.stage > 4)
        ]
