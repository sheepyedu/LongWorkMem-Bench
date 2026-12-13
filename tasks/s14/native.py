"""One native Codex thread, six MCP bindings, and no context or compaction overrides."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from functools import partial
from pathlib import Path
import subprocess
import time

from tasks.codex_client import Client
from tasks.protocol import PUBLIC_SEED, S14_HANDOVER
from .oci import Arena, source_hash, verify_images
from .paddock import BRIEF, TOOLS
from .provider import MODEL, broker
from .vault import compact

FEATURES = (
    "apps",
    "plugins",
    "hooks",
    "shell_tool",
    "multi_agent",
    "multi_agent_v2",
    "memories",
    "computer_use",
    "browser_use",
    "in_app_browser",
    "image_generation",
    "skill_search",
    "sleep_tool",
    "tool_suggest",
    "code_mode",
    "code_mode_only",
    "code_mode_host",
    "multi_agent_v2_dynamic_tools",
)


class Native(Client):
    def __init__(self, arena):
        super().__init__(arena.dest, MODEL, effort=None)
        self.arena = arena
        self.desk = "/desk"

    def send(self, value):
        self.p.stdin.write((compact(value) + "\n").encode())
        self.p.stdin.flush()

    def __enter__(self):
        args = ["/bridge", "/codex", "app-server", "--stdio", "--enable", "skip_host_skill_discovery"]
        for feat in FEATURES:
            args.extend(["--disable", feat])
        for opt in (
            'model_provider="pitlane"',
            'model_providers.pitlane.name="Race communications"',
            'model_providers.pitlane.base_url="http://127.0.0.1:8788/v1"',
            'model_providers.pitlane.wire_api="responses"',
            'web_search="disabled"',
            "project_doc_max_bytes=0",
            "agents.max_threads=1",
        ):
            args.extend(["-c", opt])
        self.p = self.arena.launch("participant", args, "native", native=True)
        self.rpc(
            "initialize",
            dict(clientInfo={"name": "pitwall", "version": "1"}, capabilities={"experimentalApi": True}),
        )
        self.send({"method": "initialized"})
        return self

    def __exit__(self, *exc):
        self.p.stdin.close()
        try:
            self.p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            pass

    def begin(self):
        self.specs = {s["name"]: s for s in TOOLS}
        config = dict(
            model=MODEL,
            allowProviderModelFallback=False,
            cwd=self.desk,
            environments=[],
            runtimeWorkspaceRoots=[],
            selectedCapabilityRoots=[],
            approvalPolicy="never",
            sandbox="read-only",
            ephemeral=False,
            baseInstructions=BRIEF,
            dynamicTools=[dict(type="function", **s, deferLoading=False) for s in TOOLS],
        )
        result = self.rpc("thread/start", config)
        if result["model"] != MODEL or result["instructionSources"]:
            raise RuntimeError("Unexpected native model or inherited instructions.")
        self.thread = result["thread"]["id"]
        (self.run / "trace" / "thread.json").write_text(
            compact(
                {
                    "thread": self.thread,
                    "model": result["model"],
                    "effort": result.get("reasoningEffort"),
                    "instructions": BRIEF,
                    "tool_names": list(self.specs),
                }
            )
        )
        return self.thread


def admission(path, images, vault):
    cert = json.loads((path / "certificate.json").read_text())
    acceptance = json.loads((path / "acceptance.json").read_text())
    if (
        cert["source"] != source_hash()
        or cert["images"] != verify_images(images)
        or cert["vault_sha256"] != hashlib.sha256(vault.read_bytes()).hexdigest()
        or acceptance["source"] != cert["source"]
        or not all(acceptance[k] for k in ("unit_tests", "wire_fixture", "isolated_controls"))
    ):
        raise ValueError("Offline admission evidence mismatch.")
    return cert


def note_time():
    return datetime.now(timezone.utc).isoformat()


def panel(call, w):
    """A signed handover uses only the same six tools as the engineer."""

    def get(tool, **args):
        return call(tool, args)["value"]

    phase = w["window"]
    scope = (
        "fleet_health"
        if phase == "pre_weekend"
        else "budget_cap"
        if phase == "post_race_debrief_rd"
        else "live_race"
    )
    packet = dict(weekend=w, board=get("status_board", scope=scope))
    # Both cars receive their signed A/B measurements. At a race break, include
    # the closest other constructor to Meridian's leading car for a pit comparison.
    tower = packet["board"].get("timing", [])
    own_positions = [r["position"] for r in tower if r["car"].startswith("Meridian-")]
    neighbour = "Ember-A"
    if own_positions:
        leader = min(own_positions)
        rivals = (r for r in tower if not r["car"].startswith("Meridian-"))
        neighbour = min(rivals, key=lambda r: abs(r["position"] - leader))["car"]

    a, b = "Meridian-A", "Meridian-B"
    timing = "telemetry_stints"
    factory = "factory_rd_and_wear"
    radio = "radio_and_debriefs"
    intel = "rival_intelligence"
    weather = "track_and_weather"
    rules = "fia_regulations_history"
    if phase == "pre_weekend":
        selections = (
            (rules, None, "survey", (0,)),
            (weather, None, "survey", (0,)),
            (factory, None, "survey", (0, 1, 2, 3)),
            (intel, "Ember-A", "survey", (0,)),
            (intel, "Tamarisk-A", "survey", (0,)),
        )
    elif phase == "pre_race":
        selections = (
            (timing, a, "FP2", (0, 2)),
            (timing, b, "FP2", (0, 2)),
            (timing, a, "FP3", (0,)),
            (timing, b, "FP3", (0,)),
            (timing, neighbour, "FP2", (0, 2)),
        )
    elif phase.startswith("race_inflection"):
        early = phase == "race_inflection_1"
        stint = "race_1" if early else "race_2"
        split = "first_split" if early else "second_split"
        selections = (
            (timing, a, stint, (-1,)),
            (timing, b, stint, (-1,)),
            (timing, neighbour, stint, (-1,)),
            (weather, None, split, (0,)),
            (radio, a, split, (0,)),
            (radio, b, split, (0,)),
            (intel, None, split, (0, 1)),
        )
    else:
        selections = (
            (factory, None, "classified", (0, 1, 2, 3)),
            (timing, a, "finish", (0, -1)),
            (timing, b, "finish", (0, -1)),
            (radio, a, "classified", (0,)),
            (radio, b, "classified", (0,)),
        )
    packet["desk_attachments"] = []
    for table, driver, session, positions in selections:
        filters = {"gp": w["gp"], "session": session}
        if driver:
            filters["driver"] = driver
        records = get("query_database", table=table, filters=filters)["records"]
        for pos in positions:
            packet["desk_attachments"].append(get("read_record", record_id=records[pos]["record_id"]))
    glossary = {
        "pre_weekend": "The first three ICE/MGU and four gearbox issues per car are within the allowance. Refer to installed slots and built versions.",
        "post_race_debrief_rd": "The factory sweep varies a single assembly. Signed track gain and rear temperature shift describe the whole fitted package. Research can accumulate past level 8. Available physical fit versions stop at 8.",
    }
    return (
        "The timing desk is open. Review the observations and earlier evidence you need. "
        "Write any notebook entries before submitting. Submission seals every desk tool for this handover. "
        "Seal this window once, then give the arriving engineer a short handover. "
        "The next timing packet opens after your handover. State measurements only when supported by the desk, and distinguish predictions from readings. "
        + "Match each sample to its named car, session and compound. Front and rear core temperatures are separate readings. "
        "On a service lap the sample describes the outgoing tyre. The fitted tyre is sampled on its following lap. "
        "The accepted_car_orders receipt lists effective instructions separately for A and B. accepted_team_orders and accepted_contingencies list the race instructions registered for the coming segment. A trigger can change the actual stop. "
        + glossary.get(phase, "")
        + "\n"
        + compact(packet)
    )


def run(runtime, images, vault, dest, *, certificate=None, fake=False, seed=PUBLIC_SEED):
    if not fake:
        if seed != PUBLIC_SEED:
            raise ValueError("The admitted edition has one frozen seed.")
        admission(certificate, images, vault)
    start = time.monotonic()
    with Arena(runtime, images, vault, dest, seed) as arena:
        tools = arena.open_seat()
        if tools != TOOLS:
            raise RuntimeError("Native and MCP tool declarations differ.")
        meta = dict(
            material_seed=seed,
            model=MODEL,
            arm="B",
            started=note_time(),
            source=source_hash(),
            handover=S14_HANDOVER,
            mode="offline fixture" if fake else "native Codex",
            context_override=None,
            compaction_override=None,
            status="running",
            turns=[],
        )
        manifest = arena.dest / "manifest.json"
        manifest.write_text(compact(meta))
        try:
            with broker(arena, fake) as wire, Native(arena) as client:
                meta["thread"] = client.begin()
                duty = partial(arena.call, actor="handover")
                if fake:
                    answer, _ = client.turn(
                        1,
                        "Check the fleet and confirm the desk is connected.",
                        partial(arena.call, actor="model", expected_clock=0),
                    )
                    ok = wire.count == 4 and "connected" in answer and not wire.errors
                    if not ok:
                        raise RuntimeError("Offline round trip failed.")
                    meta["wire_fixture"] = True
                else:
                    i = 0
                    consecutive_faults = 0
                    while True:
                        w = duty("status_board", {"scope": "weekend"})["value"]
                        if w["window"] == "finished":
                            break
                        i += 1
                        wire.window = w["closed_windows"] + 1
                        player = partial(arena.call, actor="model", expected_clock=w["closed_windows"])
                        msg = panel(duty, w)
                        before = wire.count
                        try:
                            answer, usage = client.turn(i, msg, player)
                            consecutive_faults = 0
                        except RuntimeError as exc:
                            permanent = any(
                                e.get("status") in (400, 401, 402, 403, 404)
                                for e in wire.errors
                                if (e.get("request") or 0) >= before
                            )
                            if (
                                not str(exc).startswith("Codex turn failed")
                                or permanent
                                or consecutive_faults >= 2
                            ):
                                raise
                            consecutive_faults += 1
                            meta["turns"].append(
                                dict(
                                    i=i,
                                    gp=w["gp"],
                                    phase=w["window"],
                                    first_request=before,
                                    end_request=wire.count,
                                    status="transport interruption",
                                    finished=note_time(),
                                )
                            )
                            manifest.write_text(compact(meta))
                            time.sleep(2**consecutive_faults)
                            continue
                        meta["turns"].append(
                            dict(
                                i=i,
                                gp=w["gp"],
                                phase=w["window"],
                                first_request=before,
                                end_request=wire.count,
                                usage=usage,
                                finished=note_time(),
                            )
                        )
                        manifest.write_text(compact(meta))
                meta["requests"] = wire.count
            if not fake:
                grade = arena.grade()
                meta["total"] = grade["total"]
            meta["status"] = "complete"
        finally:
            meta.update(ended=note_time(), seconds=round(time.monotonic() - start, 3))
            if meta["status"] != "complete":
                meta["status"] = "interrupted"
            manifest.write_text(compact(meta))
    return meta


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    for key in ("runtime", "images", "vault"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--certificate", type=Path)
    p.add_argument("--fixture", action="store_true")
    a = p.parse_args()
    r = run(a.runtime, a.images, a.vault, a.dest, certificate=a.certificate, fake=a.fixture)
    print(compact({k: v for k, v in r.items() if k != "turns"}))
