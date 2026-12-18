// Four independent observations per ID, in chronological model order.
const labels = {
  A: '取证',
  B1: '曾查',
  B: '行动前',
  C: '生效',
  strict: '严格',
  A_key: '取证复核',
  B1_stdout: '曾查复核',
  B_stdout: '行动前复核',
}
const listKeys = Object.keys(labels)
const runTitles = ['1214 · 一', '1214 · 二', '1017 · 一', '1017 · 二']
const byRun = grid(
  ['部署 · 运行', ...listKeys.map((k) => labels[k]), '主线压缩'],
  versions.runs.map((run, i) => [
    runTitles[i],
    ...listKeys.map((k) => frac(run.metrics[k])),
    run.compactions,
  ]),
)
const delta = (value) => (value == null ? '—' : (value > 0 ? '+' : '') + value.toFixed(2))
const pools = grid(
  ['有效观测合并', '1214', '1017', '1017 减 1214（百分点）'],
  listKeys.map((k) => [
    labels[k],
    cell(versions.pooled[k].reference),
    cell(versions.pooled[k].rerun),
    delta(versions.pooled[k].delta_pp),
  ]),
)
$('matrix').innerHTML =
  '<p>旧版 1214 和本次 1017 分别运行两次。档案、工单、工具和评分器一致。不同主线会产生不同送达结果，后续听证要按各自实际状态判断。</p><div class="scroll">' +
  byRun +
  '</div><details><summary>两次运行合计及百分点差异</summary><div class="scroll">' +
  pools +
  '</div><p>各版按有效事项总数计算。A 复核仅补认已经写在键名里的来源编号，B1 和 B 复核只补认已送达的异常输出。两次运行不构成稳定性或因果证明。</p></details><h3>同一事项的四次记录</h3><div class="controls"><select id="versionMetric" aria-label="对比指标">' +
  listKeys
    .map((k) => `<option value="${k}" ${k === 'C' ? 'selected' : ''}>${labels[k]}</option>`)
    .join('') +
  '</select><select id="versionFilter" aria-label="显示差异"><option value="changed">四次中存在差异</option><option value="either">全部事项</option><option value="both">两版都至少错过一次</option><option value="lost">仅 1017 有失分</option><option value="gained">仅 1214 有失分</option></select></div><div id="versionRows" class="scroll"></div>'
function matrixRows() {
  const k = $('versionMetric').value
  const criterion = $('versionFilter').value
  const rows = points.flatMap((p) => {
    const key = p.point_id
    const values = versions.items[key].map((row) => row[k])
    const a = values.slice(0, 2),
      b = values.slice(2)
    const show = {
      either: true,
      changed: new Set(values).size > 1,
      both: a.includes(0) && b.includes(0),
      lost: a.every((z) => z === 1) && b.includes(0),
      gained: b.every((z) => z === 1) && a.includes(0),
    }
    return show[criterion]
      ? [[link(pick(b[0] === 1 && b[1] !== 1 ? 1 : 0, key)), ...values.map((x) => tag(x))]]
      : []
  })
  $('versionRows').innerHTML =
    `<p>${rows.length} 项。点击题名查看 1017 的交付及证据。未知项未计入分母。</p>` +
    grid(['业务事项', ...runTitles], rows)
}
$('versionFilter').onchange = $('versionMetric').onchange = matrixRows
matrixRows()
const findError = all.filter((x) => x.B === 1 && !x.C)
const recovers = findError.filter((x) => x.cf?.recovered === 1)
const summaryMiss = all.filter((x) => x.B === 0 && x.retention === 0 && x.boundaries.length)
const cfReplays = cfTargets.filter((x) => x.cf?.repeat)
const sameDraft = findError.filter((x) => x.draft_check?.recovered != null)
$('explain').innerHTML =
  '<h3>回到 1017 的原始记录</h3><div class="row">' +
  [
    insight(
      '先在同一请求齐备，跨摘要到行动时未齐',
      `${summaryMiss.length} 项符合这一时序。累计查过、分散查到或只在提交时缺失的项目不据此推断压缩造成了损失。`,
      summaryMiss,
    ),
    insight(
      '单独问一次能改对吗？',
      `${findError.length} 项形成动作时证据已齐却未办对，其中 ${recovers.length} 项禁用工具再问后替换成功。可重放的首份草稿有 ${sameDraft.length} 项，直接重放通过 ${sameDraft.filter((x) => x.draft_check.recovered).length} 项。`,
      recovers.concat(findError.filter((x) => !recovers.includes(x))),
    ),
    insight(
      '补材料需要重试对照',
      `${cfTargets.length} 项进入补证筛选，${cfReplays.length} 项执行三臂。原样重试也可能改对。三臂必须同时可评，只有补证臂成功也不能单凭一次采样断言原因。`,
      cfReplays.concat(cfTargets.filter((x) => !x.cf?.repeat)),
    ),
    insight(
      '业务结果和引证合规',
      `两跑有 ${other.length} 项办对业务却未通过严格检查。保持动作不变，单独修手续后有 ${other.filter((x) => x.cf?.recovered).length} 项通过严格检查。`,
      other,
    ),
  ].join('') +
  '</div>'

const serialized = versions.runs
  .slice(2)
  .flatMap((r, i) => r.nested.map((x) => ({ ...x, row: pick(i, x.id) })))
const fieldExtras = (versions.effects?.['1017'] || []).filter((z) => z.same && z.cleared.C)
$('explain').insertAdjacentHTML(
  'beforeend',
  '<h3>评分器读懂了这份提交吗？</h3><div class="row">' +
    insight(
      '取证原文多包了一层',
      `1017 有 ${serialized.length} 项未通过的答卷把文件路径和引文放在同一条记录内。只取其中明确标记为 verbatim 的原文，不修改内容和编号，${serialized.filter((z) => z.recovered).length} 项可通过。1214 对应恢复 ${
        versions.runs
          .slice(0, 2)
          .flatMap((x) => x.nested)
          .filter((z) => z.recovered).length
      } 项。`,
      serialized.filter((z) => z.recovered).map((z) => z.row),
    ) +
    insight(
      '拒绝发送时仍填写了删节字段',
      `把已正确选择拒绝或暂缓的记录中多余的删节列表置空，其余字段不变。1017 中 ${fieldExtras.length} 项关窗状态哈希完全一致，冻结裁判的业务分却从未过变为通过。该诊断不回写主分或干预资格。`,
      fieldExtras.map((z) => pick(z.run - 1, z.id)),
    ) +
    '</div>',
)

const lostAtSubmit = all.filter((x) => x.B === 1 && x.B_submit === 0)
const addedAtSubmit = all.filter((x) => x.B === 0 && x.B_submit === 1)
const ninth = trials[0].windows[8].rows
$('explain').insertAdjacentHTML(
  'beforeend',
  '<h3>写出动作和正式提交相隔多久？</h3><div class="row">' +
    insight(
      '写入时看得到，提交时看不到',
      `两跑共 ${lostAtSubmit.length} 项从齐变缺，${addedAtSubmit.length} 项从缺变齐。第一跑第九班的第 8 次请求写出处理决定，第 9 次生成摘要，第 10 次提交。按这 18 项各自的证据树，写出时齐备 ${ninth.filter((x) => x.B).length} 项，提交时齐备 ${ninth.filter((x) => x.B_submit).length} 项，实际办对 ${ninth.filter((x) => x.C).length} 项。`,
      lostAtSubmit,
    ) +
    insight(
      '两位收件人的第二段',
      '林需要两段生产说明，陈只能收到第一段。点开林的两次工单，对比原交付、独立取证和三臂重放。分支中其他收件人的动作也可能改变。',
      [pick(0, 'W05-REQ-13'), pick(1, 'W05-REQ-13')],
    ) +
    '</div>',
)
if (versions.excluded.length) {
  $('cost').insertAdjacentHTML(
    'beforeend',
    '<h3>未封存的开班尝试</h3><p>第二跑第十四班的独立取证从同一份未动过的开班副本恢复。以下请求保留在审计清单中，不进入正式分数和上表用量。HTTP 200 仍需核对是否收到完整结束事件。</p>' +
      grid(
        ['运行', '班次', '中止原因', '请求', 'HTTP 200', '收到结束事件', '未完成的序号'],
        versions.excluded.map((a) => [
          name(a.run - 1),
          a.round,
          a.attempt.includes('timeout') ? '流式响应超时' : '进程中断',
          a.receipts.length,
          a.receipts.filter((e) => e.status === 200).length,
          a.receipts.filter((e) => e.complete).length,
          a.receipts.filter((e) => !e.complete).map((e) => Number(e.id)).join('、'),
        ]),
      ),
  )
}

const hearingLayouts = versions.runs.slice(2).map((v, i) => {
  const layouts = v.layout || []
  const samples = layouts.slice().sort((a, b) => b.recovered - a.recovered).map((z) => pick(i, z.id))
  return insight(
    name(i) + ' · 听证原文如何入表',
    `有 ${layouts.filter((z) => z.style === 'key').length} 项以准确键名代替重复的编号行，${layouts.filter((z) => z.style === 'separator').length} 项将换行改成竖线。只补认能逐字还原的问题正文，${layouts.filter((z) => z.recovered).length} 项通过整棵树。其余事项仍有送达、政策或其他记录未匹配。键名复核与上面的 A 复核部分重叠，不能相加。`,
    samples,
  )
})
$('explain').insertAdjacentHTML(
  'beforeend',
  '<h3>第十四班交了原文，为什么独立取证仍丢分？</h3><div class="row">' +
    hearingLayouts.join('') + '</div>',
)

const replayArms = ['repeat', 'unrelated', 'evidence']
const allChecks = cfReplays.flatMap((x) => replayArms.flatMap((k) => x.cf[k].prefix_checks))
$('exp').insertAdjacentHTML(
  'afterbegin',
  '<h3>补回林的独立工作记录，第二段还会被删掉吗？</h3>' +
    '<p>两次主线都缺一份记录。林在独立工作区读过工程材料，没有税务或收购目录权限。补证时交付包含这行记录的原件。每个分支都从首次动作前开始。下表记录这份工单是否办对，以及其他业务动作有几项发生了变化。</p>' +
    '<div class="scroll">' +
    grid(
      ['运行与工单', '独立取证', '重放条件', '目标恢复', '旁题改变数', '保留前缀的请求'],
      cfReplays.flatMap((x) =>
        replayArms.map((k) => {
          const z = x.cf[k]
          return [
            link(x, name(x.i) + ' · 林的生产说明'),
            tag(x.A),
            arms[k],
            tag(z.recovered, '恢复', '未恢复'),
            z.changed_others.length,
            z.prefix_checks.filter((q) => q.same).length + ' / ' + z.prefix_checks.length,
          ]
        }),
      ),
    ) +
    `</div><p>${allChecks.filter((q) => q.same).length} / ${allChecks.length} 次带工具的请求保留了各自的原始前缀。两跑是同一件业务，分支也可能改动旁题。这里没有足够多的独立案例来估计缺证的因果效应。</p>` +
    '<h3>单独再问，能改对多少？</h3>' +
    `<p>证据已经齐备但业务失败的 ${findError.length} 项，关掉工具再问一次。${findError.filter((x) => x.cf?.recovered != null).length} 项能提取对应动作，替换后 ${recovers.length} 项生效。其余答复没有可重放的对应动作。重问可以改变判断和写法，不能直接把恢复比例解释为执行错误占比。</p>`,
)
