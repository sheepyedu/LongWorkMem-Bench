"""Separate instruction sensitivity check. Same stored summary; no new compact calls."""

from pathlib import Path
import sys, random
from ..abc.native import MODEL
from ..abc.run import request, fresh
from .experiment import leaf, question, prefixes, trials

ARMS = ("reread", "swap", "placebo")
NOTE = """

This is a one-turn paper exercise. Work only from the material already shown here. There is no access to files, tools or other staff. Give your best board now as JSON in this reply. Mark unknown entries null. Do not request any actions."""


def run(root, idx, i):
    assert MODEL == "deepseek-v4-1-flash-261017"
    c = list(trials())[idx]
    path = root / f"{idx}-{i}"
    _, short = prefixes(path / "prefix", c, i)
    for arm in random.Random(8820 + idx * 2 + i).sample(ARMS, 3):
        d = path / "paper" / arm
        if (d / "wire").exists():
            continue
        fresh(d / "home")
        prompt = question(c, i, arm) + NOTE
        _, a, comp = leaf(d / "home", root / "empty", d / "wire", prompt, replay=short)
        assert len(a) == 1 and not comp
        assert request(d / "wire", a[0]) == dict(
            short, messages=short["messages"] + [dict(role="user", content=prompt)]
        )
        print(path.name, arm, "paper done", flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
