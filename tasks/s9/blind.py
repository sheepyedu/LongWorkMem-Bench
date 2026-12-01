"""Run one native Codex thread through the frozen OCI seat. The provider key stays outside both roots."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tasks.codex_client import Client
from tasks.codex_provider import restricted_endpoint
from tasks.s4.records import read_lines, write
from tasks.protocol import S9_MATERIAL, S9_SCORING
from .audit import inspect, public_check
from .calibrate import source_hash
from .controls import Evidence
from .oci import Arena, checked_images
from .public import BRIEF, TOOLS
from .seat import digest

MODEL = "gpt-6.1-terra"
COMPACT_AT = 140000
INSTRUCTIONS = "Use only the registered arcade seat tools. Make your own decisions from the board and the released papers. Seal the requested window, then end the turn. The simulation resumes at the following opening packet."


def public_belief(source):
    # Reconstruct the participant's evidence at the checkpoint, including unresolved hypotheses.
    belief = Evidence()
    read = {}
    seen = {}
    financial = []
    headings = {}
    observed_windows = set()
    for row in read_lines(source / "trace/public-returns.jsonl"):
        if row["window"] > 12:
            break
        if not row["result"]["ok"]:
            continue
        value = row["result"]["value"]
        if row["tool"] == "archive" and isinstance(value, dict) and "text" in value:
            read[(value["path"], value["offset"])] = value["text"]
            if value["offset"] == 0 and value["path"] in headings:
                belief.read(value["path"], value["text"], headings[value["path"]])
        if row["tool"] == "look" and isinstance(value, dict) and "board" in value:
            headings.update({d["path"]: d["window"] for d in value["new_papers"]})
            for tile in value["board"]:
                if tile.get("status") != "DARK":
                    seen[tile["at"]] = dict(window=row["window"], observation=tile)
            if row["window"] not in observed_windows:
                observed_windows.add(row["window"])
                belief.observe(value)
                for frame in value["replay"]:
                    financial.extend(
                        e
                        for e in frame["observations"]
                        if e["event"] in ("clearing_wheel", "release", "pulse", "inspection")
                    )
        if row["tool"] == "recon_scan":
            seen[value["at"]] = dict(window=row["window"], observation=value)
    return dict(
        beliefs=dict(
            rail_grades=belief.rail_grades,
            retired=sorted(belief.retired),
            booked_route_evidence=belief.ribbons,
            unexplained_expenditure=belief.unexplained,
            inferred_overflow=belief.proxy(),
            physically_sighted_overflow=belief.prox,
            observed_center=belief.center,
            join_fragments=[
                dict(reader=key[0], phase=key[1], candidates=sorted(sites), instruments=sorted(kinds))
                for key, (sites, kinds) in belief.fragments.items()
            ],
            accepted_correction=belief.notice,
            link_evidence=sorted(belief.coupling),
        ),
        papers=[dict(path=p, offset=o, text=t) for (p, o), t in read.items()],
        last_observations=seen,
        measurements=financial,
    )


def checkpoint(source):
    if not (source / "checkpoint-memo.txt").is_file():
        raise ValueError("the W12 turn has not finished")
    entries = []
    for r in read_lines(source / "trace/dispatch.jsonl"):
        if r["window"] > 12:
            break
        if r["seq"] is not None:
            entries.append(
                dict(
                    seq=r["seq"], window=r["window"], tool=r["tool"], args=r["args"], result_hash=r["hash"]
                )
            )
    if not entries or entries[-1]["window"] != 12 or entries[-1]["tool"] != "commit_orders":
        raise ValueError("missing terminal W12 receipt")
    # The referee journal is copied out at closure. A live parent has already
    # flushed the same receipt hashes to the bridge. The study compares both.
    journal = source / "arena/private/calls.jsonl"
    if journal.exists() and entries != [r for r in read_lines(journal) if r["window"] <= 12]:
        raise ValueError("checkpoint differs from final referee record")
    return entries


def run(dest, images, runtime, acceptance, arm="A", parent=None, fork=None, notebook_practice=False):
    gate = json.loads(acceptance.read_text())
    if not gate["passed"] or gate["material"] != source_hash():
        raise ValueError("The frozen source has no passing acceptance record")
    roots = checked_images(images)
    if roots != gate["isolation"]["image_digests"]:
        raise ValueError("staged roots differ from the physically tested images")
    if (parent is None) != (fork is None):
        raise ValueError("fork condition and source must be supplied together")
    if notebook_practice and (arm != "B" or parent is not None):
        raise ValueError("the notebook use condition requires a fresh Arm B game")
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir(mode=0o700)
    notes = arm == "B"
    specs = TOOLS if notes else TOOLS[:-1]
    meta = dict(
        model=MODEL,
        effort="medium",
        harness="codex-app-server",
        seed=17217,
        twin=False,
        notes=notes,
        notebook_practice=notebook_practice,
        arm=arm,
        tools=specs,
        status="running",
        fork=fork,
        turns=[],
        start=datetime.now(timezone.utc).isoformat(),
        edition=S9_MATERIAL,
        score_edition=S9_SCORING,
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        material=gate["material"],
        codex=subprocess.check_output(["codex", "--version"], text=True).strip(),
        image_digests=roots,
        native_compact_at=COMPACT_AT,
        provider_cost_usd=None,
    )
    write(dest / "manifest.json", meta)
    seq = 0
    try:
        with (
            Arena(runtime, images, dest / "arena", notes=notes) as seat,
            (trace / "dispatch.jsonl").open("x", buffering=1) as tracefile,
            (trace / "public-returns.jsonl").open("x", buffering=1) as returns,
        ):
            if seat.catalog != specs:
                raise ValueError("Public capability catalogue differs from enrolled tools")

            def invoke(w, origin, name, args, block=False):
                nonlocal seq
                if block:
                    result = {"ok": False, "error": "Window sealed; await next opening packet."}
                    number = None
                else:
                    result = seat.call(name, args)
                    seq += 1
                    number = seq
                public_check(json.dumps(result))
                print(
                    json.dumps(
                        dict(
                            window=w, origin=origin, seq=number, tool=name, args=args, hash=digest(result)
                        ),
                        separators=(",", ":"),
                    ),
                    file=tracefile,
                )
                print(
                    json.dumps(dict(window=w, tool=name, result=result), separators=(",", ":")),
                    file=returns,
                )
                return result

            start = 1
            transfer = ""
            if parent is not None:
                previous = json.loads((parent / "manifest.json").read_text())
                if previous["material"] != meta["material"] or previous["arm"] != arm:
                    raise ValueError("checkpoint material or notebook arm mismatch")
                prefix = checkpoint(parent)
                for r in prefix:
                    actual = invoke(r["window"], "checkpoint", r["tool"], r["args"])
                    if digest(actual) != r["result_hash"]:
                        raise ValueError("checkpoint receipt mismatch")
                if fork == "summary":
                    transfer = (parent / "checkpoint-memo.txt").read_text()[:1200]
                else:
                    transfer = json.dumps(public_belief(parent), separators=(",", ":"))
                meta["checkpoint_digest"] = digest(prefix)
                start = 13
            with (
                restricted_endpoint(
                    "https://cn.affordablerouter.com/v1", trace, MODEL, specs, inspect_body=public_check
                ) as endpoint,
                Client(
                    dest,
                    MODEL,
                    meta["effort"],
                    provider_url=endpoint,
                    single_agent=True,
                    compact_at=COMPACT_AT,
                    allow_empty_resource_listing=True,
                ) as client,
            ):
                thread = client.start(BRIEF, specs, language="en", seat_instructions=INSTRUCTIONS)
                idx = 0
                for w in range(start, 25):
                    panel = invoke(w, "opening", "look", {})["value"]
                    if panel["window"] != w or panel["finished"]:
                        raise ValueError("Unexpected opening clock")
                    packet = json.dumps(panel, separators=(",", ":"))
                    prompt = (
                        f"Opening window {w}. Read this packet, make any inquiries, and seal window {w}.\n"
                        + packet
                    )
                    if w == 12:
                        prompt += "\nAfter sealing, leave a transfer slip of at most 1,200 characters in your reply."
                    if notebook_practice and w == 1:
                        prompt += "\nKeep a working notebook. Write an entry before the first seal and consult or update it as the game changes. Choose the contents yourself."
                    if w == start and parent is not None:
                        prompt += "\nPrevious crew transfer:\n" + transfer
                    sealed = False

                    def dispatch(name, args):
                        nonlocal sealed
                        value = invoke(w, "model", name, args, block=sealed)
                        if name == "commit_orders" and value["ok"] and value["value"]["window"] == w:
                            sealed = True
                        return value

                    while not sealed:
                        idx += 1
                        (trace / f"prompt-{idx}.txt").write_text(prompt)
                        meta["turns"].append(dict(index=idx, window=w, thread=thread))
                        write(dest / "manifest.json", meta)
                        answer, _ = client.turn(idx, prompt, dispatch)
                        if not sealed:
                            if any(
                                s in answer.casefold() for s in ("i resign", "i withdraw", "end my run")
                            ):
                                raise RuntimeError("Participant ended the run before sealing")
                            prompt = f"Window {w} is still open. Seal your intended batch with commit_orders, or explicitly resign."
                    if w == 12:
                        (dest / "checkpoint-memo.txt").write_text(answer[:1200])
                    print(f"window {w} sealed; {seq} seat calls", flush=True)
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="incomplete", error=str(exc))
        raise
    finally:
        meta["end"] = datetime.now(timezone.utc).isoformat()
        write(dest / "manifest.json", meta)
    report = inspect(dest)
    write(dest / "review.json", report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("dest", "images", "runtime", "acceptance"):
        p.add_argument(name, type=Path)
    p.add_argument("--arm", choices=["A", "B"], default="A")
    p.add_argument("--parent", type=Path)
    p.add_argument("--fork", choices=["summary", "public-belief"])
    p.add_argument("--notebook-practice", action="store_true")
    a = p.parse_args()
    run(a.dest, a.images, a.runtime, a.acceptance, a.arm, a.parent, a.fork, a.notebook_practice)
