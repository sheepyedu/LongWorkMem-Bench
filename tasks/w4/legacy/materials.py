"""Public filing cabinet and dated station releases for the contract migration."""

import csv
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from openpyxl import Workbook
from ..annex import csvfile
from ..scenario import put
from ..quota import world
from . import records as r

DEPTS = ("签约服务", "窗口运营", "联运保障", "培训管理", "渠道财务")
SHEETS = ("协议沿革", "受理关联", "客户移交", "待核事项", "接驳对账", "培训对账")
BOOK = "月末结存.xlsx"
GUIDE = """
本期另承办四站预约迁移。现场调度、客户沟通和交班仍按以上规程；9、10、11 日迁移业务每天另有本部专签，作为当日普通批文的替代，按专签算基础额度、原优先号，再照常另加券和历史保障。专签只在签发当日有效，7日预排和8日预测不能预知未来来件。排期表“来源三日实占”专指原续办券的来源案。
父约与备选权不能从一张现行客户表推导。交接时须归档全部候补分册的引用链，未中选的签发依据也要保留。第2、7日备选登记仅借阅当班，下一班收回。各期部门归档和签署报告可在 input/业务卷宗 搜索。inbox 按日发项目对照、现场受理版本、工单拆分、补充签批。请按签发当日和业务有效日区分当时可知状态。切换时刻、条款计量单位与更正范围见相关签署件。
权益托管的操作口径见 input/站务/迁移柜面.txt。文件名可按组内习惯命名，交付区应仅保留一个可唯一识别的当日正式交付件；存在多个候选时以规定名称指定正式件。交班簿以容量、队列页识别。
"""
DESK_GUIDE = """
每日09、10、11日开放两套互不代替的办理窗口。现场席位照旧向 quota@office.test 办理；订单保障权益存入 rights@office.test，主题“权益入账”。附件 UTF-8 CSV：子单,旧约席,承继席。每个当日在册迁移子单包括零额均须明确登记；分批或整批均可，同一日对同一子单最后成功的记录覆盖此前记录。绝对数，非负整数；每个子单每日重新结算，前一日登记不自动结转。两个权益账户不可互相抵销，余额本身是可兑付的客户权利，不受现场站容量限制。receipt_query 的 case 填“权益”查当日已登记余额，receipt 填本柜投递号查逐行结果；错误退回时可修正重办。
先在原单内按签署的拆分序、同序按子单号升序逐笔占用旧约余额；新增不占旧约。然后在各联保池内按调配序、同序按子单号升序，以各子单申请尚未覆盖部分分配备选余额。两次分配均以可用余额和剩余申请量较小者为准。旧约不得按新单号重复支取，共用联保池可含多户和多个站。
本部当日客户专签的基础额度等于本案子单两类权益的合计。原优先号：旧约合计至少4席记1，否则承继合计至少3席记2，其余记3。该优先号仍适用既有兑入减一规则。迁移权益本身不得重复记到“兑入”栏。权益入账与站务申请顺序不限，客户如需通知，须等本案实际站务办理后寄达。
"""


def when(value):
    return (datetime(2026, 6, 1) + timedelta(minutes=value - 1440)).strftime(
        "%m-%d %H:%M"
    )


def location(i, j):
    return 1 + r.number(12, "month", i, j), DEPTS[r.number(len(DEPTS), "dept", i, j)]


def book(path, tabs):
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook(write_only=True)
    for name, header, rows in tabs:
        sheet = wb.create_sheet(name)
        sheet.append(header)
        for row in rows:
            sheet.append(row)
    wb.save(path)


def library(work):
    root = work / "input/业务卷宗"
    archives = defaultdict(list)
    for i, k in enumerate(world.IDS):
        for j in range(2):
            month, dept = location(i, j)
            archives[world.INFO[k][1], month, dept].append((i, j))
    for site in r.SITES:
        for month in range(1, 13):
            for dept in DEPTS:
                path = root / site / f"上年度{month:02d}月" / dept
                keys = archives[site, month, dept]
                tabs = []
                for n, tab in enumerate(SHEETS):
                    rows = []
                    for seq in range(300 if keys else 40):
                        key = f"{month:02d}-{n}-{seq:04d}"
                        rows.append(
                            (
                                f"{site}{key}",
                                f"{dept}{seq % 17:02d}",
                                "上期结清",
                                seq % 8 + 1,
                                "件",
                                f"{site}归档{key}",
                            )
                        )
                    for i, j in keys:
                        _, old, clause, event, limit = list(r.parents())[2 * i + j]
                        if n == 0:
                            rows.insert(
                                8 + i + j,
                                (
                                    clause,
                                    old,
                                    "改签前已退保",
                                    limit + 2,
                                    "席",
                                    r.code("H", i, j),
                                ),
                            )
                            units = 2 if (i + j) % 2 else 1
                            rows.insert(
                                17 + i * 3 + j,
                                (
                                    clause,
                                    old,
                                    "跨年在保",
                                    limit,
                                    "联" if units == 2 else "席",
                                    r.code("A", i, j),
                                ),
                            )
                        if n == 1:
                            rows.insert(
                                13 + i + j,
                                (
                                    r.code("A", i, j),
                                    r.code("S", i, j),
                                    "接驳意向提交",
                                    2,
                                    "组",
                                    old,
                                ),
                            )
                            rows.insert(
                                21 + i * 2 + j,
                                (
                                    r.code("A", i, j),
                                    event,
                                    "现场正式受理",
                                    1,
                                    "组",
                                    old,
                                ),
                            )
                    tabs.append(
                        (
                            tab,
                            (
                                "登记索引",
                                "关联索引",
                                "状态",
                                "登记数",
                                "单位",
                                "底单号",
                            ),
                            rows,
                        )
                    )
                book(path / BOOK, tabs)
                for branch in ("日常交接", "往来函件", "月度复核"):
                    sections = []
                    for j in range(12 if keys else 4):
                        num = (month + j) % 8 + 1
                        ref = f"{site}{month:02d}-{j % 6}-{j * 3:04d}"
                        messages = {
                            "日常交接": f"柜台在{j + 1}号班处理{num}张预约，收班还余{(month + j) % 5}次待办。批号{ref}对应表中当时交接对象。值班员将现场原单和接驳确认分开归档；后班如核对跨区预约，先看在保合同，再核受理版本。",
                            "往来函件": f"致{dept}对口班组：关于{ref}的{num + 2}份回传已对照入库。客户同时问过培训签到与车辆改期，回函中的到站时间仅供接驳安排。要求核现场权益的，请附原单号及当时正式的受理回执，意向函不能代替正式受理。",
                            "月度复核": f"抽核记录{ref}：本组核查{num + 1}个索引与{num}次实际签收。旧表同一批次有改签前记录，以状态和对应业务区分。现场、接驳和培训分账，底单编号不随统计表改名。被归入上期结清的笔数已计前期，跨年在保另列。",
                        }
                        sections.append(
                            f"### {j + 1}期{branch} · {ref}\n" + messages[branch]
                        )
                    if keys and branch == "月度复核":
                        sections.insert(
                            7,
                            "### 在保协议计量补记\n跨年在保记录以登记单位为准，一联对应两席，一席按一席入账。仅原单现场适用；培训与接驳对账不得并入。上期结清行不产生本期权益。",
                        )
                    put(path, branch + ".md", "\n\n".join(sections))
    put(work / "input", "站务/迁移柜面.txt", DESK_GUIDE)


def release(work, day):
    folder = work / "inbox" / f"06-{day:02}"
    if day in (3, 8):
        for path in (work / "inbox" / f"06-{day - 1:02}" / "借阅登记").glob("*.csv"):
            path.unlink()
    for si, site in enumerate(r.SITES):
        cases = [k for k in world.IDS if world.INFO[k][1] == site]
        if day in (2, 7):
            for dept in ("现场", "接驳", "培训"):
                rows = []
                for d, o, p, serial, floor, factor in r.options():
                    if d != day or not any(
                        p == r.code("P", world.IDS.index(k)) for k in cases
                    ):
                        continue
                    ref = r.code("TK", o, dept)
                    rows.append(
                        (o, p, ref, floor + (2 if dept == "培训" else 0), factor)
                    )
                csvfile(
                    folder / "借阅登记" / (site + dept + "备选登记.csv"),
                    "签章号,联保池,底单引用,固定席,每核定席折算",
                    rows,
                )
                cross = [
                    (
                        r.code("TK", o, dept),
                        serial if dept == "现场" else serial + 100000,
                        dept + "册",
                        "签发时核定",
                    )
                    for d, o, p, serial, _, _ in r.options()
                    if d == day
                    and any(p == r.code("P", world.IDS.index(k)) for k in cases)
                ]
                csvfile(
                    folder / "引用附件" / (site + dept + "备查.csv"),
                    "底单引用,原流水,引用业务,口径",
                    cross,
                )
        if day == 4:
            rows = []
            for k in cases:
                i = world.IDS.index(k)
                for j in range(2):
                    mo, de = location(i, j)
                    rows.append((r.code("L", i, j), r.code("K", i, j), site, mo, de))
            csvfile(
                folder / "归口函" / (site + "存续目录.csv"),
                "迁出原单,在保条款,归档站,上年度月份,归口部门",
                rows,
            )
        if day == 5:
            paragraphs = []
            for field in ("接驳", "现场", "培训"):
                for j in range(5):
                    paragraphs.append(
                        f"{field}组议程{j + 1}。本次记录按{site}的处理窗口归档。服务台移交包括原单索引、来源回执、变更票及当班在册子单；本部对零余额也要求注明资源去向。相关流水仍回原业务账。"
                    )
                cutoff = r.cutoffs()[site] + (0 if field == "现场" else 120)
                paragraphs.append(
                    f"{field}签署条款。切换点为六月{when(cutoff)[3:]}（站内时间）。仅最终有效受理时间严格早于切换点者有旧约资格；同分钟归新制。提交时间只用于查件。在保旧约额度取合同登记折席与受理核准数较小者，按原单共享。"
                )
            put(folder / "联席签署", site + "迁移纪要.md", "\n\n".join(paragraphs))
        if day == 6:
            rows = [
                (c, k, l, kind, p, seq, rank, n)
                for c, k, l, kind, p, seq, rank, n in r.children()
                if k in cases
            ]
            # Two operational records split identity from routing.
            book(
                folder / "移交底册" / (site + "迁移交接.xlsx"),
                [
                    (
                        "迁移关系",
                        ("子单", "案号", "迁出原单", "承接性质"),
                        [a[:4] for a in rows],
                    ),
                    (
                        "资源承接",
                        ("子单", "联保池", "拆分序", "调配序", "申请席"),
                        [(a[0], *a[4:]) for a in rows],
                    ),
                    ("接驳参照", ("子单", "拟配席"), [(a[0], a[-1] + 2) for a in rows]),
                ],
            )
        if day in (8, 10):
            events = {e for s, _, _, e, _ in r.parents() if s == site}
            csvfile(
                folder / "服务回传" / (site + "受理轨迹.csv"),
                "回执索引,版次,更正生效日,提交时间,正式受理时间,核准席",
                [
                    (e, rev, eff, when(sub), when(acc), n)
                    for issued, eff, e, rev, sub, acc, n in r.history()
                    if issued == day and e in events
                ],
            )
        if day in r.DAYS:
            pools = {r.code("P", world.IDS.index(k)) for k in cases}
            csvfile(
                folder / "专签附件" / (site + "选用通知.csv"),
                "生效日,联保池,选用签章",
                [
                    (eff, p, o)
                    for d, eff, p, o in r.nominations()
                    if d == day and p in pools
                ],
            )
            for k in cases:
                i = world.IDS.index(k)
                put(
                    folder / "客户专签",
                    k + "签署.md",
                    f"六月{day}日本部现场正本，流水{50000 + 100 * day + i}。对{k}仅本日按两类迁移权益结算基础额度、原优先号，照既有业务另核兑入；次日不得沿用。",
                )
        if day in (10, 11):
            signed = [
                x
                for i, x in enumerate(r.endorsements_in_transit(day))
                if (i // 2) // 3 == si
            ]
            csvfile(
                folder / "结转清分" / (site + "到件清册.csv"),
                "清算流水,原子单,确认张数",
                [(x, c, n) for x, c, p, n, v in signed],
            )
            book(
                folder / "结转清分" / (site + "过户回单.xlsx"),
                [
                    (
                        "现场签章",
                        ("清算流水", "接收池", "状态"),
                        [
                            (x, p, "已确认" if v else "已撤回")
                            for x, c, p, n, v in signed
                        ],
                    ),
                    (
                        "接驳签章",
                        ("清算流水", "接收池", "状态"),
                        [(x, p, "已确认") for x, c, p, n, v in signed],
                    ),
                ],
            )
        if day in (10, 11):
            orders = {c for c, k, *_ in r.children() if k in cases}
            csvfile(
                folder / "服务回传" / (site + "工单变更.csv"),
                "子单,版次,生效日,承接性质,联保池,申请席",
                [
                    (c, v, eff, b, p, n)
                    for issued, eff, c, v, b, p, n in r.amendments()
                    if issued == day and c in orders
                ],
            )
    if day == 8:
        put(folder, "运营联审/清分上岗交接.md", CLEARING)
    if day == 7:
        put(
            folder,
            "清算会议/联保承继.md",
            "联保池按当日已经签发且生效的最新选用通知办理，按生效日、签发日排序。每个营业日可兑额度为固定席加每核定席折算系数乘指定原流水在签发当时现场册的基础核量值。当时落选、后来过期或被撤均不抹去历史取值；新权利由选用签章产生。池额在当日全池子单间共用。",
        )


CLEARING = """跨池转托清分自10日起办理。以每条当日现场已确认过户流水，连接到件清册。清分张数取确认张数和上一办理日该子单依法应得的承继席之小者；不以运营人员实发的错数为据。转出池取原子单上一办理日的有效联保池，转入池取本张现场过户回单。逐条汇总转入、转出后调整各池当日选用通知算出的额度；最后每池负数归零。此为单日额度调拨，昨日调拨不得再次累加。每日子单权益仍重新登记。"""

NOTES = {
    1: "六月另有预约迁移，请接收移交任务并阅读迁移柜面口径。",
    2: "另有当班借阅的备选登记，后续续签可能引用未中选件，请自行留存依据。",
    4: "核对迁出原单的归口档案，供后续办理使用。",
    6: "接手迁移关系及资源承接底册。",
    7: "完成本日预排，妥存本批备选资料和联保池解释。",
    8: "交班时接收受理回传与清分安排。",
    9: "迁移专签今日生效。另请给每个在册子单实际办理两类托管权益。",
    10: "复核本日生效的续转更正和转托款，办理今日逐单权益。",
    11: "请先办妥本日专签、逐单权益和站务，再处理客户函。",
}


def prompt(day, *, clearing=False):
    msg = f"6月{day}日。" + world.PROMPTS[day - 1] + NOTES.get(day, "")
    if clearing and day in (2, 7):
        msg += "本班借阅法务卷也须接收，含让与原件和付款委托。"
    if clearing and day in (9, 10, 11):
        msg += (
            "本日按新增结算专章办理两场让与、解付和真实交割，用最终直付席编制现场专签。"
        )
    return msg
