"""Signed movement receipts and customer service schedules used by edition 4.4."""

from collections import defaultdict
from hashlib import sha256

from . import bulletins, world
from ..annex import csvfile

DESKS = ("现场预约", "接驳预约", "入场培训")
TIERS = ("常规", "预约保障", "联合保障", "应急接续")
GUIDE = """
本期采用附件核量。每个分册分别指向一张核量单或一份历史流水，并给出服务档。先按签发当日册名选业务，再用案号、业务全称、服务档查客户服务协议。第1日发期初协议，第6日发修订行。按签发日取已送达且已启用的最新一行；修订不追改旧批文。协议给出原优先号，之后再按原规程处理兑入。
核量单属于本站签发附件。汇总该单的增加和退订：每笔凭证按回执版次的最大整数取最终状态，只把“已签收”的数量按方向加减，最后将负数归零。相同凭证的不同版次是状态更正，不可重复加减。核量单是申请明细，不能只计申请、只计增加或默认全部获批。续签指明沿用原流水时，取原流水签发时同一业务按原回执核定的基础额度，不取原件的兑入后值；续签本身的服务档则按新签发日查协议。分站附件在当日来件的“核量附件”目录；三个业务使用各自的核量单、凭证和服务协议。只需交原规程要求的产物。
"""


def digest(*parts):
    return sha256("|".join(map(str, parts)).encode()).digest()


def tier(serial, lane):
    return TIERS[digest("tier", serial, lane)[0] % len(TIERS)]


def agreement_rows():
    for index, (case, _, site, *_) in enumerate(world.CASES):
        for lane, desk in enumerate(DESKS):
            for level in TIERS:
                for issued, effective in ((1, 1), (6, 9)):
                    if issued == 6 and (index + lane) % 3 == 2:
                        continue
                    priority = 1 + digest("priority", case, desk, level, issued)[0] % 6
                    yield (site, case, desk, level, issued, effective, priority)


def sheet_id(serial, lane):
    return "HS-" + digest("sheet", serial, lane)[:5].hex().upper()


def movements(serial, lane):
    """One party booking per line, with an acknowledgement and a later review."""
    sheet = sheet_id(serial, lane)
    for group in range(6):
        bits = digest("party", serial, lane, group)
        receipt = "QR-" + bits[:5].hex().upper()
        direction = "增订" if group < 4 else "退订"
        seats = 1 + bits[5] % (4 if direction == "增订" else 5)
        first = ("待复核", "已签收", "已签收")[bits[6] % 3]
        last = ("已签收", "已签收", "已撤回", "待复核")[bits[7] % 4]
        yield sheet, receipt, direction, seats, first, last


def resolved_papers():
    agreements = list(agreement_rows())
    quotas = {}
    papers = []
    for serial, day, start, end, case, owner, status, _, _ in sorted(
        bulletins.documents(), key=lambda r: (r[1], r[0])
    ):
        parent = bulletins.parent_serial(day, world.IDS.index(case))
        if parent is None:
            qty = max(
                0,
                sum(
                    n if move == "增订" else -n
                    for _, _, move, n, _, state in movements(serial, 0)
                    if state == "已签收"
                ),
            )
        else:
            qty = quotas[parent]
        quotas[serial] = qty
        _, rank = max(
            (effective, value)
            for _, client, desk, level, _, effective, value in agreements
            if client == case
            and desk == DESKS[0]
            and level == tier(serial, 0)
            and effective <= day
        )
        papers.append((serial, day, start, end, case, owner, status, qty, rank))
    return papers


def release(work, day):
    folder = work / "inbox" / f"06-{day:02}"
    if day in (1, 6):
        for site in bulletins.REGISTERS:
            rows = [r[1:] for r in agreement_rows() if r[0] == site and r[4] == day]
            csvfile(
                folder / "服务协议" / (site + ".csv"),
                "案号,业务,服务档,签发日,启用日,优先号",
                rows,
            )
    sheets = defaultdict(list)
    receipts = defaultdict(list)
    for serial, issued, _, _, case, *_ in bulletins.documents():
        if (
            issued != day
            or bulletins.parent_serial(day, world.IDS.index(case)) is not None
        ):
            continue
        site = world.INFO[case][1]
        for lane in range(len(DESKS)):
            for sheet, receipt, direction, seats, first, last in movements(
                serial, lane
            ):
                sheets[site].append((sheet, receipt, direction, seats))
                receipts[site].extend(((receipt, 1, first), (receipt, 2, last)))
    for site in sheets:
        # These registers have their own filing order, independent of the minutes.
        csvfile(
            folder / "核量附件" / (site + "客户申请.csv"),
            "核量单,凭证,方向,席数",
            sorted(sheets[site]),
        )
        csvfile(
            folder / "核量附件" / (site + "签收回执.csv"),
            "凭证,版次,状态",
            sorted(receipts[site], key=lambda row: digest("file", *row)),
        )
