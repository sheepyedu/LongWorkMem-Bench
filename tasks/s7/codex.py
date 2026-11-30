"""One blinded district v3 inquiry on native Codex app-server."""

import argparse
import getpass
import json
import os
import subprocess
from pathlib import Path

from tasks.codex_client import Client

from .district import corpus
from .district3 import BRIEF, EDITION, TOOL, DistrictSession, Library


def run(dest, assets, url):
    lib = Library(corpus(assets / "game.db"))
    dest.mkdir(mode=0o700, parents=True)
    (dest / "trace").mkdir()
    game = DistrictSession(lib, dest / "receipts.sqlite", assets)
    model = "gpt-6.1-terra"
    meta = {
        "edition": EDITION,
        "model": model,
        "effort": "medium",
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "status": "running",
    }
    manifest = dest / "manifest.json"
    manifest.write_text(json.dumps(meta))

    def dispatch(name, args):
        return game.request(args)

    with Client(dest, model, "medium", provider_url=url) as client:
        meta["thread"] = client.start(
            BRIEF,
            [TOOL],
            language="en",
            seat_instructions="Use only investigate. Work independently and continue until the host case status is CLOSED.",
        )
        manifest.write_text(json.dumps(meta))
        turn = 0
        while not game.replay()["complete"]:
            turn += 1
            client.turn(
                turn,
                "Continue the investigation until the host case status is CLOSED.",
                dispatch,
                image_results=True,
            )
    grade = game.replay()
    (dest / "grade.json").write_text(json.dumps(grade, indent=2))
    meta.update(status="complete", turns=turn)
    manifest.write_text(json.dumps(meta))
    print(grade["score"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    p.add_argument("--assets", type=Path, required=True)
    p.add_argument("--provider-url", default=os.getenv("OPENAI_BASE_URL"))
    a = p.parse_args()
    if a.provider_url and not os.getenv("OPENAI_API_KEY"):
        os.environ["OPENAI_API_KEY"] = getpass.getpass("Provider credential: ")
    run(a.dest.resolve(), a.assets.resolve(), a.provider_url)
