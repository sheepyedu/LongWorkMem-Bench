"""Capture lossless PNGs of the native X11 window. Run from the repository root."""

import argparse
from base64 import b64decode
from pathlib import Path
from time import sleep

from tasks.g.g2 import suite
from tasks.g.g2.native.session import Session

HERE = Path(__file__).resolve().parent


def capture(destination):
    destination.mkdir(exist_ok=True, parents=True)
    with Session(HERE / "game", {"image": suite.IMAGE}, suite.DISPLAY_IMAGE) as session:
        api = session.game.call

        def select(name, click=True):
            (box,) = [p["box"] for p in api("layout")["elements"] if p["id"] == name]
            x, y, w, h = box
            session.point(x + w // 2, y + h // 2, click=click)
            sleep(0.07)

        def shot(name, actions="", hover=None):
            for key in actions.split():
                session.press(key, delay=0.06)
            session.point(2, 2)
            if hover:
                select(hover, False)
            sleep(0.14)
            state = api("getState")
            print(name, state["levelId"], state["phase"], state["stepCount"], flush=True)
            (destination / f"{name}.png").write_bytes(b64decode(session.image(), validate=True))

        shot("01-first-light")
        select("level:lesson-2")
        shot("02-loose-letters", "right right right right")
        select("level:season_1")
        shot("03-ember-foundry", "right down down right right right")
        select("level:season_2")
        shot("04-sky-ferry", "down down right down right up up up", "active-rule:4")
        select("editor")
        select("palette:ember:object")
        shot("05-workshop")
        select("editor")
        select("mode:classic")
        select("level:lab-2")
        session.resize(820, 640)
        shot("06-clockwork-lock")
        select("level:lesson-3")
        shot("07-turn-the-key", "up up right right right right right right up up")
        assert api("getState")["phase"] == "won"
        select("import")
        shot("08-replay-desk")
        session.resize(1280, 800)
        select("field:save-json")
        session.paste((HERE / "examples" / "playthrough.json").read_text(encoding="utf-8"))
        select("history:watch")
        select("film:pause")
        for _ in range(3):
            select("film:next")
        for _ in range(5):
            select("film:forward")
        shot("09-deep-well")
        state = api("getState")
        assert state["levelId"] == "lab-1" and state["stepCount"] == 5


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=HERE / "shots")
    capture(parser.parse_args().destination)
