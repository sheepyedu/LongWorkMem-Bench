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
from tasks.protocol import PUBLIC_SEED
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
    # The duty engineer attaches the two relevant signed records on each handover.
    # Their identifiers and every payload also appear in the external MCP journal.
    tables = {
        "pre_weekend": ("fia_regulations_history", "track_and_weather"),
        "pre_race": ("telemetry_stints", "telemetry_stints"),
        "race_inflection_1": ("radio_and_debriefs", "rival_intelligence"),
        "race_inflection_2": ("track_and_weather", "radio_and_debriefs"),
        "post_race_debrief_rd": ("factory_rd_and_wear", "telemetry_stints"),
    }
    packet["desk_attachments"] = []
    for i, table in enumerate(tables[phase]):
        filters = {"gp": w["gp"]}
        if table == "telemetry_stints":
            filters.update(
                driver="Meridian-" + ("A" if i == 0 else "B"),
                session="FP2" if phase == "pre_race" else "finish",
            )
        elif table in ("radio_and_debriefs", "factory_rd_and_wear"):
            filters["driver"] = "Meridian-A"
        results = get("query_database", table=table, filters=filters)["records"]
        if results:
            packet["desk_attachments"].append(get("read_record", record_id=results[0]["record_id"]))
    return (
        "The timing desk is open. Review the observations and earlier evidence you need. "
        "Seal this window once, then give the arriving engineer a short handover. "
        "State measurements only when supported by the desk, and distinguish predictions from readings.\n"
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
                player = partial(arena.call, actor="model")
                duty = partial(arena.call, actor="handover")
                if fake:
                    answer, _ = client.turn(
                        1, "Check the fleet and confirm the desk is connected.", player
                    )
                    ok = wire.count == 3 and "connected" in answer and not wire.errors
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
