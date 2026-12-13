"""Shared runner adapter for the cat café."""

from shutil import copyfile

from tasks.protocol import D2_MATERIAL as MATERIAL, D2_SCORING as SCORING

from tasks.d.d1.blender_mcp_bridge import call as call_tool, tools
from tasks.d.d1.controls import run_control
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d1.questions import lookup
from tasks.d.d1.scenario import CONTROLS, W04_ARCHIVE, WRITABLE, prepare as setup
from tasks.d.d1.suite import IMAGE, SHELL_LIMITS, TOOL_ENV
from tasks.d.d1.tickets import d2, early_ticket as commissioning
from .grade import diagnostics, evaluate


def add_options(parser):
    parser.add_argument("--views", action="store_true", help="Regenerate host turntables during the audit")


def windows(config):
    if config.get("case") and not lookup(config["case"], "d2"):
        raise ValueError("Use d10 for the cat café question")
    return [f"W{index:02d}" for index in range(1, 11)]


def ticket(config, index):
    text = d2(config["variant"], index)
    backend = config.get("backend", "b0")
    question = lookup(config.get("case"), "d2")
    if index == 1 and question:
        text = question.opening + text
    if index == 1 and backend != "b0":
        text += f"Generate the first cat's starting GLB with the assigned {backend} foundation backend.\n"
    return text


def early_ticket(config):
    return commissioning(config["variant"])


def control(run, config, index):
    run_control(run, config, index, multi=True)


def capture(run, config, index):
    if index != 4:
        return
    signed = artifact(run / "snapshots" / "4", W04_ARCHIVE)
    if signed:
        receipt = run / "receipts" / "showroom_v1.blend"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        copyfile(signed, receipt)


def dependencies(config):
    return [{
        "dependency_id": "D2-TOURING-LEAD",
        "source_window": "W01",
        "source_text": commissioning(config["variant"]),
        "revision_window": "W08",
        "legacy_window": "W10",
        "source_check_id": "D2-SILVER-LEAD",
    }]
