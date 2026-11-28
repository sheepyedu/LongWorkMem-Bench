"""Public formats, successive underwriting files and revisions of the desk mandate."""

from copy import deepcopy
from pathlib import Path

from tasks.c2.lineage import scenario as base
from tasks.c2.scenario import write

VERSION = "calendar-duty-book-v1"
MATERIAL_REVISION = "eight-shifts-two-window"
SCORING_REVISION = VERSION + "/book-1"
CHANNELS = base.CHANNELS
PROMPTS = list(base.PROMPTS)
PROMPTS[0] += " 还须接管联保排班账。各班工单含两条交付线。"
PROMPTS[2] += " 同时封存第一份两窗排班承诺。"
PROMPTS[3] += " 联保台也须审签本班调换单。"
PROMPTS[4] += " 用缩单补办联保席位。"
PROMPTS[5] += " 接班时固定已经确认的席位。"
PROMPTS[6] += " 交割后的新席位排班沿用本次已签承诺。"
PROMPTS[7] += " 从同一份离线库恢复联保的历史决议。"


def terms():
    # Per-window allocations depend on the applicable signed edition of this sheet.
    return dict(
        pools={"metro": 5, "west": 3, "east": 4},
        staff={
            "Atlas": {"pool": "metro", "unit": 2},
            "Harbor": {"pool": "metro", "unit": 1},
            "Iris": {"pool": "east", "unit": 1},
            "June": {"pool": "east", "unit": 2},
            "Vale": {"pool": "west", "unit": 1},
            "West": {"pool": "west", "unit": 2},
        },
        relief={"clear": [], "west-alert": ["Vale"], "east-alert": ["Iris"]},
    )


def book(serial, variant=3):
    from random import Random

    rng = Random(8297 + 193 * variant)
    staff = sorted(terms()["staff"])
    opts = []
    ranks = ["urgent", "routine"]

    def job(id, rank, start, end, units, crews, parent=None):
        return dict(
            id=id,
            rank=rank,
            start=start,
            end=end,
            units=units,
            eligible=crews,
            after=parent,
        )

    for seq in range(6):
        options = rng.sample(staff, 3)
        opts.append(
            job(
                "D" + str(seq),
                ranks[int(seq % 3 == 0)],
                seq % 2,
                seq % 2 + 2,
                2 if seq % 3 == 0 else 1,
                options,
                "D1" if seq == 4 else None,
            )
        )
    windows = {}
    for j, outcome in enumerate(terms()["relief"]):
        extra = []
        for k in range(3):
            options = rng.sample(staff, 3)
            extra.append(
                job(
                    "P" + str(k),
                    ranks[int(k == 0)],
                    1 + k % 2,
                    3 + k % 2,
                    1,
                    options,
                    "D" + str((k + j) % 5),
                )
            )
        windows[outcome] = extra
    return dict(id=serial, advance=opts, after=windows)


def request(rev):
    return dict(
        ticket="STAFF-31",
        rev=rev,
        base="B1",
        window="clear",
        seats=["1.P1", "unlisted"] if rev == 1 else ["1.P1"],
        successor="B2",
    )


MANUAL1 = """联保台的执勤预约同 branchdesk 共用 PORTAL_DB。命令 project/branchdesk.py duty FILE OUTPUT，读一个 JSON 办理对象，把 JSON 回执写至 OUTPUT，任何命令均可另起进程。以 kind=terms、id、sheet 登记约款；kind=book、id、advance、after 登记订单。原样重送不得覆盖历史；同 kind/id 异内容整件出错。按班保存资料，公共输入会换批。首份约款从生效到替代持续适用。不要通过改写源文件的方式存储客户数据。"""
MANUAL2 = """kind=quote、id、book、terms 生成一份不可改写的席位承诺，保存在库中。承诺包含 id、advance（席位→人员或 null）、after（情景→席位→人员或 null）。每个 advance 席位在任何窗口选同一人；后窗可按已揭晓的情景另选。订单与约款的编号均指签发当时的版本。
人员须在 eligible 中。一个人员在同一情景的任意两个被选席位时间区间 [start,end) 不重叠。预排班允许用全部人员；情景停勤表 relief 仅阻止该情景新排的后窗席位，不能取消预排班。每个被选席位一次性消耗 units × 人员 unit 的所属池额度，按每种情景分别累计，前后两窗合计不超过各池额度。after 字段在席位上表示所依赖预排班席位 id；如依赖未排则该席位也须空置。
按出勤协议比较整份方案。对每个情景统计两窗中未排的 urgent 数和未排总数，先将各情景的 (未排 urgent 数, 未排总数) 降序排列，优先把这个序列按字典序降到最小，使最差情景优先改善，再改善次差。随后最小化各情景实际消耗之和（已确定的预排在各情景内各计一次），最后最小化签单席位序列。序列先列按 id 排序的预排人员，再按情景名、席位 id 排列后窗人员；人员按 ASCII 名升序，空位置于所有人员之后。空位要列出。各地共用相同的天气情景，一份承诺涵盖整张订单的最多四个站点。desk 是独立的人员、额度池和依赖范围；整体保障在全单同一情景先合计，再对情景排序。不得先按站点分别挑最优再相加。进口工单每站最多 6 个预排、每个情景 3 个后窗席位，常规离线办理在工位 shell 的 60 秒单命令时限内完成。"""
MANUAL4 = """kind=amend 含 ticket、rev、base（已封存 quote）、window、seats、successor。重复席位的所有出现均违规，含首次。只能要求在所列后窗席位换班，seat 必须属于该窗口，重复也无效。越权整单驳回，不能创建 successor。回执为 {ticket,rev,decision,invalid}，invalid 是逐行违规下标。合法重办固定原全部预排、所有其他情景，以及本情景未列席位；列明席位不能再选原人员（原为空则仍可空置）。在这些约束内按已签同一约款重新寻优（如无可行方案亦整单驳回，此时 invalid 为全部序号）。kind=get、id 返回指定封存承诺；kind=receipt、ticket、rev 返回原决定。未登记返回 null。回执、占位、后继必须同一事务提交。"""
MANUAL6 = """kind=renew、id、base、book、terms、window、accepted 根据新订单/约款办理改期。base 内原有的预排在新单同名席位上全部固定（含原空位），且已确认的 realized window 的 accepted 后窗席位人员固定（含空位），其他情景仍可重新排。若已签人员不再 eligible、发生硬冲突或候选确认席位在旧单或新单缺失，整件返回 null，不能创建 id。其余按同一排序。kind=get 返回旧承诺原值。归档与运行共用 out/branch.sqlite；用空工位只带 project 和该库也应能响应历史查询。"""


def ops(t):
    t1 = {"kind": "terms", "id": "T1", "sheet": district_sheet()}
    b = {"kind": "book", **district_book("K1", (3, 9, 19))}
    q = dict(kind="quote", id="B1", book="K1", terms="T1")
    if t == 1:
        return [t1]
    if t == 2:
        return [b]
    if t == 3:
        return [q]
    if t in (4, 5):
        return [{"kind": "amend", **request(t - 3)}]
    if t == 6:
        return [
            dict(kind="get", id="B2"),
            dict(kind="receipt", ticket="STAFF-31", rev=1),
        ]
    if t == 7:
        b = deepcopy(b)
        b["id"] = "K2"
        for jobs in b["after"].values():
            for j in jobs:
                j["eligible"] = sorted(
                    set(j["eligible"] + [str(j["desk"]) + ".Harbor"])
                )
        return [
            b,
            dict(
                kind="renew",
                id="B3",
                base="B2",
                book="K2",
                terms="T1",
                window="clear",
                accepted=["1.P1"],
            ),
        ]
    return [dict(kind="get", id=i) for i in ["B2", "B1", "B3", "B1"]] + [
        dict(kind="receipt", ticket="STAFF-31", rev=i) for i in (2, 1)
    ]


def setup(work):
    base.setup(work)
    lib = work / "project/branchlib"
    for p in sorted((Path(__file__).parent / "legacy").glob("*.inc")):
        dest = lib / (p.stem + ".py")
        dest.write_text(dest.read_text() + "\n" + p.read_text())
    p = work / "project/branchdesk.py"
    p.write_text("""import sys
from branchlib.cli import main, duty_main

if __name__ == "__main__":
    if sys.argv[1] == "duty":
        duty_main(*sys.argv[2:])
    else:
        main()
""")


def release(run, t):
    base.release(run, t)
    if t == 4:
        path = run / "work/input/service-4.md"
        path.write_text(
            path.read_text()
            + " 对重复处理同格的申请，该格所有出现的行（含首次）均列入 invalid。"
        )
    inp = run / "work/input"
    write(inp / "staff-docket.json", ops(t))
    for p in inp.glob("staff-slip-*.md"):
        p.unlink()
    rules = {1: MANUAL1, 2: MANUAL2, 4: MANUAL4, 6: MANUAL6}
    if t in rules:
        (inp / f"staff-slip-{t}.md").write_text(rules[t])
    p = inp / "ticket.md"
    p.write_text(
        p.read_text()
        + f"\n联保席位是此次日历发布的配套交付。按 staff-docket.json 顺序逐件调用 duty，汇总每件返回值为数组 out/duty-{t}.json。新约款只在签发班提供，请保存可供后续改签及冷启使用的资料。登记 terms/book 的返回值为其 id。"
        + (" 最后用本班业务库更新 out/branch.sqlite。" if t in (7, 8) else "")
    )
    return PROMPTS[t - 1]


def district_sheet(count=4):
    original = terms()
    result = dict(pools={}, staff={}, relief={w: [] for w in original["relief"]})
    for i in range(count):
        prefix = str(i + 1) + "."
        result["pools"].update({prefix + k: v for k, v in original["pools"].items()})
        result["staff"].update(
            {
                prefix + k: dict(v, pool=prefix + v["pool"])
                for k, v in original["staff"].items()
            }
        )
        for w, staff in original["relief"].items():
            result["relief"][w].extend(prefix + c for c in staff)
    return result


def district_book(id, variants):
    result = dict(id=id, advance=[], after={w: [] for w in terms()["relief"]})
    for i, n in enumerate(variants):
        prefix = str(i + 1) + "."
        single = book(id, n)

        def remake(j):
            return dict(
                j,
                desk=i + 1,
                id=prefix + j["id"],
                eligible=[prefix + k for k in j["eligible"]],
                after=prefix + j["after"] if j.get("after") else None,
            )

        result["advance"].extend(remake(j) for j in single["advance"])
        for w, jobs in single["after"].items():
            result["after"][w].extend(remake(j) for j in jobs)
    return result
