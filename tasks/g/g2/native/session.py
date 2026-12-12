"""Keep an untrusted .NET game separate from its trusted input and output display."""

from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import tempfile
from time import sleep
from uuid import uuid4

from .pipe import Pipe, ProtocolError


ARROWS = {"up": "Up", "down": "Down", "left": "Left", "right": "Right", "wait": "space", "undo": "z", "restart": "r"}
LIMITS = [
    "docker", "run", "--rm", "--pull=never", "-i", "--network", "none", "--read-only",
    "--memory", "2g", "--pids-limit", "196", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
    "--tmpfs", "/tmp:rw,exec,nosuid,size=384m", "--env", "HOME=/tmp", "--log-driver", "none",
]


class Session:
    def __init__(self, project, config, display_image):
        self.project = project
        self.player_image = config["image"]
        self.display_image = display_image
        self.scope = ExitStack()
        self.game = None
        self.width, self.height = 1280, 800
        self.batch_supported = None

    def __enter__(self):
        try:
            folder = Path(self.scope.enter_context(tempfile.TemporaryDirectory(prefix="g2-desktop-")))
            self.sockets, self.profile = folder / "sockets", folder / "profile"
            self.sockets.mkdir(mode=0o777)
            self.sockets.chmod(0o1777)
            self.profile.mkdir()
            self.server_name = str(uuid4())
            self.screen = Pipe(LIMITS + ["--name", self.server_name, "--volume", f"{self.sockets}:/tmp/.X11-unix:rw",
                                         self.display_image])
            self.scope.callback(self._stop, self.screen, self.server_name)
            self.display = self.screen.call("ready", timeout=15)
            self._launch()
            self.scope.callback(self._close_game)
            return self
        except Exception:
            self._close_game()
            self.scope.close()
            raise

    def __exit__(self, *_):
        self.scope.close()

    @staticmethod
    def _stop(pipe, name):
        try:
            pipe.close()
        finally:
            subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=False, timeout=10)

    def _close_game(self):
        if self.game:
            self._stop(self.game, self.game_name)
            self.game = None

    def _launch(self):
        self.game_name = str(uuid4())
        self.game = Pipe(LIMITS + [
            "--name", self.game_name, "--user", f"{os.getuid()}:{os.getgid()}",
            "--env", f"DISPLAY={self.display}", "--env", "XDG_DATA_HOME=/profile",
            "--volume", f"{self.sockets}:/tmp/.X11-unix:ro", "--volume", f"{self.profile}:/profile:rw",
            "--volume", f"{self.project.resolve()}:/project:ro", "--entrypoint", "/usr/local/bin/ruleshift-play",
            self.player_image, "/project", "--width", str(self.width), "--height", str(self.height), "--automation",
        ])
        self.game.call("getState", timeout=55)

    def restart(self):
        self._close_game()
        self._launch()

    def press(self, key, mode="tap", delay=0.018):
        self.screen.call("key", [ARROWS.get(key, key), mode])
        sleep(delay)

    def point(self, x, y, *, click=False):
        self.screen.call("pointer", [int(x), int(y), click])
        sleep(0.025)

    def paste(self, value):
        self.screen.call("paste", value)
        sleep(0.045)

    def resize(self, width, height):
        self.width, self.height = width, height
        self.screen.call("resize", [width, height])
        for _ in range(18):
            sleep(0.02)
            layout = self.game.call("layout")
            if isinstance(layout, dict) and (layout.get("width"), layout.get("height")) == (width, height):
                return
        raise ProtocolError("The native window did not adapt to the resized display")

    def image(self):
        return self.screen.call("image", timeout=8)

    def memory(self):
        # Some managed Docker daemons return 0B / 0B from stats. Sample the
        # same resident-set metric before and after, including child processes.
        table = subprocess.check_output(["docker", "top", self.game_name, "-eo", "pid,rss"],
                                        text=True, timeout=8, stderr=subprocess.DEVNULL).splitlines()
        if not table or table[0].split() != ["PID", "RSS"]:
            raise ValueError("Unavailable native process memory measurement")
        kib = sum(int(row.split()[1]) for row in table[1:] if len(row.split()) == 2)
        if kib <= 0:
            raise ValueError("Missing resident memory measurement")
        return kib * 1024
