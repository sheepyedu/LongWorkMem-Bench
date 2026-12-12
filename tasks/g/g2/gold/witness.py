"""Solve the authored levels independently. Make replayable game files, not screenshots."""

import json
from pathlib import Path

from tasks.g.g2 import oracle, solver, suite
from tasks.g.g2.native.session import Session

HERE = Path(__file__).resolve().parent
ROOMS = ("lesson-1", "lesson-2", "lesson-3", "lab-1", "lab-2", "season_1", "season_2")


def write(name, data):
    (HERE / "examples" / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def rooms():
    for name in ROOMS:
        yield json.loads((HERE / "game" / "levels" / f"{name}.json").read_text(encoding="utf-8"))


def produce():
    bundle = []
    routes = []
    with Session(HERE / "game", {"image": suite.IMAGE}, suite.DISPLAY_IMAGE) as session:
        game = session.game.call
        for room in rooms():
            search = solver.solve(room, "B", max_depth=75)
            if search.status != "solved":
                raise ValueError(search.status)
            solution = list(search.actions)
            game("loadLevel", room)
            live = game("runReplay", solution)
            expected = [oracle.state_hash(frame) for frame in oracle.replay(room, solution, "B")]
            assert expected == live["hashes"] and live["state"]["phase"] == "won"
            route = dict(id=room["id"], title=room["meta"]["title"], actions=solution,
                         depth=search.depth, finalHash=expected[-1])
            bundle.append(dict(level=room, actions=solution))
            if room["ruleset"] == "season":
                challenge = solver.challenge(room, "B", verified=True, active_facing=True, gameplay_facing=True)
                assert challenge["gate"] == "ready" and len(challenge["required_mechanics"]) == 3
                route.update(essential=challenge["required_mechanics"], branches=challenge["certificate_edges"],
                             ablation={k: v["status"] for k, v in challenge["ablations"].items()})
            if room["id"] == "season_1":
                game("loadLevel", room)
                game("runReplay", solution[:6])
                save = game("exportState")
                game("stepInput", "restart")
                game("importState", save)
                assert game("runReplay", solution[6:])["hashes"] == expected[6:]
                write("foundry-turn-06.json", save)
            routes.append(route)
            print(room["id"], route["depth"], len(expected), "matching frames", flush=True)
    write("playthrough.json", {"version": 1, "replays": bundle})
    write("routes.json", routes)


if __name__ == "__main__":
    produce()
