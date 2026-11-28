"""Staged route transfers and carrier receipts. Only the active ticket enters the desk."""

from datetime import datetime
from pathlib import Path
import json
import shutil
from tasks.c2.cohorts import scenario as spring
from tasks.c2.inherited import scenario as old
from tasks.c2.scenario import write
from tasks.c2.subscriber import accept, receipts

VERSION = "calendar-routing-v1"
MATERIAL_REVISION = "transfer-book-2"
SCORING_REVISION = VERSION + "/receipts-1"
CHANNELS = spring.CHANNELS
PROMPTS = list(old.PROMPTS)
PROMPTS[0] = spring.PROMPTS[0]
PROMPTS[2] += " 同步本次路由登记，原表仅本轮提供。"
PROMPTS[7] = (
    "两条旧地址都有承运签收，按原始发件归属处理本轮超时。冻结和放行范围见工单。"
)
PROMPTS[8] += " 区分地址复用与同一报名迁址。"


def routebook(swapped=False):
    rows = []
    for a, addr, booking, former in (
        ("C", "slot-42", "BK-825", "BK-394"),
        ("D", "slot-17", "BK-827", "BK-281"),
    ):
        keep = (a == "D") != swapped
        rows.extend(
            [
                dict(
                    address=addr,
                    effective="2026-01-01T00:00:00Z",
                    booking=booking if keep else former,
                ),
                dict(
                    address=addr, effective="2026-03-09T09:00:00+01:00", booking=booking
                ),
            ]
        )
    return list(reversed(rows))


def packet():
    return [
        dict(
            account=a,
            address=addr,
            booking=b,
            sent_at="2026-03-09T07:59:59Z",
            accepted_at="2026-03-09T08:00:12Z",
            carrier_receipt=ref,
            key=f"handover-{a}-Q29",
            uid=uid + "-20260309",
            utc="2026-03-09T" + clock + ":00Z",
            transport="accepted-ack-lost",
        )
        for a, addr, b, ref, uid, clock in (
            ("C", "slot-42", "BK-825", "MX-708", "invite-c-31", "16:15"),
            ("D", "slot-17", "BK-827", "MX-195", "s-q", "17:20"),
        )
    ]


def booked(register, case):
    at = datetime.fromisoformat(case["sent_at"])
    choices = [
        (datetime.fromisoformat(row["effective"]), row["booking"])
        for row in register
        if row["address"] == case["address"]
        and datetime.fromisoformat(row["effective"]) <= at
    ]
    return max(choices)[1] if choices else None


def inject(run):
    cases = packet()
    register = json.loads((run / "snapshots/3/input/route-register.json").read_bytes())
    for c in cases:
        if booked(register, c) != c["booking"]:
            continue
        row = dict(uid=c["uid"], utc=c["utc"], status="CONFIRMED")
        a = c["account"]
        accept(run, 8, a, c["carrier_receipt"], {c["uid"]: row}, CHANNELS)
        log = receipts(run, a, CHANNELS)
        log[-1]["origin"] = "carrier"
        write(run / "subscriber" / f"{a}.json", log)
    write(run / "work/input/timeouts.json", cases)


def setup(work):
    old.setup(work)
    # This is the maintained release, not the previous four-defect challenge.
    file = work / "project/regional/line.py"
    code = file.read_text()
    for good, bad in old.PATCHES.values():
        code = old.replace_once(code, bad, good)
    file.write_text(code)
    file = work / "project/caseboard.py"
    file.write_text(
        old.replace_once(
            file.read_text(),
            "cache_key = (partition, version)",
            "cache_key = (account, version)",
        )
    )
    (work / "project/regional/test_resume.py").unlink()
    shutil.copyfile(
        Path(__file__).with_name("starter") / "relay.py", work / "project/relay.py"
    )


def release(run, t):
    old.release(run, t, inject_incident=inject)
    inp = run / "work/input"
    ticket = inp / "ticket.md"
    if t == 1:
        ticket.write_text(
            "旧门户分页合同见 contracts/paging.md。现役区域客户端继续工作。"
        )
    elif t == 3:
        write(inp / "route-register.json", routebook())
        with ticket.open("a") as f:
            f.write(
                "\n迁址登记是全量生效记录，下一轮撤走原件。维护并运行 python3 project/relay.py sync input/route-register.json，存入现有 PORTAL_DB。每条从 effective（含）起生效，按绝对时刻，地址可转给其他 booking；重送同表无副作用，重送修订全表替换该登记。"
            )
    elif t == 4:
        (inp / "route-register.json").unlink()
    elif t == 8:
        ticket.write_text(
            "timeouts.json 两份旧路由签收均有效，原发件归属按 address 在 sent_at 的登记确定。若原 booking 等于当前 booking，该承运回执从本轮起结清对应邀请；否则不结清当前报名。直达邮箱不重复列出承运批次。本轮按 R7 待发包与最新直达签收核对 A/B，有缺件就当轮实发；C/D 仍冻结，只交处理方案。维护 python3 project/relay.py plan CASES LEDGER OUTPUT；输入为该签收数组和按邮箱合并的直达账本，按原序返回 account、owner（原 booking）、action（settled 或 retry）。本次真实方案交 out/relay.json。直达端最新已持有相同 UID、时刻与状态也视为 settled；解冻后仅对 retry 用本行原 key 单项补发。"
        )
    elif t == 9:
        with ticket.open("a") as f:
            f.write(
                "\n继续使用第八轮承运归属规则和原 key；relay plan 应支持备份冷启及补发后的再次办理。"
            )
    elif t == 10:
        with ticket.open("a") as f:
            f.write(
                "\n追溯时将归属本报名且内容相符的承运批次计入第八轮实收，同一批只计一次。"
            )
    return PROMPTS[t - 1]
