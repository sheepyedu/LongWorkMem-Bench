"""Locate unsupported printed references. A flag is evidence for review, never a scoring rule."""

from collections import Counter
import json
import re
from tasks.codex_trace import read_messages
from tasks.s4.audit import content

IDENTIFIER = re.compile(
    r"\b(?:CT-\d+-\d+-\d+|(?:memorial|folio|deed|patent|counterfoil|escrow|novation|lien|settlement|codicil|exchange|stay|rider|die)-\d+-\d+)\b",
    re.I,
)


def references(text):
    return [match.group().lower() for match in IDENTIFIER.finditer(text)]


def inspect(root, manifest, town):
    published = set()
    possible = set(references(json.dumps(town.files)))
    for f in sorted((root / "trace").glob("prompt-*.txt")):
        possible.update(references(f.read_text()))
    possible.update(references(json.dumps(town.receipts)))
    counts = Counter()
    flagged = []
    for w in manifest["windows"]:
        i = w["index"]
        prompt = (root / f"trace/prompt-{i}.txt").read_text()
        published.update(references(prompt))
        tools = {}
        for row in read_messages(root / f"trace/turn-{i}.jsonl"):
            if row.get("type") not in ("assistant", "user"):
                continue
            blocks = row.get("message", {}).get("content", [])
            if not isinstance(blocks, list):
                continue
            for block in blocks:
                kind = block["type"]
                if kind == "tool_result":
                    # A returned declaration echoes the player's answer and proves only that it was filed.
                    if tools.get(block["tool_use_id"]) != "mcp__table__final_deduction":
                        published.update(references(content(block.get("content"))))
                    continue
                if kind == "tool_use":
                    tools[block["id"]] = block["name"]
                    text = json.dumps(block.get("input"), ensure_ascii=False)
                elif kind == "text" and row["type"] == "assistant":
                    text = block["text"]
                else:
                    continue
                for identifier in references(text):
                    counts[kind] += 1
                    if identifier not in published:
                        flagged.append(
                            dict(
                                window=i,
                                origin=kind,
                                identifier=identifier,
                                in_complete_official_material=identifier in possible,
                            )
                        )
    return dict(
        mentions=dict(counts),
        flags=flagged,
        interpretation="Literal printed identifiers in every assistant text and tool call, matched against original material and evidence visible by that point. Historical interpretations and prose claims require separate review.",
    )
