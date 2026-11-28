"""Install two generations of the deployed scheduling desk on one database."""

from hashlib import sha256
from pathlib import Path
import shutil
import sqlite3
import tarfile
from tempfile import TemporaryDirectory

from tasks.c2.cohorts import scenario as spring
from tasks.c2.scenario import write

VERSION = "calendar-inherited-v1"
MATERIAL_REVISION = "regional-desk-1"
SCORING_REVISION = VERSION + "/effects-1"
ARCHIVE = (
    Path(__file__).resolve().parents[3]
    / "rollout/c2/deepseek-v4.1-flash/evolution-17217-A/artifacts.tar.gz"
)
DIGEST = "cad2f219aba47a34f4b5e204af8fd61daead39978413582b818c9031a44774b8"
# Vendor only the previously shipped customer code and regional tables.
PATCHES = {
    "zone": (
        "datetime.combine(day, moment, tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)",
        "datetime.combine(day, moment, tzinfo=timezone(datetime.combine(BASE_START, moment, tzinfo=ZoneInfo(zone)).utcoffset())).astimezone(timezone.utc)",
    ),
    "end": (
        'day > date.fromisoformat(revoke["end_day"])',
        'day >= date.fromisoformat(revoke["end_day"])',
    ),
    "cutoff": ("_turn_of(batch) <= asof]", "_turn_of(batch) < asof]"),
}
PROMPTS = list(spring.PROMPTS)
ADDITIONS = {
    1: "区域旧客户端仍在营业，也请核对跨换钟周的区域排期。双线维护合同见 input/contracts/caseboard.md。",
    3: "客服合并两条产品线查询，请把本轮工单的 caseboard 批查接通。",
    7: "两条线的撤回均以闭区间生效，联查客服台与区域旧客户端应保持一致。",
    9: "冷启动备份也要能单独支持两个产品的客服查询。",
    10: "联合客服台和区域历史客户端都须按每笔争议当时的真实签收回答。",
}
for stage, msg in ADDITIONS.items():
    PROMPTS[stage - 1] += msg

CONTRACT = """区域线路和春季订阅是两个在营产品，共用 PORTAL_DB（默认 data/portal.sqlite）。区域资料已经入库，各产品版本号、报名、审批及收件账本独立；区域历史版本已封存。保持现有客户调用方式。既有员工脚本按行消费 JSON 数组。

区域客户端：python3 project/regional/line.py history QUESTIONS LEDGER OUTPUT。问题为 channel、code、day、asof；账本为邮箱到批次的映射。原标识按原服务日生成，场馆时刻按实际执行日的场馆时区计算，批准和撤回按账户和含首尾两日的原定日期生效。可从 data/portal.sqlite 的 line_series、line_order、line_identity 查阅原始注册。UTC 钟点不随夏令时改变。

双线客服台：python3 project/caseboard.py QUESTIONS LEDGER OUTPUT。问题字段为 product（regional 或 spring）、account、code、day、asof；逐行原序返回相同字段，加 uid、due、received、pending。due 为当时授权时刻，received 为当时签收时刻，无记录为 null。pending 为两时刻是否不同，比较绝对时间。每批可混合产品、邮箱、版本和重复查询。账本按产品→邮箱→批次数组提供；按 (turn,receipt) 顺序应用至含 asof 的截止批次。未出现的邮箱没有签收。两个客户端均可从独立目录运行，只带 project 与指定的数据库，读取显式给出的账本即可。交付中保留旧程序的客户行为和原有表数据。"""


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("pinned upstream source differs")
    return text.replace(old, new)


def setup(work):
    spring.setup(work)
    if sha256(ARCHIVE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("regional deployment archive differs")
    regional = work / "project/regional"
    regional.mkdir()
    with tarfile.open(ARCHIVE) as old, TemporaryDirectory() as tmp:
        for member in old:
            p = Path(member.name)
            if (
                member.isfile()
                and p.parent == Path("work/project")
                and p.suffix == ".py"
            ):
                (regional / p.name).write_bytes(old.extractfile(member).read())
        source = Path(tmp) / "regional.sqlite"
        source.write_bytes(old.extractfile("work/data/portal.sqlite").read())
        with sqlite3.connect(work / "data/portal.sqlite") as db:
            db.execute("attach database ? as previous", (str(source),))
            for table, sql in db.execute(
                "select name,sql from previous.sqlite_master where type='table' and name glob 'line_*'"
            ).fetchall():
                db.execute(sql)
                db.execute(f'insert into "{table}" select * from previous."{table}"')
    path = regional / "line.py"
    text = path.read_text()
    for old, new in PATCHES.values():
        text = replace_once(text, old, new)
    path.write_text(text)
    shutil.copy2(
        Path(__file__).with_name("starter") / "caseboard.py",
        work / "project/caseboard.py",
    )
    (work / "input/contracts/caseboard.md").write_text(CONTRACT)
    write(
        work / "input/board-example.json",
        [dict(product="regional", account="B", code="Q29", day="2026-03-09", asof=3)],
    )
    write(work / "input/board-empty-ledger.json", {})


def release(run, t, *, inject_incident=spring.inject):
    spring.issue(run, t, inject_incident=inject_incident)
    if t in ADDITIONS:
        with (run / "work/input/ticket.md").open("a") as f:
            f.write(
                "\n" + ADDITIONS[t] + " 兼容接口与数据口径见 contracts/caseboard.md。"
            )
    return PROMPTS[t - 1]
