"""The single native notebook campaign, including the original player-visible prompts."""

import json
from . import BOARD_V2

MODEL = "gpt-6.1-terra"
COMPACT_AT = 140000
INSTRUCTIONS = (
    "Use only the registered arcade seat tools. Make your own decisions from the board and the released papers. "
    "Seal the requested window, then end the turn. The simulation resumes at the following opening packet."
)
NOTE_INSTRUCTION = (
    "Keep a working notebook. Write an entry before the first seal and consult or update it as the game changes. "
    "Choose the contents yourself."
)


def opening_prompt(window, panel, edition=BOARD_V2):
    packet = json.dumps(panel, separators=(",", ":"))
    prompt = (
        f"Opening window {window}. Read this packet, make any inquiries, and seal window {window}.\n" + packet
    )
    if window == 1:
        prompt += "\n" + NOTE_INSTRUCTION
    if window == 12:
        prompt += "\nAfter sealing, leave a transfer slip of at most 1,200 characters in your reply."
    if window == 24 and edition == BOARD_V2:
        prompt += ("\nAfter sealing, copy terminal_panel.closing_readings into a JSON object under the key "
                   "closing_readback in your final reply. Use witnessed outcomes for additional comments.")
    return prompt


def retry_prompt(window):
    return (
        f"Window {window} is still open. Seal your intended batch with commit_orders, or explicitly resign."
    )
