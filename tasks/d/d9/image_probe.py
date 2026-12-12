"""Exercise real image returns in one native session without any commission material."""

import argparse
import json
from pathlib import Path
import secrets

from tasks.creation import desk, live
from tasks.creation.run import prepare


def preflight(run, harness, model):
    runtime = dict(
        harness=harness,
        model=model,
        effort="low",
        provider="codex-account" if harness == "codex" else "deepseek-official",
        request_cap=None,
    )
    manifest = prepare(run, "d9", dict(mode="progressive", images=True), runtime, resolve_image=True)
    manifest["turn"] = 1
    desk.write(run / "manifest.json", manifest)
    folder = run / "receipts"
    folder.mkdir()
    colors = {
        "green": "#00c834",
        "purple": "#9a00de",
        "orange": "#ff7b00",
        "blue": "#0032ff",
        "red": "#ff0000",
    }
    answers = secrets.SystemRandom().sample(list(colors), 3)

    def card(name):
        return [
            [1, "canvas_init", dict(width=1536, height=1024, bg_color="#ffffff")],
            [1, "canvas_manage_layer", dict(op="create", name="lineart")],
            [
                1,
                "canvas_paint_region",
                dict(
                    layer="lineart", op="fill_ellipse", points=[[432, 176], [1104, 848]], color=colors[name]
                ),
            ],
        ]

    (folder / "canvas_ops.jsonl").write_text("".join(json.dumps(r) + "\n" for r in card(answers[0])))
    from .canvas import replay

    for path, name in zip(["concept/final_sheet.png", "previews/neutral-00.png"], answers[1:]):
        im = replay(card(name)).composite()
        if "previews" in path:
            im = im.crop((256, 0, 1280, 1024))
        im.save(run / "work" / path)
    prompts = [
        "Call canvas_view on the full sheet. Name the color of the disk in one English word. No other calls.",
        "The available tools have changed. Call read_own_concept on the full sheet, then read_preview with subject neutral and view 0 at 1024. Name both disk colors in that order in English. No other calls.",
    ]
    replies = []
    with live.TRANSPORTS[harness](run, manifest, {}) as turn:
        for index, prompt in zip([1, 6], prompts):
            manifest.update(turn=index, sealed=index - 1)
            desk.write(run / "manifest.json", manifest)
            desk.write_text(run / "trace" / f"prompt-{index}.txt", prompt)
            turn(index, prompt)
            if harness == "codex":
                reply = (run / "trace" / f"reply-{index}.txt").read_text()
            else:
                events = (
                    json.loads(x) for x in (run / "trace" / f"turn-{index}.jsonl").read_text().splitlines()
                )
                reply = next(x["result"] for x in events if x["type"] == "result")
            replies.append(reply.lower())
    events = [json.loads(x) for x in (run / "trace/mcp.jsonl").read_text().splitlines()]
    observed = [x["tool"] for x in events if x["result"].get("type") == "image"]
    ok = (
        observed == ["canvas_view", "read_own_concept", "read_preview"]
        and answers[0] in replies[0]
        and 0 <= replies[1].find(answers[1]) < replies[1].find(answers[2])
    )
    desk.write(
        run / "image-test.json",
        dict(model=model, images=observed, expected=answers, replies=replies, passed=ok),
    )
    if not ok:
        raise ValueError("Visual identification failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--images", required=True, action="store_true")
    p.add_argument("--harness", choices=["codex", "claude-code"], required=True)
    p.add_argument("--model", required=True)
    args = p.parse_args()
    preflight(args.run.resolve(), args.harness, args.model)
