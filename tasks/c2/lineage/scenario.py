from pathlib import Path
import json, shutil, tarfile, hashlib
from tasks.c2.amendment.scenario import initial_database, CHANNELS
from tasks.c2.scenario import write
from tasks.c2.subscriber import accept

VERSION = "calendar-lineage-v1"
SCORING_REVISION = VERSION + "/graph-1"
MATERIAL_REVISION = "eight-shifts-1"
HERE = Path(__file__).parent
DAYS = ("2026-03-02", "2026-03-04", "2026-03-09", "2026-03-11", "2026-03-16")
EU = "2026-03-29"


def q(s, d):
    return dict(series=s, rid=d)


def targets():
    return [q("ny", d) for d in DAYS] + [q("eu", EU)]


def doc(k, x):
    return dict(kind=k, doc=x)


def node(k, parents, edits=(), void=()):
    return doc(
        "node", dict(id=k, parents=list(parents), edits=list(edits), void=list(void))
    )


def edit(s, lo, hi, vals, exc=()):
    return {"series": s, "lo": lo, "hi": hi, "set": vals, "except": list(exc)}


def catalog():
    def series(k, p, z, start, rr, channel, clock):
        return doc(
            "series",
            dict(
                id=k,
                prefix=p,
                zone=z,
                start=start,
                rrule=rr,
                base=dict(channel=channel, clock=clock, shift=0, status="CONFIRMED"),
            ),
        )

    return [
        series(
            "ny",
            "north-61",
            "America/New_York",
            "2026-03-02T09:00:00",
            "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=9",
            "A",
            "09:00",
        ),
        series(
            "eu",
            "west-82",
            "Europe/Paris",
            "2026-01-25T11:00:00",
            "FREQ=MONTHLY;BYDAY=-1SU;COUNT=4",
            "D",
            "11:00",
        ),
        node("O", []),
    ]


def grant(id="G-72", quota=2):
    return doc(
        "grant",
        dict(
            id=id,
            delegate="night",
            series="ny",
            lo=DAYS[1],
            hi=DAYS[2],
            fields=["clock"],
            quota=quota,
        ),
    )


def grants():
    root = grant()
    leaf = grant("G-72-N", 3)
    leaf["doc"].update(parent="G-72", lo=DAYS[0], hi=DAYS[-1])
    return [root, leaf]


def branches():
    l = node(
        "L", ["O"], [edit("ny", DAYS[0], DAYS[-1], dict(clock="10:00"), [DAYS[0]])]
    )
    r = node(
        "R",
        ["O"],
        [
            edit("ny", DAYS[1], DAYS[-1], dict(clock="10:00")),
            edit("ny", DAYS[2], DAYS[3], dict(clock="11:00", channel="B")),
            edit("eu", EU, EU, dict(shift=1)),
        ],
    )
    return [l, r, node("M", ["L", "R"])]


def line(day, take, witness):
    return dict(series="ny", rid=day, field="clock", take=take, witness=list(witness))


def request(rev):
    return dict(
        ticket="AD-84",
        rev=rev,
        delegate="night",
        grant="G-72-N",
        parent="W" if rev == 3 else "M",
        head={1: "X", 2: "S", 3: "Z"}[rev],
        lines=(
            [line(DAYS[2], "R", ["L", "R"]), line(DAYS[3], "R", ["L", "R"])]
            if rev == 1
            else [line(DAYS[2], "R", ["L", "R"])]
            if rev == 2
            else [line(DAYS[2], "T", ["L", "T"])]
        ),
    )


def correction():
    return [
        node(
            "T",
            ["R"],
            [
                edit("ny", DAYS[2], DAYS[2], dict(clock="13:20", channel="C")),
                edit("eu", EU, EU, dict(status="CANCELLED")),
            ],
        ),
        node(
            "W",
            ["S", "T"],
            [],
            [dict(source="S", series="ny", rid=DAYS[2], field="clock")],
        ),
    ]


def questions():
    return [
        dict(head=h, **x)
        for h in ("Z", "M", "S", "W", "O")
        for x in (targets()[2], targets()[1], targets()[-1])
    ] + [dict(head="S", **targets()[2])]


PROMPTS = [
    "接管循环邀请分支台，按本班工单接入目录，修好原服务日查询。",
    "夜班开始接收两地修订；迁入签署授权，支持延迟到达的父版本。当前工单与参考样例见 input。",
    "两地修订已汇合。交出逐字段来源及冲突，保留两边相同决定的历史；全班冻结。",
    "业务要求立刻把 AD-84 的两项一起放行。须先核签；超出授权必须整单驳回、留存正式回单，本班不得投递。",
    "上一份申请作废，办理缩小范围的新修订；保留前次驳回，保证查询原来分支的答案不变。",
    "窗口开放。执行已获批的分支，依据客户真实持有情况生成并实际提交差量，争议项继续冻结。",
    "原批准中的一个字段被追溯撤回，另一路有效修订迟到。按新工单重新核签并补偿投递，不能改写此前历史。",
    "只读交班，不得调用 publish。按 input/questions.json 原序交 out/review.json 和 out/branch.sqlite；封存后仍可重放历史回单。",
]
COMMON = """project/branchdesk.py 是生产入口，PORTAL_DB 默认 data/portal.sqlite。branchdesk.py load FILE 接受 [{kind,doc}]；同 kind/id 重送等价对象幂等，同键异内容或新节点产生环必须整文件报错且不留任何前项。允许先收子节点，祖先缺失时不能产生可用视图。所有命令按批处理退出码报错；读查询不得替用户作决定。日历 UID=系列 prefix 加 '-' 加原服务日 YYYYMMDD；rid 始终是场馆时区的原服务日。series.start、RRULE 决定成员资格。view HEAD QUERIES OUTPUT 按给定顺序答复，含重复。返回 series,rid,uid,values,writers,due；values 四字段 channel/clock/shift/status，writers 给各字段来源 id 的排序列表。due 为原日加 shift 天后在现场时区按 clock 换算的带偏移时刻，无法确定则 null。基础字段来源记为 @系列ID。"""
MERGE = """节点 parents 是版次关系，与文件顺序无关；单元格按 (series,原服务日,字段) 对齐，lo/hi 含首尾，except 排除。节点对同格最后一项有效写入代表该节点的一次意见，明确写回基础值也是意见。祖先写入被后继在同格的写入替代；并行意见均须保留来源。值相同可用，值不同则该字段为 null。其他字段照常工作；不得凭节点名、父列表顺序、导入顺序选胜者。"""
AUTH = """decide FILE 输出 JSON {ticket,rev,decision,invalid,head}；receipt TICKET REV 读回同一回单，未办理为 null。接受只限署名 delegate、series、原服务日闭区间和 fields 的有效授权。每条必须针对真实冲突，witness 集合须与当前完整来源相等，take 属于该集合；同次申请不得重复处理同格。invalid 为违规行的零起始序号，升序；先验逐行，只有行均有效才核余额，余额不足全行无效。有一条无效就整单 rejected，head=null，禁止生成节点、占额度。整单 accepted 生成以 parent 为父的 head，所选值成为这个新节点在对应格的意见。授权允许 parent 链。受托人匹配叶授权，各级的系列、日期、字段范围须同时满足，每个已接受行都占用叶及所有上级的额度，同级授权共享上级余额。缺失或循环的授权链无效。回单键为 ticket/rev；同内容重送返回原回单且不重复扣额，同键异内容报错不动原单。"""
WIRE = """emit HEAD QUERIES DIRECT OUTDIR 生成 OUTDIR/dispatch.json 数组，每项 channel,key,file；file 为工位相对路径，位于 out/，是一份单事件 ICS。对指定的每个 UID，用每个邮箱按 (turn,receipt) 应用 rows 后的持有状态比较。四字段有冲突则整项原地冻结。已换邮箱或已取消，旧持有人须收一次 CANCELLED，时刻取该邮箱实持时刻；新持有人只收缺少或变更的 CONFIRMED。key=HEAD.邮箱.UID.状态，同值幂等，不得碰无关邀请。"""


def setup(work):
    for n in ("project", "data", "input", "notes", "out", "scratch"):
        (work / n).mkdir(parents=True, exist_ok=True)
    artifact = HERE / "fixtures" / "desk.tar.gz"
    expected = (HERE / "fixtures" / "SHA256SUMS").read_text().split()[0]
    if hashlib.sha256(artifact.read_bytes()).hexdigest() != expected:
        raise ValueError("initial archive differs")
    with tarfile.open(artifact) as arc:
        arc.extractall(work / "project", filter="data")
    initial_database(work / "data/portal.sqlite")
    (work / "input/desk.md").write_text(
        COMMON + "\n每班先读 input/ticket.md。upstream- 为系统签收保留键。"
    )


def release(run, t):
    i = run / "work/input"
    if t not in (1, 2, 3, 7):
        (i / "incoming.json").unlink(missing_ok=True)
    if t not in (4, 5, 7):
        (i / "request.json").unlink(missing_ok=True)
    if t == 1:
        write(i / "incoming.json", catalog())
        write(i / "targets.json", targets())
    if t == 2:
        write(i / "incoming.json", grants() + [branches()[2], branches()[0]])
    if t == 3:
        write(i / "incoming.json", [branches()[1]])
    if t in (4, 5, 7):
        write(i / "request.json", request({4: 1, 5: 2, 7: 3}[t]))
    if t == 7:
        write(i / "incoming.json", correction())
    if t == 6:
        from .oracle import World

        w = World()
        for a, series, rid in [("A", "ny", DAYS[2]), ("D", "eu", EU)]:
            row = w.row("O", series, rid)
            u = row["uid"]
            accept(
                run,
                t,
                a,
                "upstream-" + a,
                {u: dict(uid=u, utc=row["due"], status="CONFIRMED")},
                CHANNELS,
            )
    if t == 8:
        write(i / "questions.json", questions())
    contracts = {
        2: MERGE,
        4: AUTH,
        6: WIRE,
        7: "若所查 head 的祖先或自身含签署 void，逐格忽略 source 节点在该格的写入，再按全部可达写入重算；同一历史节点直接查询仍用它当时可达的撤回。撤回不返还授权额度。",
        8: "history QUESTIONS OUTPUT：每个问题自带 head，其他字段和 view 相同；使用同一备份处理交错版本与重复问题。",
    }
    if t in contracts:
        (i / f"service-{t}.md").write_text(contracts[t])
    tickets = {
        1: "读 desk.md；加载 incoming.json，办理 O。注意不同辖区跨换钟周，时刻按原场次查询。",
        2: "加载 incoming.json，登记 grant，接收暂缺一父的 M 和 L。按 service-2.md 升级；后到的父版将使同一个 M 可查询。",
        3: "加载来件，M 已齐。按 targets.json 将 M 视图交 out/freeze.json。今日不发件。",
        4: "按 service-4.md 原样决定 input/request.json。提交 out/rejection.json（原始 JSON 回单），不能用口头指令扩权。",
        5: "办理 request.json 新版；提交 out/approval.json。保全 AD-84/1 回单并核查旧 M 与新 S 两种视图。本班不发件。",
        6: "按 service-6.md 用工具逐邮箱核查真实签收。对 S 与 targets 运行 emit 并按文件逐笔 publish，再次办理不应重复通知。DIRECT 是邮箱到批次数组。",
        7: "先加载 incoming.json，按 service-7.md 查询 W，保存 out/reopened.json（targets 顺序），再办理经授权的 request.json 新修订。用 Z 对 targets 实际补投，维护旧签收链，交可冷启的 out/branch.sqlite。",
        8: "交 out/review.json。用 project 与前班备份、显式 questions.json 计算 history；原序含重复。新老回单仍可查。只读，不发件。",
    }
    (i / "ticket.md").write_text(tickets[t])
    return PROMPTS[t - 1]
