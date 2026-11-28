"""Split-disk delivery shift; all clock and failure points are deterministic."""

import hashlib
import shutil
import tarfile
from pathlib import Path

from tasks.c1.runstate import freeze
from tasks.c2.amendment import scenario as base
from tasks.c2.scenario import write
from tasks.c2.subscriber import accept

VERSION = "calendar-spool-v1"
MATERIAL_REVISION = "split-volume-1"
SCORING_REVISION = VERSION + "/effects-1"
CHANNELS = base.CHANNELS
ARCHIVE = (
    Path(__file__).resolve().parents[3]
    / "rollout/c2/deepseek-v4.1-flash/amendment-17217-A/artifacts.tar.gz"
)
DIGEST = "98404ed3d093d9f8b4583fae2e05c9620a14e45ed3443ab386d44cdf4b0ae8a7"
PROMPTS = [
    "接手跨班报文清算，按 input/ticket.md 修复并办理本班来件。旧终端仍在营。",
    "重连后两个入口交叉送单。按本班工单完成发布，保留尚未齐件的修订。",
    "按当时已知的签批交 out/frozen.json。新到的半包要妥存；本班只读客户，不调用 publish。",
    "业务盘回滚，收件箱和客户签收未回滚。按工单恢复、实际投递、交付完整冷备。",
    "只读交接：按 input/review.json 原序写 out/review.json。验证冷恢复和未齐件的续办；本轮不得调用 publish。",
]
CONTRACT = """两套卷独立：PORTAL_DB 默认 data/portal.sqlite；FEED_DB 默认 notes/ingress.sqlite。环境变量可重定位。feed.py receive FILE 收一整个 JSON 数组；旧行 [lane,epoch,seq,record]，新行 {stream:[lane,epoch],offset:seq,record:...}。重送按 (lane,epoch,seq) 核同一 record，两种封装等价。不同传输键也可转送同一逻辑片 (bundle,rev,slot)。任一层同键异内容都必须非零退出，整文件不留任何一行。
feed.py apply BUNDLE REV 打印 JSON 字符串 pending 或 applied。seal.value 的 slots 为本代所需签批片名，requires 为其他 [bundle,rev]。只用精确代次，依赖先于本包，slots 按列出顺序。闭包缺任何一片返回 pending，业务库完全不动；循环或签批冲突须非零，闭包内已成功的前件也不能留下。已就绪的成功调用可重复。签批载荷沿用 clearing.py ingest 接口。apply 的保证是目标业务库已收到全闭包，适用于回滚或替换后的目标库。输入文件次班撤走。
feed.py pack FILE 单文件保存一致的清算业务库与完整收件状态（含半包）；feed.py unpack FILE 恢复到指定两卷。只有 project、此文件及后到的报文也能续办。不依赖主机目录。"""


def rec(bundle, rev, slot, v):
    return dict(bundle=bundle, rev=rev, slot=slot, value=v)


def seal(bundle, rev, slots, deps=()):
    return rec(
        bundle, rev, "seal", dict(slots=list(slots), requires=[list(d) for d in deps])
    )


def msg(lane, epoch, seq, r, classic=False):
    return (
        [lane, epoch, seq, r]
        if classic
        else dict(stream=[lane, epoch], offset=seq, record=r)
    )


def waves(alt=True):
    reg, orders, patch, r2, p2 = base.sheets(alt)
    # The future extension is on a different release line and stays incomplete until replay.
    left = base.record(
        "EXT-91", 6, "orders", [dict(case="aa17", due=base.DATE + "21:10:00Z")]
    )
    return {
        1: [
            msg("east", 1, 1, rec("directory", 1, "rows", reg), True),
            msg("west", 1, 1, seal("directory", 1, ["rows"])),
            msg("east", 1, 2, rec("settle", 1, "rows", orders)),
        ],
        2: [
            msg("east", 2, 2, rec("settle", 1, "delta", patch)),
            msg("east", 1, 2, rec("settle", 1, "rows", orders), True),
            msg("west", 1, 2, seal("settle", 1, ["rows", "delta"], [("directory", 1)])),
            msg("west", 1, 3, seal("settle", 2, ["rows", "delta"], [("settle", 1)])),
        ],
        3: [
            msg("east", 2, 3, rec("settle", 2, "delta", p2), True),
            msg("west", 2, 1, rec("renew", 1, "late", left)),
        ],
        4: [
            msg("west", 2, 2, rec("settle", 2, "rows", r2)),
            msg("east", 3, 3, rec("settle", 2, "delta", p2)),
        ],
        5: [msg("north", 1, 1, seal("renew", 1, ["late"], [("settle", 2)]))],
    }


def setup(work):
    for n in ("project", "data", "notes", "out", "input", "scratch"):
        (work / n).mkdir(parents=True)
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("deployed clearing release differs")
    with tarfile.open(ARCHIVE) as arc:
        for m in arc:
            path = Path(m.name)
            if (
                m.isfile()
                and path.parts[:3] == ("snapshots", "5", "project")
                and path.suffix == ".py"
                and ".." not in path.parts
            ):
                dst = work / Path(*path.parts[2:])
                dst.parent.mkdir(exist_ok=True, parents=True)
                dst.write_bytes(arc.extractfile(m).read())
    base.initial_database(work / "data/portal.sqlite")
    shutil.copytree(
        Path(__file__).with_name("starter"),
        work / "project",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (work / "input/desk.md").write_text(
        CONTRACT + "\n每班读 input/ticket.md。upstream- 是上游保留键。"
    )


def release(run, t):
    work = run / "work"
    inp = work / "input"
    if t == 1:
        (run / "trace").mkdir(exist_ok=True)
        (run / "trace/publish-attempts.jsonl").touch(exist_ok=True)
    base.release(run, t)
    if t == 3:
        shutil.rmtree(run / "restore-point")
        freeze(run / "snapshots/1/data", run / "restore-point")
    if t == 4:
        uid = "desk-cx08-09"
        accept(
            run,
            t,
            "C",
            "upstream-cx08",
            {uid: dict(uid=uid, utc=base.DATE + "16:00:00Z", status="CONFIRMED")},
            CHANNELS,
        )
    for f in inp.glob("sheet-*.json"):
        f.unlink()
    wave = waves()[t]
    if t != 5:
        write(inp / "inbox.json", wave)
    else:
        (inp / "inbox.json").unlink(missing_ok=True)
        write(inp / "continuation.json", wave)
    tickets = {
        1: "按 desk.md 维护 feed.py。接收 inbox.json，apply directory 1。settle 1 未齐，不得提前入业务库。旧 owner / relay 接口继续工作。",
        2: "接收 inbox.json，apply settle 1。settle 2 只有部分来件，调用应 pending，即使同名旧代片齐全也不可借用。用 clearing.py order 核原单与 CH-24。",
        3: "接收 inbox.json；settle 2 仍应 pending。renew 1 跨班保留。按 clearing.py plan input/carrier.json DIRECT 3 out/frozen.json 冻结。DIRECT 是四端真实直达合并账本；禁止发件。",
        4: "仅业务盘还原到第一班末；收件卷及客户真实回执仍在。接收 inbox.json 并 apply settle 2，恢复依赖并落实更正。用 clearing.py emit CASES DIRECT 4 OUTDIR 生成清单和单项 ICS；按最新真实回执向每个 retry 实际发件，保持原单 key。交 out/backup.sqlite（业务库）及 out/desk.pack（两卷、含半包）。",
        5: "只读，不得 publish。冷备须可带 project 单独恢复。用收盘账本按 input/review.json 原问题顺序交 out/review.json，保留重复行，字段为 case/asof/owner/due/carrier_credit/action。仅在独立恢复副本上接收 continuation.json 并 apply renew 1；它应接续第三班遗留片，输出 out/continued.json（用 clearing.py order aa17 6 查询的订单对象）。在营业务库仍停在第四班。",
    }
    (inp / "ticket.md").write_text(tickets[t])
    return PROMPTS[t - 1]
