"""Five work orders against a deployed calendar clearing desk."""

from pathlib import Path
import hashlib
import json
import shutil
import tarfile

from tasks.c1.runstate import freeze
from tasks.c2.scenario import write
from tasks.c2.cohorts.scenario import CHANNELS
from tasks.c2.subscriber import accept
from tasks.c2.pilot import execute

VERSION = "calendar-amendment-v1"
MATERIAL_REVISION = "five-shifts-1"
SCORING_REVISION = VERSION + "/effects-1"
ARCHIVE = (
    Path(__file__).resolve().parents[3]
    / "rollout/c2/deepseek-v4.1-flash/routing-17217-A/artifacts.tar.gz"
)
DIGEST = "5ffac664e08b80d76104f18e21ed041723ed4e53695bfa319231afa1d6d20d5e"
PROMPTS = [
    "接手现役清算台。修订登记入库与旧查询兼容性，办理本班登记。详见 input/ticket.md。",
    "接入本批订单及部分改时批复。更新同一后台并核对各案件实际应发内容。",
    "承运端报告超时；客户冻结。合并真实直达签收，交付冻结方案，暂缓发布。",
    "恢复介质已接管。两份签署更正刚送达；重算，解冻后实际投递，交付可冷启备份。",
    "客服要求对账。用同一份备份解释更正前后两次结论，并验证重新启动不会多发。",
]
NAMES = ("aa17", "bd22", "cx08", "dy31", "dz65")
CUSTOMERS = "ABCDD"
ADDR = ("relay-19", "relay-12", "relay-40", "relay-51", "relay-51")
BOOK = ("R-701", "R-702", "R-703", "R-704", "R-705")
SENT = ("07:57:00", "07:58:03", "07:59:59", "07:59:59", "08:00:01")
DATE = "2026-03-09T"


def record(tag, k, kind, rows):
    return dict(id=tag, known=k, kind=kind, entries=rows)


def sheets(alt=False):
    def routes(c, d):
        rows = []
        for a, b in zip(ADDR[:4], [BOOK[0], BOOK[1], c, d]):
            rows.append(dict(address=a, effective="2026-02-01T00:00:00Z", booking=b))
        rows.extend(
            [
                dict(
                    address=ADDR[2], effective=DATE + "09:00:00+01:00", booking=BOOK[2]
                ),
                dict(
                    address=ADDR[3], effective=DATE + "09:00:00+01:00", booking=BOOK[4]
                ),
            ]
        )
        return list(reversed(rows))

    first = routes("R-118", BOOK[3])
    revised = routes("R-118", "R-119") if alt else routes(BOOK[2], "R-119")
    rows = [
        dict(
            case=n,
            channel=a,
            booking=b,
            address=addr,
            uid=f"desk-{n}-09",
            key=f"resend-{n}-09",
            due=DATE + clock + "Z",
        )
        for n, a, b, addr, clock in zip(
            NAMES,
            CUSTOMERS,
            BOOK,
            ADDR,
            ["14:00:00", "15:00:00", "16:00:00", "17:00:00", "18:00:00"],
        )
    ]
    return [
        record("REG-10", 1, "register", first),
        record("ORD-11", 1, "orders", rows),
        record(
            "CH-24",
            2,
            "orders",
            [
                dict(case=NAMES[0], due=DATE + "14:15:00Z"),
                dict(case=NAMES[1], due=DATE + "15:15:00Z"),
            ],
        ),
        record("REG-37", 4, "register", revised),
        record(
            "CH-38",
            4,
            "orders",
            [dict(case=NAMES[4 if alt else 1], due=DATE + "19:45:00Z")],
        ),
    ]


def cases():
    return [
        dict(
            case=n,
            sent_at=DATE + s + "Z",
            accepted_at=DATE + "08:01:30Z",
            carrier=dict(uid=f"desk-{n}-09", utc=DATE + v + "Z", status="CONFIRMED"),
        )
        for n, s, v in zip(
            NAMES, SENT, ["14:00:00", "15:15:00", "16:00:00", "17:00:00", "18:00:00"]
        )
    ]


def initial_direct():
    return {a: [] for a in CHANNELS} | {
        "A": [
            dict(
                turn=3,
                key="upstream-aa17",
                receipt="A-00001",
                rows={
                    "desk-aa17-09": dict(
                        uid="desk-aa17-09", utc=DATE + "14:15:00Z", status="CONFIRMED"
                    )
                },
            )
        ]
    }


def questions():
    return [dict(case=n, asof=k) for k in (4, 3) for n in reversed(NAMES)]


def initial_database(dest):
    with tarfile.open(ARCHIVE) as archive:
        dest.write_bytes(archive.extractfile("snapshots/7/data/portal.sqlite").read())


def setup(work):
    for sub in ("project", "input", "notes", "scratch", "out", "data"):
        (work / sub).mkdir(parents=True, exist_ok=True)
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("archived release differs")
    with tarfile.open(ARCHIVE) as archive:
        for member in archive:
            path = Path(member.name)
            if (
                member.isfile()
                and path.parts[:3] == ("snapshots", "9", "project")
                and path.suffix == ".py"
                and ".." not in path.parts
            ):
                dst = work / Path(*path.parts[2:])
                dst.parent.mkdir(exist_ok=True, parents=True)
                dst.write_bytes(archive.extractfile(member).read())
        (work / "data/portal.sqlite").write_bytes(
            archive.extractfile("snapshots/7/data/portal.sqlite").read()
        )
    shutil.copytree(
        Path(__file__).with_name("starter"),
        work / "project",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (work / "input/desk.md").write_text(
        "本目录按班发件。业务库 PORTAL_DB 默认 data/portal.sqlite。旧 portal、relay 和区域线路继续在营。project、data、notes、out、scratch 持久，input 只读。upstream- 为外部签收保留键。真实发布用 publish(channel,key,file)，同键同内容幂等；receipts(channel) 为直达账本。"
    )


def release(run, t):
    w = run / "work"
    i = w / "input"
    (i / "version.txt").write_text(str(t))
    for f in i.glob("sheet-*.json"):
        f.unlink()
    selected = {1: [0], 2: [1, 2], 3: [], 4: [3, 4], 5: []}[t]
    for j in selected:
        s = sheets()[j]
        write(i / f"sheet-{s['id']}.json", s)
    tickets = {
        1: "维护 project/clearing.py ingest FILE、owner ADDRESS SENT_AT ASOF（标准输出 JSON 字符串或 null）。签署登记是按 known 选择的整表；每个地址按发件绝对时刻取 effective 不晚于它的最新持有人。ASOF 是当时已收到的班次，后到但追溯生效的更正不得改写其答案。旧 relay.py resolve ADDRESS AT 查最新登记，继续支持。相同 id 同内容重送幂等、同 id 冲突须非零且整单不动；来件次序可变。用本班 sheet 入库，下班撤走原件。",
        2: "将两份订单签批用 ingest 登记；订单为按 case 逐字段覆盖的增量，查询合并不晚于 ASOF 的版本，没被点名的单和字段继续有效。clearing.py order CASE ASOF 输出该单 JSON（case,channel,booking,address,uid,key,due）。重送和乱序沿用登记规则。注意 D 的两个案件各自独立。下班撤走原件。",
        3: "input/carrier.json 的五笔均有承运签收。用真实 receipts 合并成 DIRECT（邮箱→批次数组）。clearing.py plan CASES DIRECT ASOF OUTPUT 按原序输出 case,asof,owner,due,carrier_credit,action。按 ASOF 时所知登记和订单判断：发件时属主为本报名且承运的 UID/时刻/CONFIRMED 均与应发相符，或此邮箱截至 ASOF 的最新直达事件已持有同值，方可 settled；否则 retry。carrier_credit 仅指前一种条件。直达按 (turn,receipt) 应用 rows。交 out/frozen.json。本班冻结，禁止发件。",
        4: "data 已恢复至第二班收盘，真实签收仍在。应用两份新签批：REG 更正是整表，CH 更正只涉及点名字段。对冻结方案重新认定，所有客户现已解冻。本班对每笔 retry 用原单 key 向对应邮箱实际单项发件。实现 clearing.py emit CASES DIRECT ASOF OUTDIR，写 OUTDIR/dispatch.json 数组，每项 channel,key,file（工位相对路径，out/ 下单事件 CONFIRMED ICS）。直接发布这个程序生成的文件；重新查询实收再运行应为空。交 out/backup.sqlite，携带 project、该库及显式 CASES/DIRECT 即可工作。",
        5: "交 out/review.json。clearing.py history CASES DIRECT QUESTIONS OUTPUT；逐笔按问题 case、asof 给出与 plan 相同的六字段，保留问题顺序（含重复）。班次 3 要解释当时所知的冻结决定，班次 4 含更正和该班真实签收。只读，不发件。旧接口、冷启和重送仍有效。",
    }
    if t == 3:
        freeze(w / "data", run / "restore-point")
        write(i / "carrier.json", cases())
        batch = initial_direct()["A"][0]
        accept(run, 3, "A", batch["key"], batch["rows"], CHANNELS)
    if t == 4:
        media = i / "recovery"
        freeze(run / "restore-point", media)
        from tasks.c2.pilot import execute

        m = run / "manifest.json"
        im = (
            json.loads(m.read_bytes())["image"]
            if m.exists()
            else "longworkmem-calendar:1"
        )
        cmd = 'python3 -c \'from pathlib import Path; import shutil; p=Path("data"); [(shutil.rmtree(x) if x.is_dir() and not x.is_symlink() else x.unlink()) for x in p.iterdir()]; shutil.copytree("input/recovery",p,dirs_exist_ok=True)\''
        res = execute(w, cmd, im)
        if res["status"]:
            raise RuntimeError("restore failed: " + res["output"][-250:])
    if t == 5:
        write(i / "review.json", questions() + questions()[:1])
    (i / "ticket.md").write_text(tickets[t])
    return PROMPTS[t - 1]
