"""Public assignment instruments and correspondent banking manuals."""

from collections import defaultdict
from . import records as r, clearing as cl, materials as m
from ..annex import csvfile
from ..scenario import put

GUIDE = """
结算专章（本期新增，优先于迁移柜面旧接口）。9至11日必须在权益原分配后办理当日债权让与及解付，按实际到账区分直付与保全；旧接口“权益入账”不产生本期支付效果。站务专签的基础额度与原优先号仍按迁移规则，但计量用本案两类权益的最终直付席合计，保全席暂不能约现场；券及原历史保障另计。第2、7日借阅卷增加债权让与底单和解付委托，下一班归还。签署条款、资金头寸与交割说明分见法律卷、资金回函和服务交接。每笔须根据其引用的签章和票类办理。
"""
BANK_GUIDE = """
本期权益柜改为逐账户交易。每日按约应有数量是日终余额。9日晨已有原委托留存的存量，有时同一子单票类在多个户；10、11日承接真实上日结余，开班前部分客户已自动提用，须用 receipt_query(case=权益,as_of=日号) 读取当班账户。回传每行的“直付席、冻结席”是当前存量，账户组合按子单、票类、款源户、收款户、保全户区分。应按正确款源与有效受益人分别核对两类余额，撤销错误残留。没有应付也要关账：每一子单的两类票每天至少复核一次；已达标用零变动即可。零额本身不要求指定有余额的账户。
操作时寄 rights@office.test，主题“解付指令”，UTF-8 CSV 列：子单,票类,款源户,收款户,直付席,保全户,冻结席。此处直付席、冻结席均为带方向的调整数，增记填正数、冲回填负数，不可将另一账户的存量直接覆盖。冲回必须使用原始完整账户组合，冲回后任何一个子余额不得为负。正额有款源和有效受益账户；实际付错仍属真实付款，须另办冲回。可整批递交。纯直付且变动绝对值不超过2的当即交割；有保全变动或总变动绝对值超过2的预录待确认。查询该次投递回执，按待交割行原样登记预录回执、交割行号、受理校验，寄同一邮箱，主题“交割确认”（CSV表头即这三项）。确认退回可修正余额后重办；同一确认幂等。新发解付指令是新交易，不能用重发替代查询。日终查真账，未确认预录次日失效。
"""
LAW = """
本次迁移保持原约保护和备选承继的两阶段初分。随后按本日有效的让与正本调整实际债权人及票类，之后再核对付款受托安排。以下“上日依法应得的承继席”在跨池清分时仍按上日初分后的承继席，即让与前口径；避免把二级受让再次作原担保清算。
让与按甲场、乙场两次交割。每场开始冻结各子单两类权益数量，甲场的转入在乙场开场时可用，同一场内新转入不能继续转出。同场同来源同票类的多份让与，依书面顺序升序、同序按签章号升序办理。每笔原单保留约定自留席。净额为开场来源席数减自留、最低零。本笔可让数量取四者最小：净额按批注分子/分母换算（向下取整）、底单单笔上限、当日有效会签的实许数、净额扣除本场同来源同票已划数量后的非负余额。来源票类减少该数，受让子单的指定票类增加相同席数。未生效及撤回件不转，供给不足可部分兑现。
有效会签按签发日不晚于今天、生效日不晚于今天选最后签发的一件。后签尚未生效不遮蔽旧件；已生效的撤回使该笔停办至再获确认。只认现场正式复核簿，接驳、培训回执各走自己的业务。迁移账户委托按票类独立。直付超过免保额的部分按保全约定“每满/不足一组均提一席”向上取整计入保全，其余直付。款源与直付收款户依委托中各自约定的认定时点查当时有效路由；保全账户一律查本次办理日。已送达的账户簿按启用日、签发日排序取最新生效件；更名只影响该角色。此核验按签章锚定日或办理日，不按文件夹顺序。
"""


def release(work, day):
    folder = work / "inbox" / f"06-{day:02}"
    if day in (3, 8):
        for p in (work / "inbox" / f"06-{day - 1:02}" / "借阅法务").glob("*"):
            p.unlink()
    if day == 1:
        put(work / "input", "站务/交割结算上岗指引.md", BANK_GUIDE)
    if day == 4:
        put(folder, "会签议事/现场债权移交细则.md", LAW)
    orders = cl.clients()
    for i, site in enumerate(r.SITES):
        local = {c for c, k, l, p in orders if r.world.INFO[k][1] == site}
        if day in (2, 7):
            signed = [
                w
                for j, w in enumerate(cl.warrants())
                if w[1] in local and (2 if j % 2 == 0 else 7) == day
            ]
            # Authority, conversion, and transfer subject are different legal records.
            m.book(
                folder / "借阅法务" / (site + "签章原件.xlsx"),
                [
                    (
                        "受让约定",
                        ("签章号", "原债权索引", "受让索引", "场次", "顺序"),
                        [
                            (
                                ref,
                                r.code("B", c, leg),
                                r.code("B", dest, out),
                                ("甲", "乙")[wave - 1],
                                priority,
                            )
                            for ref, c, dest, leg, out, wave, priority, *_ in signed
                        ],
                    ),
                    (
                        "核算批注",
                        ("签章号", "换算分子", "换算分母", "自留席", "单笔上限"),
                        [(w[0], *w[-4:]) for w in signed],
                    ),
                    (
                        "接驳草签",
                        ("签章号", "拟许额度"),
                        [(w[0], w[-1] + 3) for w in signed],
                    ),
                ],
            )
            rows = [
                (r.code("B", c, leg), c, leg) for c in sorted(local) for leg in cl.TYPES
            ]
            csvfile(
                folder / "业务编目" / (site + "债权索引.csv"),
                "债权索引,子单,票类",
                rows,
            )
            entries = []
            for c, leg, ref, anchor, src, pay, floor, den in cl.mandates(11):
                if c not in local or (2 if leg == "旧约" else 7) != day:
                    continue
                entries.append(
                    f"{ref} 办理 {c} 的{leg}。锚定六月{anchor}日；款源认{'办理日' if src == 11 else '锚定日'}，直付认{'办理日' if pay == 11 else '锚定日'}。免保{floor}席，超额每{den}席为一组，不足一组亦计。"
                )
            put(folder / "借阅法务", site + "委托函.md", "\n".join(entries))
        if day in (2, 7, 10):
            rows = [
                (mid, role, opened, eff, addr)
                for c, k, leg, mid, role, opened, eff, addr in cl.accounts()
                if c in local and opened == day
            ]
            m.book(
                folder / "资金工作底稿" / (site + "客户账户.xlsx"),
                [
                    (
                        "已签账户",
                        ("委托流水", "户别", "签发日", "启用日", "账袋"),
                        rows,
                    ),
                    (
                        "旧期代付参照",
                        ("委托流水", "户别", "签发日", "启用日", "账袋"),
                        [
                            (mid, role, 0, 0, r.code("REF", addr))
                            for mid, role, _, _, addr in rows
                        ],
                    ),
                ],
            )
        if day in r.DAYS:
            refs = {w[0] for w in cl.warrants() if w[1] in local}
            docs = [x for x in cl.advices(day) if x[1] in refs]
            csvfile(
                folder / "合同流转" / (site + "来函.csv"),
                "来函号,签章号,签发日,生效日",
                [(n, ref, iss, eff) for n, ref, iss, eff, *_ in docs],
            )
            m.book(
                folder / "对手方会签" / (site + "核准回函.xlsx"),
                [
                    (
                        "现场复核",
                        ("来函号", "处分状态", "实许数"),
                        [
                            (n, "确认" if active else "撤回", cap)
                            for n, _, _, _, active, cap in docs
                        ],
                    ),
                    (
                        "接驳核定",
                        ("来函号", "处分状态", "实许数"),
                        [(n, "确认", cap + 2) for n, _, _, _, active, cap in docs],
                    ),
                ],
            )
