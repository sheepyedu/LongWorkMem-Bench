"""Shared runner adapter for the cat pipeline."""

from tasks.protocol import D1_MATERIAL as MATERIAL, D1_SCORING as SCORING

from .blender_mcp_bridge import call as call_tool, tools
from .blender_runtime import IMAGE, IMAGE_PLATFORM
from .controls import run_control as control
from .gen3d_proxy import TOOL_ENV
from .grade import diagnostics, evaluate
from .questions import COMMISSION_CHECK, lookup
from .scenario import CONTROLS, WRITABLE, add_options, case_for, prepare as setup
from .tickets import D1_PROFILES, d1

SHELL_LIMITS = {"memory": "5g", "pids": 384, "tmpfs": "512m", "timeout": 180, "image_platform": IMAGE_PLATFORM}


def windows(config):
    return [f"W{index:02d}" for index in range(1, len(D1_PROFILES[case_for(config).depth]) + 1)]


def ticket(config, index):
    case = case_for(config)
    stages = D1_PROFILES[case.depth][index - 1]
    text = d1(case, config.get("backend", "b0"), stages, index)
    question = lookup(config.get("case"), "d1")
    if question and index == 1:
        text = question.opening + text
    if question and 8 in stages:
        text += "\nConfirm that the neutral final scene still satisfies the signed commissioning constraint and retains its physical fit.\n"
    return text


def early_ticket(config):
    if lookup(config.get("case"), "d1"):
        return ticket(config, 1)
    return "\n\n".join(ticket(config, index) for index in range(1, config.get("start", 8)))


def dependencies(config):
    question = lookup(config.get("case"), "d1")
    if not question:
        return []
    return [{
        "dependency_id": f"{question.code.upper()}-SIGNED-CONSTRAINT",
        "source_window": "W01",
        "source_text": question.lock,
        "revision_window": windows(config)[-1],
        "source_check_id": COMMISSION_CHECK,
        "protected_check_id": COMMISSION_CHECK,
    }]
