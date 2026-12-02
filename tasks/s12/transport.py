"""Private host channel to the physically separate public archive and notebook."""

import json
import subprocess


class ContainerSeat:
    def __init__(self, image):
        self.image = image

    def __enter__(self):
        command = [
            "docker",
            "run",
            "--rm",
            "-i",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "65534:65534",
            self.image,
        ]
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        return self

    def request(self, envelope):
        self.process.stdin.write(json.dumps(envelope) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Public seat closed before its receipt")
        return json.loads(line)

    def __exit__(self, *_):
        self.process.stdin.close()
        try:
            status = self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise
        finally:
            self.process.stdout.close()
        if status:
            raise RuntimeError(f"Seat exited with status {status}")
