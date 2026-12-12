#!/usr/bin/python3
"""Build and preview an offline RuleShift desktop build."""

import argparse
from base64 import b64decode
import json
import os
from pathlib import Path
import time

from display import Display
from pipe import Pipe

KEYS = dict(up="Up", down="Down", left="Left", right="Right", wait="space", undo="z", restart="r")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--size", choices=("1280x800", "820x640"), default="1280x800")
    parser.add_argument("--level")
    parser.add_argument("--keys", default="")
    parser.add_argument("--editor", action="store_true")
    args = parser.parse_args()
    width, height = map(int, args.size.split("x"))
    screen = Display(92)
    player = None
    try:
        os.environ["DISPLAY"] = screen.name
        player = Pipe(["/usr/local/bin/ruleshift-play", str(args.project), "--width", str(width),
                       "--height", str(height), "--automation"])
        state = player.call("getState", timeout=50)

        def click(element):
            nodes = player.call("layout")["elements"]
            match = [node["box"] for node in nodes if node["id"] == element]
            if len(match) != 1:
                raise ValueError(f"Expected one {element} control")
            x, y, w, h = match[0]
            screen.call("pointer", [x + w // 2, y + h // 2, True])
            time.sleep(0.035)

        if state.get("phase") == "menu":
            try:
                click("start")
            except ValueError:
                pass
        if args.level:
            click("level:" + args.level)
        for key in filter(None, args.keys.split(",")):
            screen.key(KEYS.get(key, key))
            time.sleep(0.035)
        if args.editor:
            click("editor")
        screen.size = (width, height)
        args.destination.write_bytes(b64decode(screen.image(), validate=True))
        state = player.call("getState")
        print(json.dumps({key: state.get(key) for key in ("levelId", "phase", "ruleset", "stepCount")}
                         | {"image": str(args.destination), "diagnostics": player.diagnostics()}))
    finally:
        if player:
            player.close()
        screen.close()


if __name__ == "__main__":
    main()
