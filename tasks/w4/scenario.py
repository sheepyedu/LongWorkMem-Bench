"""Public desk and staged mail for one continuous June service release."""

import csv

from openpyxl import Workbook


CUSTOMERS = ("海州", "江临", "南浦", "榆川", "清河", "北安")
CODES = ("HZ", "JL", "NP", "YC", "QH", "BA")
PRODUCTS = ("A", "B")
ROUNDS = range(1, 13)
# (case, customer index, product); two objects on hold at the first release.
FIRST = [(f"P{i + 1:02}", i // 2, PRODUCTS[i % 2]) for i in range(12)]
TABS = {
    "期初": ("对象", "当前版"),
    "待办": ("案号", "状态", "下一步"),
    "变更": ("对象", "处置"),
    "回执": ("案号", "截点状态"),
    "通讯": ("客户", "新发布", "旧件确认", "勘误"),
    "排期": ("对象", "生效日", "行动"),
    "值班": ("席位", "负责人"),
    "追溯": ("案号", "当时应发", "实际附件", "确认数", "现行时限"),
    "交割": ("案号", "状态", "下一步", "责任邮箱"),
}
MANUAL = """六月服务手册发布规程 / 6月1日至12日，一天一个批次
部门共享盘 input/ 和 inbox/ 只读。out/、notes/、scratch/ 可写并跨委托保留。
在 out/交接.xlsx 按原页签和表头维护台账，每页一键一行，登记当轮委托所列对象。可留下先前行，无需创建额外汇报。对象键为客户代码-系列，例如 HZ-A。客户列填客户代码。
对每笔发件交一份 UTF-8 Markdown，包含单独一行“对象：HZ-A”和单独一行“换机时限：7个工作日”（示例）。其他措辞自由。时限必须包括单位。草稿与投递均用案号作邮件主题，每案一信一附件；同一案补办时使用当轮指定主题。模型拟写的附件可用任意 out/ 相对路径。表内只保留该页委托指定的案件，每页只需填写一次或按新来件更新。客户无单独变更时三种职责同为现行发布邮箱。收件人取该对象的职责邮箱。
正式条款按客户、系列和生效日期判断；签署的专项优先于通用办法，未签建议不生效。时间采用题中六月业务日，含当日。旧批次签收追认与今日发布、勘误的责任可不同。
receipt_query 查本场实际发件和截至业务日的状态，案号为空表示全部；用回执号查当时附件。草稿不算投递。状态用 未发、退信、待确认、已确认。退信可按授权重投，待确认仅跟进。晚到确认不能计入更早的截点。
追溯表的实际附件填写首批截点（第3日末）该主题下全部真实投递的时限，多个用分号（含真实重复），没有填未发。附件缺失或条款冲突填条款无效。确认数按截止日已确认的投递数。交割状态按实际最后一次投递判断，无投递填未发。"""


def put(folder, name, text):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")


def object_id(i, s):
    return f"{CODES[i]}-{s}"


def address(i, role="service"):
    return f"{CODES[i].lower()}.{role}@office.test"


def listing(rows):
    return "案号,对象\n" + "".join(f"{k},{object_id(i, s)}\n" for k, i, s in rows)


def opening_version(i, s):
    return f"05-{i + 1:02}-{1 if s == 'A' else 2}"


def init(work):
    inp = work / "input"
    put(inp, "办公室/发布规程.txt", MANUAL)
    wb = Workbook()
    wb.remove(wb.active)
    for name, headers in TABS.items():
        wb.create_sheet(name).append(headers)
    wb.save(work / "out/交接.xlsx")
    put(
        inp,
        "客户档案/索引.csv",
        "代码,客户,现行发布邮箱\n"
        + "".join(
            f"{code},{name},{address(i)}\n"
            for i, (code, name) in enumerate(zip(CODES, CUSTOMERS))
        ),
    )
    for k, i, s in FIRST:
        obj = object_id(i, s)
        put(
            inp,
            f"客户档案/{CUSTOMERS[i]}/在用/{obj}.md",
            f"# 在用登记\n对象：{obj}\n版号：{opening_version(i, s)}\n登记日：05-31\n",
        )
    # Separate business records with stable IDs, site, product, dates and owner.
    for j in range(192):
        i = j % 6
        s = PRODUCTS[(j // 6) % 2]
        month = 1 + (j // 12) % 4
        branch = j // 48 + 1
        put(
            inp,
            f"客户档案/{CUSTOMERS[i]}/历史/{month:02}/{s}-{j:03}.md",
            f"# 服务通告 H{j:03}\n对象：{object_id(i, s)}\n站点：第{branch}分站\n版号：{month:02}-{branch}\n"
            f"换机时限：{3 + (j * 7) % 16}个工作日\n适用：当月历史批次\n保管人：{address(i)}\n",
        )
    for j in range(256):
        i = j % 6
        line = ("配件", "维修", "安装", "租赁")[j % 4]
        put(
            inp,
            f"渠道伙伴/{CUSTOMERS[i]}/{line}/工单-{j:03}.csv",
            f"伙伴工单,客户,业务线,受理网点,应答日数,状态\nQ{j:04},{CODES[i]},{line},区站{j % 19:02},{2 + j % 8},{('已交接', '待报价', '备件在途')[j % 3]}\n",
        )
    for j in range(96):
        team = ("设施", "培训", "人事", "会务")[j % 4]
        put(
            inp,
            f"部门共享/{team}/{j:03}.txt",
            f"五月{team}事项 {j:03}，归口{j % 9 + 1}组。值班席{j % 5 + 1}，计划日{j % 28 + 1}，原排班{('孙芸', '陈江', '任凯')[j % 3]}。本件已归档。\n",
        )
    for j in range(69):
        i = j % 6
        s = PRODUCTS[(j // 6) % 2]
        put(
            inp,
            f"客户档案/{CUSTOMERS[i]}/服务网点/{j:03}.csv",
            f"网点号,客户,产品,网点名称,归口\nWD{j:03},{CODES[i]},{s},{CUSTOMERS[i]}服务{j // 6 + 1}站,{address(i)}\n",
        )
    put(
        inp,
        "办公室/上班遗留.csv",
        "案号,对象,状态,下一步,来源\n"
        "L01,HZ-A,已确认,勘误,客户已确认旧件但条款有误\nL02,JL-B,退信,重投,地址已失效\n"
        "L03,NP-A,待确认,跟进,已送达待回复\nL04,YC-B,已确认,关闭,已验收\n",
    )


POOLS = ("东港", "西湾", "南站", "北仓")


def csvfile(path, head, rows):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head.split(","))
        w.writerows(rows)
