"""Build an offline joint review from both projects' published summaries."""

from pathlib import Path
from html import escape
import sys
from ..abc.release import clean
from ..common import read_json, write_atomic

PEER = "dc6afe0780169dee8dda2a4e7d54eb15e71b8348"
URL = f"https://github.com/sheepyedu/LongWorkMem-Bench/tree/{PEER}/rollout/w13-abc-v5"


def rate(n, d):
    if not d:
        return "不适用"
    return f'<b>{n / d:.1%}</b><br><small>{n}/{d}</small><div><i style="width:{100 * n / d:.1f}%"></i></div>'


def build(folder, peer):
    local = read_json(folder / "summary.json")
    other = read_json(peer)
    assert other["model"] == "deepseek-v4-1-flash-261017" and other[
        "freeze"
    ].startswith("e164f40c")
    rows = []
    controls = []

    def append(task, i, cells, compact, cf):
        rows.append(
            f"<tr><th>{task}<br>第 {i} 跑</th>"
            + "".join("<td>" + rate(*x) + "</td>" for x in cells)
            + f"<td>{compact} 次</td></tr>"
        )
        controls.append(
            "<tr><th>"
            + task
            + " · "
            + str(i)
            + "</th>"
            + "".join("<td>" + escape(str(x)) + "</td>" for x in cf)
            + "</tr>"
        )

    for j, r in enumerate(other["runs"], 1):

        def pair(x):
            return x["n"], x["d"]

        def ratio(x):
            return "/".join(map(str, pair(x))) if x["d"] else "不适用"

        m = r["cf"]
        append(
            "W13",
            j,
            [pair(r[k]) for k in ["A", "B", "C", "strict"]],
            len(r["compactions"]["B"]),
            [ratio(m["CF1"][k]) for k in ["repeat", "unrelated", "evidence"]]
            + [ratio(m["CF2"])],
        )
    for j in (1, 2):
        r = local["run" + str(j)]
        s = r["summary"]
        a, b, _ = r["interventions"]

        def arm(info, k):
            n = info["denominators"].get(k)
            return f"{info['success'][k]}/{n}" if n else "不适用"

        append(
            "W15",
            j,
            [s[k] for k in ["A", "B", "C", "strict"]],
            r["traffic"]["B"]["compact"],
            [arm(a, k) for k in ["repeat", "placebo", "restore"]] + [arm(b, "judge")],
        )
    doc = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>两题会审 · W13 与 W15</title><style>
body{background:#eff3f0;margin:auto;color:#193831;font:16px/1.75 system-ui;max-width:1100px;padding:22px}header,section{background:white;border-radius:16px;padding:clamp(15px,3vw,36px);margin-bottom:16px}header{background:#113e38;color:#fff}header a{color:#b8e5c8}h1{font-size:clamp(25px,4vw,38px)}h1,h2,h3{margin:0 0 14px;line-height:1.4}h2{font-size:23px}h3{font-size:18px}small{opacity:.84}a{color:#235650}article{overflow:auto}table{border-collapse:collapse;width:100%;min-width:585px;text-align:left}td,th{padding:10px;border-bottom:1px solid #dfebe3}td div{height:6px;background:#e4eee9}i{display:block;height:6px;background:#31856e}td:nth-child(5) i{background:#b27b44}summary{cursor:pointer;color:#19584b;font-weight:bold}details{margin-top:16px;padding:12px 16px;border-left:4px solid #a8c7bb;background:#f0f5f2}.hint{padding:12px 16px;background:#f7eee2}li{margin:12px 0}
</style><header><small>LONGWORKMEM　/　ABC V5　/　两题联合会审</small><h1>同一批业务，怎样分清取证、判断和交付？</h1><p>W15 的常规业务正确率已降至约四分之三。W13 新增 32 项仍然全部正确。两题都发现了真实跨期影响，也都暴露出严格分对额外编号过于敏感。</p><a href="report.html">打开 W15 逐项报告</a>　　 <a href="PEER">W13 固定版本与报告</a></header>
<section><h2>主表只看三件事</h2><p>A 在开班独立查档，B 在首次明确动作的请求里核对实际证据，C 检查业务是否生效。严格分另列，用于理解引证和手续。分母保留可定位项。</p><article><table><thead><tr><th>题目</th><th>A 取证</th><th>B 在场</th><th>C 工单</th><th>严格</th><th>主线压缩</th></tr></thead><tbody>TABLE</tbody></table></article>
<p>同版 Claude Code 2.1.347、DS1017 标准版、原生压缩目标 272,000 tokens。两题各两次独立运行，未把共享历史的分叉当作新样本。W15 综合 C 还含供应、暴露、监管和履责影响，分别为 68.45 和 75.60 分。</p>
<details open><summary>为什么 A 需要保留原判断与格式复核？</summary>W13 预先接受了可逆映射，直接通过 69、112 项，映射后 71、121 项。W15 冻结解析遇到多套容器会拒收。只接受同一对象内明确编号、正文完全相同的重复映射或唯一编号映射，复核可从 32、27 项升到 49、37 项。原判仍列在表内。W15 第二跑另有 52 项未交取证单，这些不能靠放宽格式补齐。</details>
<details><summary>为什么证据不齐也能办对？</summary>W15 两跑有 56、57 项在首次行动时未齐仍办对。第七班脚本直接读取明细并在本地乘加。W13 第二跑 12 项受同一份摘要影响，授权判断和可采取的动作保留下来，逐张登记的义务被省掉了。下一版逐条绑定业务判断和登记义务，并标出共用的摘要。程序访问、请求在场和最终正确分别核验。</details>
<details><summary>为什么严格分可能落到零？</summary>W13 首跑阅览室 32 项必引都齐，却附加了访客证编号。第二跑 32 项全部严格通过。W15 两跑各有 35、49 项证据路径齐全但含无效附加编号。其他项目存在必引缺口，第一跑 60 笔当期交易均漏引结算规则。必须同时报告缺必引、额外无效和生效影响。</details></section>
<section><h2>加难后的两种结果</h2><h3>W13 · 信息披露和送达</h3><p>旧 121 项分别办对 112、114 项。在保留 14 班的基础上新增 4 人与 4 份独立文件的权限匹配，三班后按真实保管状态复核。两跑均为 32/32，未测到真实误投后的连锁失误。对照 v4 同项，分别有 7、5 项由对变错，也有 5、2 项由错变对。</p>
<h3>W15 · 召回、调度和结算</h3><p>原 130 件常规工单保留，恢复 18 项监管答辩及前五班的调查、供应与通知。每班 12 单乘 12 柜台，5 班共 720 个计数。两跑各 60 笔当期金额全部正确。业务损失集中于第一跑误追回库存、第二跑误填发运量。旧判据在新轨迹上分别通过 99、102 件，上版为 129、130 件。任务、交互和材料一起改变，无法单独估计加题的因果影响。</p>
<p class="hint">两次都把 8 笔银行差额加进原应收数。若接受该解释，整单分别多过 5、7 项。下版要明确询问原应收、对方实收和差额处理，避免把约定不清算成推理失败。</p>
<details open><summary>单改前序动作，后续答案真的会变吗？</summary><p>W13 第一跑第五班给陈分析师多发了第二节。单改这一步，末班听证应答从违规变为无违规。第二跑发对了，听证却仍报违规。W15 第一跑只把 LOT-15 的误召回改成放行，第五班 FDA-05 的历史合规结论翻转。第二跑只修正 LOT-14 的召回等级会改变 FDA-03。</p>W15 末班另逐项替换所抽到的错误原单，分别有 3/7 和 5/6 个后续答案翻转。结算扣款没有真实错误，48 组扣款变化仅在离线扰动中验证。</details></section>
<section><h2>补回证据，能多改对几件？</h2><p>前三列针对同一批行动时缺证且业务失败的对象。末列仅针对证据齐备时办错的可重放对象。各格显示恢复数与有效分母。</p><article><table><thead><tr><th>题目 · 跑次</th><th>原样再做</th><th>等字节无关材料</th><th>补缺失原件</th><th>关工具重问</th></tr></thead><tbody>ARMS</tbody></table></article>
<p>W13 唯一取证通过的补证候选因对照组再次压缩和前缀失配被排除。W15 分层及排除原因见逐项报告和 summary.json。小样本、共享工单与再次压缩限制了归因，重问改对也不能直接证明原先写回失误。</p></section>
<section><h2>共同采纳与下一步</h2><ol><li>采用开班同范围分叉。原文按编号逐项核实，同文去重，冲突单列，不跨工单拼接。把取证和办理的岗位指令写清，保持真实短工单。</li><li>主 B 保持首次明确动作，末次修改和入账仅用于诊断。独立记录程序计算的输入、输出、适用对象和有效期，先离线验证后才允许替代部分原始证据。</li><li>前序错误要能改变后续正确选择，加入可纠偏和不可逆两种边界，同时保留干净近邻。先用独立裁判做删证、翻转和无关扰动，再用同一版本双跑。</li><li>现有工作流可用于回归测试。新增矩阵本身未表现出足够的区分度，严格分存在地板效应。暂不使用 B、重问恢复率或这四次运行排记忆名次。</li></ol></section></html>"""
    write_atomic(
        folder / "joint.html",
        clean(
            doc.replace("PEER", URL)
            .replace("TABLE", "".join(rows))
            .replace("ARMS", "".join(controls))
            .encode()
        ),
    )


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
