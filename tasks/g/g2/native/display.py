#!/usr/bin/python3
"""Private X11 output for one isolated desktop and physical input injection."""

import argparse
from base64 import b64encode
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image
from Xlib import X, XK, display
from Xlib.error import BadDrawable, BadWindow, DisplayConnectionError
from Xlib.ext import xtest


class Display:
    def __init__(self, number):
        self.name = f":{number}"
        self.server = subprocess.Popen([
            "Xvfb", self.name, "-screen", "0", "1280x800x24", "-noreset",
            "-nolisten", "tcp", "-ac",
        ], stdout=subprocess.DEVNULL)
        try:
            sock = Path(f"/tmp/.X11-unix/X{number}")
            for _ in range(100):
                if self.server.poll() is not None:
                    raise RuntimeError("Xvfb ended before the display was available")
                if sock.exists():
                    try:
                        self.client = display.Display(self.name)
                        break
                    except DisplayConnectionError:
                        pass
                time.sleep(0.025)
            else:
                raise RuntimeError("Xvfb did not create its Unix socket")
        except BaseException:
            self.server.terminate()
            self.server.wait(timeout=4)
            raise
        self.root = self.client.screen().root
        self.size = (1280, 800)
        self.focused = None

    def window(self):
        for window in reversed(self.root.query_tree().children):
            # QueryTree is a snapshot. A temporary SDL window may be destroyed
            # before its geometry or visibility is read. Inspect the next child
            # without replaying the input or relaxing the action deadline.
            try:
                size = window.get_geometry()
                if size.width >= 160 and size.height >= 160 and window.get_attributes().map_state == X.IsViewable:
                    return window
            except (BadDrawable, BadWindow):
                continue
        raise RuntimeError("Native application has no mapped window")

    def focus(self):
        current = self.window()
        if current != self.focused:
            self.focused = current
            self.focused.set_input_focus(X.RevertToParent, X.CurrentTime)
            self.client.sync()

    def key(self, symbol, mode="tap"):
        self.focus()
        modifiers = []
        if symbol.startswith("Ctrl+"):
            modifiers.append(self.client.keysym_to_keycode(XK.string_to_keysym("Control_L")))
            symbol = symbol[5:]
        code = self.client.keysym_to_keycode(XK.string_to_keysym(symbol))
        if not code:
            raise ValueError(f"Unknown X11 key {symbol}")
        for modifier in modifiers:
            xtest.fake_input(self.client, X.KeyPress, modifier)
        if mode in ("tap", "down"):
            xtest.fake_input(self.client, X.KeyPress, code)
        if mode in ("tap", "up"):
            xtest.fake_input(self.client, X.KeyRelease, code)
        for modifier in reversed(modifiers):
            xtest.fake_input(self.client, X.KeyRelease, modifier)
        self.client.sync()

    def resize(self, size):
        self.window().configure(x=0, y=0, width=size[0], height=size[1])
        self.client.sync()
        self.size = tuple(size)

    def image(self):
        self.window()
        w, h = self.size
        raw = self.root.get_image(0, 0, w, h, X.ZPixmap, 0xFFFFFF)
        image = Image.frombytes("RGB", self.size, raw.data, "raw", "BGRX")
        sink = BytesIO()
        image.save(sink, format="PNG", compress_level=3)
        return b64encode(sink.getvalue()).decode()

    def call(self, op, value):
        if op == "ready":
            return self.name
        if op == "resize":
            self.resize(value)
        elif op == "key":
            self.key(*value)
        elif op == "pointer":
            self.focus()
            x, y, click = value
            xtest.fake_input(self.client, X.MotionNotify, x=x, y=y)
            if click:
                xtest.fake_input(self.client, X.ButtonPress, 1)
                xtest.fake_input(self.client, X.ButtonRelease, 1)
            self.client.sync()
        elif op == "paste":
            subprocess.run(["xclip", "-selection", "clipboard", "-i"], input=value.encode(),
                           env={**os.environ, "DISPLAY": self.name}, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True, timeout=3)
            self.key("Ctrl+a")
            self.key("Ctrl+v")
        elif op == "image":
            return self.image()
        else:
            raise ValueError(f"Unknown display operation {op}")
        return None

    def close(self):
        self.client.close()
        self.server.terminate()
        self.server.wait(timeout=4)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--display", type=int, default=91)
    args = parser.parse_args()
    compositor = Display(args.display)
    try:
        for line in sys.stdin:
            request = json.loads(line)
            try:
                data = compositor.call(request["op"], request.get("value"))
                result = dict(id=request["id"], ok=True, data=data)
            except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
                result = dict(id=request["id"], ok=False, error=str(exc))
            print(json.dumps(result, separators=(",", ":")), flush=True)
    finally:
        compositor.close()


if __name__ == "__main__":
    main()
