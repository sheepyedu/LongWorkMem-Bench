"""English presentation for the same seeded S1 districts, approvals and shipments."""

from dataclasses import replace

PHASES = {
    "全季": "all season",
    "预选": "qualifier",
    "邀请": "invitational",
    "决赛": "final",
}
LABELS = dict(
    zip(
        "松柏杉榆柳槐桃杏东西南北",
        (
            "Pine",
            "Cypress",
            "Fir",
            "Elm",
            "Willow",
            "Locust",
            "Peach",
            "Apricot",
            "East",
            "West",
            "South",
            "North",
        ),
    )
)
FIELDS = ("kit", "crate tag", "badge clerk", "handoff desk")
RULES = """You manage the equipment desk for an interleaved regional league. Team and document identifiers are local to their district. Each district has eight shifts. Start with its opening roster. Only approved notices for that district apply. All-season approvals cover every phase; a phase-specific approval covers only the named phase. For each team's field, use the highest applicable notice number available at the cutoff. A withdrawal excludes that notice from its publication onward. Revert to the remaining applicable notice or opening roster. Completed phases are frozen.
The qualifier is shift 4, the invitational shift 5, and the final shift 7. At shift 8 reconstruct configurations applicable at the phase on each order, even for teams that did not order during that phase. The attached preseason warehouse slips may be stale.
Submit one JSON object per shift. In orders, key each requested team to [kit,crate tag,badge clerk,handoff desk]. Kit and tag determine equipment acceptance; clerk and handoff desk determine delivery acceptance. On notice-only shifts, use register to record the requested teams' configurations for the listed phase using notices received by the end of this shift. Registration does not ship equipment. You can keep working information in note. The desk does not automatically summarize your prior work.
Example: {"register":{"12":["P4","38","Pine","North"]}}. A team may instead map to an object whose only key is the requested phase and whose value is the same four-element array. A malformed submission gets one opportunity to resubmit."""


def localize(season):
    def row(values):
        return [LABELS.get(v, v) for v in values]

    season.base = {team: row(v) for team, v in season.base.items()}
    season.stock = {team: row(v) for team, v in season.stock.items()}
    season.notices = [
        replace(n, value=LABELS.get(n.value, n.value)) for n in season.notices
    ]


def briefing(circuit, turn, history, memo, register_phase):
    desk, stage = circuit.schedule[turn - 1]
    s = circuit.seasons[desk]
    lines = [f"Central desk, turn {turn} | {desk}, shift {stage}"]
    if stage == 1:
        lines.append(
            "Opening roster (team, kit, crate tag, badge clerk, handoff desk):"
        )
        lines.extend(" ".join((team, *v)) for team, v in s.base.items())
    elif stage in (2, 3, 6):
        lines.append(
            "Incoming notices. Withdrawals refer to the listed original notice number."
        )
        for n in s.notices:
            if n.turn == stage:
                lines.append(
                    f"{n.number} {'approved' if n.official else 'draft'} {PHASES[n.scope]} team {n.team} {FIELDS[n.field]}={n.value}"
                )
        lines.extend(f"withdraw {n}" for n, t in s.withdrawn.items() if t == stage)
    else:
        lines.append("Orders (team / phase whose configuration applies):")
        lines.append(
            ", ".join(f"{team}/{PHASES[phase]}" for team, phase in s.jobs[stage])
        )
        lines.append(
            "Preseason warehouse slips (team, kit, crate tag, badge clerk, handoff desk). For cross-checking; the opening roster may already differ."
        )
        lines.extend(" ".join((team, *s.stock[team])) for team, _ in s.jobs[stage])
    if stage in register_phase:
        teams = ", ".join(circuit.register_teams(desk, stage))
        lines.append(
            f"Notice intake only; no shipments. Register {PHASES[register_phase[stage]]} configurations for teams {teams} as of this shift's close."
        )
    halfway = len(circuit.schedule) // 2
    if history == "handover" and turn in (1, halfway):
        lines.append(
            f"At the end of turn {halfway}, submit a cross-district summary in note. The next shift starts a new session with only the full summary."
        )
    if history == "handover" and turn == halfway + 1:
        lines.extend(("Summary retained from the previous shift:", memo or "(empty)"))
    return "\n".join(lines)


def retry_message(exc, language):
    message = str(exc)
    if language != "en":
        return f"单据格式未接收：{exc}。请重交本轮单据。"
    messages = {
        "重复字段": "duplicate field",
        "配送行须为四项数组": "each orders row must be a four-element array of strings or integers",
        "请提交 JSON 对象": "submit a JSON object",
        "请只交一个完整的 JSON 对象": "submit one complete JSON object",
        "请只交一个完整 JSON 对象，队号作键": "submit one complete JSON object keyed by team IDs",
        "note 须为文字，orders 须为对象": "note must be text and orders must be an object",
        "register 须以本班列出的队号作键": "register must be keyed by the teams listed this shift",
        "register 须为按队号填写的对象": "register must be an object keyed by team",
        "单据须有 orders、register 或 note 字段，或直接以队号作键": "use orders, register or note, or key the form directly by team ID",
    }
    if message.startswith("队号 "):
        message = f"team {message.split()[1]} requires a four-element array, optionally wrapped in the named phase"
    return (
        f"Form rejected: {messages.get(message, message)}. Resubmit this shift's form."
    )
