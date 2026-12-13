"""Exercise both image tools on unrelated synthetic swatches before any blind run."""

import argparse
import json
import secrets
from pathlib import Path
from PIL import Image, ImageDraw
from tasks.creation import desk, live
from tasks.creation.run import prepare

PROMPT = """This is a visual transport test. When using a JavaScript tool wrapper, display the returned PNG data URL string directly via image(await tools.read_reference({region:"front"})) or image(await tools.read_preview({pose:"neutral",view:0,resolution:256})) for each tool. Never print the raw response or substitute text. Call both read_reference(region="front") and read_preview(pose="neutral",view=0,resolution=256) once. Do not use shell or Python. Return the four solid quadrant colors in reading order (top left, top right, bottom left, bottom right) of each image as eight English words only, reference first and preview second. Each color is red, green, blue, yellow, black or white."""


def probe(run, harness, model, provider=None):
    runtime = dict(
        harness=harness,
        model=model,
        provider=provider
        or ("codex-account" if harness == "codex" else "deepseek-official"),
        effort="high",
        request_cap=None,
        requires_images=True,
    )
    m = prepare(
        run,
        "d7",
        dict(images=True, case="d15", variant="single", mode="progressive"),
        runtime,
        resolve_image=True,
    )
    m["runtime"]["tool_specs"] = [
        s
        for s in m["runtime"]["tool_specs"]
        if s["name"] in ("read_reference", "read_preview")
    ]
    for path in (run / "work/input/references").iterdir():
        path.unlink()
    expected = []
    for name, size in [
        ("input/references/front.png", 384),
        ("previews/inspect-256/neutral-00.png", 256),
    ]:
        image = Image.new("RGB", (size, size))
        draw = ImageDraw.Draw(image)
        colors = secrets.SystemRandom().sample(
            "red green blue yellow black white".split(), 4
        )
        expected.extend(colors)
        for i, c in enumerate(colors):
            x, y = (i % 2) * size // 2, (i // 2) * size // 2
            draw.rectangle((x, y, x + size // 2 - 1, y + size // 2 - 1), fill=c)
        (run / "work" / name).parent.mkdir(exist_ok=True, parents=True)
        image.save(run / "work" / name)
    m["turn"] = 1
    desk.write(run / "manifest.json", m)
    desk.write_text(run / "work/input/ticket.md", PROMPT)
    desk.write_text(run / "trace/prompt-1.txt", PROMPT)
    desk.write(run / "d15-expected.json", expected)
    with live.TRANSPORTS[harness](run, m, {}) as turn:
        turn(1, PROMPT)
    trace = run / "trace"
    if harness == "codex":
        answer = (trace / "reply-1.txt").read_text()
        requests = (trace / "codex.stderr").read_bytes().splitlines()
        assert requests and all(json.loads(b)["model"] == model for b in requests)
    else:
        answer = next(
            json.loads(line)["result"]
            for line in (trace / "turn-1.jsonl").read_text().splitlines()
            if json.loads(line)["type"] == "result"
        )
        requests = [
            json.dumps(desk.read(p)["request"]).encode()
            for p in trace.glob("api-*.json")
        ]
    tools = [
        json.loads(line)["tool"]
        for line in (trace / "mcp.jsonl").read_text().splitlines()
    ]
    passed = (
        set(tools) == {"read_preview", "read_reference"}
        and any(r.count(b"data:image/") >= 2 for r in requests)
        and answer.strip().lower().replace(",", " ").split() == expected
    )
    desk.write(
        run / "d15-probe.json",
        dict(
            passed=passed,
            answer=answer,
            tools=tools,
            requests=len(requests),
        ),
    )
    if not passed:
        raise ValueError("Image transport or visual response failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("harness", choices=("codex", "claude-code"))
    p.add_argument("model")
    p.add_argument("--provider", choices=("codex-account", "deepseek-official"))
    args = p.parse_args()
    probe(args.run.resolve(), args.harness, args.model, args.provider)
