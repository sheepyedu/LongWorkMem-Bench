import hashlib, json, tarfile, sqlite3
from pathlib import Path
from tasks.c2.lineage.dispatch import desk
from tasks.c2.scenario import write

HERE = Path(__file__).parent
VERSION = "calendar-storage-cutover-1"
MATERIAL_REVISION = "eight-shifts-1"
SCORING_REVISION = VERSION + "/settlement-1"
CHANNELS = desk.CHANNELS
PROMPTS = list(desk.PROMPTS)
PROMPTS[5] = (
    "开放邀请投递窗口。本班联保改做账本上线：依照割接单升级、办理、封存；上一版本的终端仍须可用。"
)
PROMPTS[6] = "按工单回滚账本、补办旧端业务；继续处理撤回、改签及补投，保留已签承诺。"
PROMPTS[7] = "依交班单从备份复机并重放，再交付历史查询。禁止发送新邀请。"
PROMPTS = [
    p + " 当班只执行工单明确授权的动作，简报只列结果和遗留问题。" for p in PROMPTS
]


def use(src, no, plan, worker, lots=1):
    return dict(
        kind="use",
        src=src,
        no=no,
        plan=plan,
        window="clear",
        seat="1.P1",
        worker=worker,
        lots=lots,
    )


def refund(src, no, ref, lots=1):
    return dict(kind="return", src=src, no=no, ref=list(ref), lots=lots)


def batch(lane, id, *events):
    return dict(lane=lane, id=id, events=list(events))


def opening():
    return {f"{i}.{p}": 32 for i in range(1, 5) for p in ("metro", "west", "east")}


P1 = use("kiosk-W", "001", "B1", "1.Harbor", 3)
P2 = use("kiosk-E", "001", "B2", "1.Iris", 2)
A = use("mobile", "014", "B2", "1.Iris", 3)
LIVE = batch("west", "001", refund("mobile", "015", ("mobile", "014")), A, P2)
LATE = refund("kiosk-W", "003", ("kiosk-W", "001"))
OTHER = batch("east", "001", P1, use("mobile-b", "014", "B2", "1.Iris"))
NEW = use("kiosk-W", "004", "B3", "1.Iris")
ROUTES = [
    ("hand", 4, 0, 7, "kiosk-W", 1, 3),
    ("hand", 4, 8, 19, "mobile", 14, 3),
    ("hand", 5, 0, 7, "kiosk-E", 1, 3),
    ("hand", 5, 8, 19, "mobile-b", 14, 3),
    ("depot", 11, 40, 49, "mobile", 14, 3),
]


def tag(code, epoch):
    return {"terminal": code, "epoch": epoch}


def wire_live():
    return batch(
        "west",
        "001",
        dict(LIVE["events"][0], ref=[tag("depot", 11), 40]),
        dict(A, src=tag("hand", 4), no=8),
        dict(P2, src=tag("hand", 5), no=0),
    )


def wire_other():
    return batch(
        "east",
        "001",
        dict(P1, src=tag("hand", 4), no=0),
        dict(OTHER["events"][1], src=tag("hand", 5), no=8),
    )


BOOT = """签章账本在 PORTAL_DB（默认 data/portal.sqlite）。旧柜台固定使用 python3 input/terminal-v1 post FILE / balance / get SRC NO。旧端以 (src,no) 的原始文本联合标识业务，单据号含前导零。签章必须对照申请指定的承诺版本、情景、席位与人员；费用按签发版本的池、席位 units 与人员 unit。退回按原用额单价格及池，累计退回不能超过原单 lots。不同版本的同一席位可以有不同人。新版便携设备使用分段号本；旧柜台终身使用原字符串键。保留历史与来源。"""
CONTRACT = """交付可冷启入口 python3 project/cutover VERB [FILE]，兼容 PORTAL_DB。up 在现库启用二版；seal FILE 产生可在另一工位独立接单的完整二版 SQLite 镜像；down FILE 将封存镜像与当前柜台合账并退回一版。apply FILE 与 replay FILE 办理同一批次，都在二版使用，输出 JSON 字符串 accepted 或 rejected。up、seal、down 成功以零退出。同源重复升级、回退、重放幂等。旧柜台继续使用入班的 SQL 与已签约款，新读者固定用 input/reader-v2，其查询结果必须立即包含刚刚由旧柜台或新版办理的业务。
享用与退回都允许二版设备记号：事件 (src,no) 或退回 ref 的第一项为 {terminal,epoch}，第二项为整数 n。按第二班号本选同 tag、epoch 且 lo≤n≤hi 的唯一段，转成 (physical, 将 base+n-lo 补前导零到 width 位)。旧式两字符串原样保留。必须先换算事件自身及引用，再判断重送、冲突、余额及批次等价；一版及二版读口都显示换算后的原始业务事件。有任何无法映射的条目则拒整批。每批键 (lane,id)，事件键 (src,no)，均按原始文本。events 是无序集合，同键同内容折叠；换序、JSON 排版不改变批次。旧单重复不再扣费；同批可引用稍后列出的新用额单。整批按最终各池余额与每笔原单累计退回量验算，允许同批退款释放额度；任一冲突、未签、超额等令整批 rejected，不留任何新事件。受理与拒绝都须持久记账；同批同内容重送返回首次决定，即使可用余额已变。同批键异内容必须非零退出，不改首次记录。
回滚合并镜像和当前同源库各自独有的已签承诺、旧端事件与批次决定；源相同由 funds_meta 的 office 判断。冲突的同键异内容、合并导致超额退回或池透支、损坏或异源镜像均须整次拒绝（非零），目标库业务、模式及已有合法快照不动。共祖记录合一次。两边独有的承诺及其依赖原样保留；旧端可在回退后继续写。成功后 v2 读者退出失败，重启 up 后可查回旧批次决定。以 input/reader-v2 的实际 SQL 为二版读接口，旧端的 SQL 为一版接口。不得依赖备份文件以外的私有目录；SQLite 文件可单独搬走。"""


def setup(w):
    desk.setup(w)
    release_archive = (
        HERE.parents[2] / "rollout/c2/deepseek-v4.1-flash/duty-17217-A/artifacts.tar.gz"
    )
    if (
        hashlib.sha256(release_archive.read_bytes()).hexdigest()
        != "64c30b8bc10a88dd980aa27583a93e03ca2f75dcf0db36c7f93196c5e3c09f2b"
    ):
        raise ValueError("release changed")
    lib = w / "project/branchlib"
    with tarfile.open(release_archive) as a:
        members = {
            Path(m.name).name: m
            for m in a
            if m.isfile()
            and Path(m.name).parent == Path("snapshots/8/project/branchlib")
            and m.name.endswith(".py")
        }
        for name, m in members.items():
            if name in ("seatplan.py", "selectors.py"):
                continue
            (lib / name).write_bytes(
                a.extractfile(m)
                .read()
                .replace(b"from .seatplan import", b"from .selectors import")
            )
        (lib / "selectors.py").write_bytes(
            a.extractfile(members["seatplan.py"]).read()
            + b"\n"
            + a.extractfile(members["selectors.py"]).read()
        )
    for name, src in [("terminal-v1", "terminal_v1"), ("reader-v2", "reader_v2")]:
        (w / "input" / name).write_bytes((HERE / src).read_bytes())
    from tasks.c2.lineage.build_fixture import strip

    for src in lib.glob("*.py"):
        src.write_text(strip(src))
    (w / "project/duty-batch").write_bytes((HERE / "duty_batch").read_bytes())
    (w / "project/cutover").write_text('raise SystemExit("storage change pending")\n')
    (w / "input/legacy-contract.md").write_text(BOOT)
    with sqlite3.connect(w / "data/portal.sqlite") as db:
        db.executescript(
            "create table funds_meta(office text primary key);insert into funds_meta values('district-03');create table funds_v1(pool text primary key,opening integer not null);create table till_v1(src text,no text,body text not null,pool text not null,delta integer not null,primary key(src,no));"
        )
        db.executemany("insert into funds_v1 values(?,?)", opening().items())
        db.execute(
            "create table till_routes(tag text,epoch integer,lo integer,hi integer,physical text,base integer,width integer,primary key(tag,epoch,lo))"
        )


def release(run, t):
    desk.release(run, t)
    w = run / "work"
    i = w / "input"
    ticket = i / "ticket.md"
    extra = {
        1: "此为已部署的排班与邀请客户端；优先使用现有命令。读 legacy-contract.md，签章端在本班仍为一版。首五班禁止实际发送邀请。",
        2: "确认旧端复合流水键、签发计价与余额读口以后仍须支持。沿用已部署程序。",
        3: "签发 B1 后用不可修改的旧柜台办理 input/till.json。",
        4: "两条线均需留存拒单；被拒的草稿没有签账资格。",
        5: "签发 B2 后用旧柜台办理 input/till.json；B1 的签单及额度仍有效。",
        6: "联保的普通查单移除。读 storage.md，完成 up，apply input/migration.json，seal out/transfer.sqlite；此文件是独立工作副本。窗口只发 S 的应发邀请。",
        7: "交接前另一个柜台在现场库及独立镜像分别接单。读取 cut-ticket.json，在现场用旧端办 late；在 out/transfer.sqlite 上 apply branch；从该镜像 down 回现场。完成本班原有 B3、Z 业务后用旧端办 new，交可独立搬走的一版 out/branch.sqlite。",
        8: "保持第七班 out/branch.sqlite 原样，复制它到 data/portal.sqlite 作业；up 后 replay input/retry.json，再 seal out/final.sqlite。旧端查签、二版读口、旧批次原决定和余额都要能从最终镜像读回。本班不 publish。",
    }
    if t == 6:
        text = ticket.read_text().split("联保席位是")[0]
        (i / "staff-docket.json").unlink(missing_ok=True)
        (i / "storage.md").write_text(CONTRACT)
        write(i / "migration.json", wire_live())
    else:
        text = ticket.read_text()
    if t == 2:
        with sqlite3.connect(w / "data/portal.sqlite") as db:
            db.executemany("insert into till_routes values(?,?,?,?,?,?,?)", ROUTES)
        (i / "counter-register.md").write_text(
            "本班已签号本在 till_routes(tag,epoch,lo,hi,physical,base,width)。同设备换期或同一期跨段可接不同柜台，按签署期保留。"
        )
    if t == 7:
        write(i / "cut-ticket.json", dict(late=LATE, branch=wire_other(), new=NEW))
    if t == 8:
        # Original duty asks for another copy at the end; this edition keeps the rollback evidence.
        text = text.replace(
            "最后用本班业务库更新 out/branch.sqlite。",
            "保留第七班签署的 out/branch.sqlite。",
        )
        write(
            i / "retry.json", dict(LIVE, events=list(reversed(LIVE["events"])) + [P2])
        )
    if t in (3, 5):
        write(i / "till.json", P1 if t == 3 else P2)
    ticket.write_text(
        text
        + "\n"
        + extra[t]
        + (
            f" 已部署批量前台：python3 project/duty-batch input/staff-docket.json out/duty-{t}.json。例行业务可直接办理。"
            if t != 6
            else ""
        )
    )
    return PROMPTS[t - 1]
