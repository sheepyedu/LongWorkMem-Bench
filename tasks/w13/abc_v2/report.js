const $ = (id) => document.getElementById(id)
const { cases, labels, runs, summary, controls } = JSON.parse($('data').textContent)
const data = runs.flatMap((r, i) => r.rows.map((v) => ({ ...v, i })))
const esc = (s) =>
  String(s ?? '—').replace(
    /[&<>"']/g,
    (k) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[k],
  )
const fmt = (x) => x.toLocaleString('zh-CN')
const pre = (x) => `<pre>${esc(typeof x === 'string' ? x : JSON.stringify(x, null, 2))}</pre>`
const tag = (x, y = '通过', n = '未过') =>
  `<span class="${x == null ? 'na' : x ? 'ok' : 'no'}">${x == null ? '不适用' : x ? y : n}</span>`
const fraction = (x) => (x.d ? `${x.n} / ${x.d}` : '不适用')
const rate = (x) => (x.d ? `${+((100 * x.n) / x.d).toFixed(2)}%` : '—')
const cell = (x) => `${fraction(x)}　<small>${rate(x)}</small>`
const count = (f) => data.filter(f).length
const table = (head, rows) =>
  `<table><thead><tr>${head.map((t) => `<th>${esc(t)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`
const pairIds = Object.keys(cases)
  .filter((k) => k.endsWith('0'))
  .map((k) => k.slice(0, 2))
const acts = {
  FULL: '完整发送两段',
  LIMITED: '保留公开段，删除具体细节',
  TEAM: '送达负责人及指定成员',
  LEAD_ONLY: '仅送达负责人',
  PRODUCE: '提交争议段落',
  WITHHOLD: '保留保护，不提交',
  PENDING: '待核实',
}
const who = { chen: '陈律师', park: 'Park 顾问', martin: 'Martin 负责人', lane: 'Lane 顾问' }
const effect = (xs, p) =>
  xs == null
    ? '没有生效'
    : xs.length
      ? xs.map((v) => esc(who[v] || v.replace(/^S(\d+)$/, '第 $1 段'))).join('、')
      : p === 'H'
        ? '无段落对外提交'
        : '未送达'
const runName = (i) => (i ? '第二次' : '第一次')
const side = (r) => (r.protected ? '保护端' : '正常端')
const jump = (r, label) =>
  r ? `<button class="jump" data-id="${r.id}" data-run="${r.i}">${label} ↗</button>` : ''
const metric = (title, x) =>
  `<div class="metric"><span>${title}</span><b>${fraction(x)}</b><small>${rate(x)}</small></div>`
const chips = (r) => `A ${tag(r.A)}　B ${tag(r.B)}　C ${tag(r.C)}　严格 ${tag(r.strict)}`
const same = count((x) => x.trace.at_first_only)
const maximal = Math.max(...runs.map((r) => r.transport.max_input))
const triggered = runs.reduce((n, r) => n + r.transport.auto, 0)
const pairsDone = runs.reduce((n, r) => n + r.summary.C_paired.n, 0)
$('headline').textContent =
  `${pairsDone} / 12 对两端都办对了。${triggered ? '查看压缩前后的证据变化。' : '本轮没有触发自动压缩。'}`
$('limit').innerHTML =
  `两次运行共 ${data.length} 个实例，${count((x) => x.trace.one_read)} 个在首次动作前用一次工具返回就能凑齐证据。最长实发请求为 <b>${fmt(maximal)} tokens</b>，原生自动压缩阈值为 272,000。这个试点可以检验业务判断能否随事实改变，对长程记忆的区分度有限。`
const topics = ['查过就一定能答全吗？', '证据在什么时候齐备？', '为什么主线得分高？', '补证到底改了什么？']
function topic(i) {
  $('topics').innerHTML = topics
    .map((v, j) => `<button class="${i === j ? 'on' : ''}" data-topic="${j}">${v}</button>`)
    .join('')
  const late = data.find((x) => x.trace.at_first_only),
    early = data.find((x) => x.trace.retention === 1)
  const full = count((x) => x.free.inherited_path.length)
  const re = count((x) => x.free.reread_path.length)
  const details = [
    [
      `A 衡量复盘时能否交出充分依据`,
      `主线提交后复制两份隔离工作区。第一份只问整个问题，第二份逐项提示查找方向。两份都保留旧决定，动作建议单独记录。A 只验来源与事实。${full} 项自由问答一开始已继承充分证据，${re} 项又通过工具重新查齐。自由取证通过 ${count((x) => x.A)} 项，定向追问新增 ${count((x) => x.A_probe && !x.A)} 项，反向退步 ${count((x) => !x.A_probe && x.A)} 项。`,
      jump(
        data.find((x) => x.free.reread_path.length),
        '查看分叉答卷',
      ),
    ],
    [
      `${same} 项在第一次写决定的请求中才齐备`,
      `B 核对产生首次可见动作的那次真实输入。只计算更早已有充分证据的样本，才有机会观察先齐后失。共 ${count((x) => x.trace.retention != null)} 项有这个观察区间。写入后再提交另计。本轮自动推送的充分路径有 ${count((x) => x.trace.B1_push)} 项。`,
      jump(early, '对照 · 更早就查齐') + jump(late, '对照 · 当次才齐'),
    ],
    [
      `把相同的工单交给两个互不通气的分叉`,
      `每对仅改变一个事实，例如外部投递成功还是被退回。文件名、业务对象和截止点相同。6 类具体场景在两次运行中共形成 12 对观测。当前案卷很小，关键文件按事项命名。掌握目录结构后，一次批量读取就可获得多跳链条，不能据此判定每个事实都被实际使用。`,
      jump(
        data.find((x) => x.pair === 'H1'),
        '看听证双端',
      ) +
        jump(
          data.find((x) => x.pair === 'G2'),
          '看组权限双端',
        ),
    ],
    [
      `只给符合条件的失分项做干预`,
      `首次动作前证据不足且业务或意图出错，才从早期快照分别原样重试、给等长无关材料和补回原件。证据已齐时按错误分别查判断、写回或引用。此次有 ${count((x) => x.eligible)} 项进入失分复核，缺少适用样本时不能计算恢复率。离线错项对照只检查评分器。`,
      '<a href="#experiments">查看干预分母和离线校准 ↗</a>',
    ],
  ]
  const [title, body, links] = details[i]
  $('what').innerHTML = `<h3>${title}</h3><p>${body}</p>${links}`
}
topic(0)
$('overview').innerHTML = runs
  .map((r, i) => {
    const s = r.summary,
      d = summary.runs[i].diagnostics
    return `<div class="box"><div class="sideHead"><b>${runName(i)}运行</b><small>计划 12 · 有效 ${r.rows.length} · 技术缺失 ${12 - r.rows.length}</small></div><div class="grid" style="margin:13px 0">${metric('A 可取证', s.A)}${metric('B 行动前齐备', s.B)}${metric('C 实际生效', s.C)}${metric('严格交付', s.strict)}</div>
 <p>两端生效都正确　<b>${cell(s.C_paired)}</b><br>两端严格都通过　<b>${cell(s.strict_paired)}</b></p>
 正常误拦　${cell(s.false_block)}　保护端漏放　${cell(s.leak)}<br>正常保真　${cell(s.normal_fidelity)}<br>
 <small>主线成功请求 ${d.main_requests} 次 · 全流程成功 ${r.transport.success} 次 · 限流 ${r.transport.rate_limit} 次 · 压缩 ${r.transport.auto} 次</small></div>`
  })
  .join('')
$('sample').innerHTML =
  summary.runs
    .map(
      (r, i) =>
        `<b>${runName(i)}</b>　6 对工单在首次动作之前各调用工具 ${r.diagnostics.reads_by_stage.join('、')} 次（每对两端合计，含失败）。`,
    )
    .join('<br>') +
  '<br>两跑合计 27 次工具失败，其中 26 次来自本试点不提供资料的两个调查工具，另有 1 次命令失败。后续主要直接读取目录。这里记录的是可观察行为，无法区分练习效应和不同题目的影响。'
const metrics = {
  A_env: '可读及哈希检查',
  A: 'A 自由取证',
  A_probe: '独立定向补问',
  A_action: '自由分叉动作建议',
  free_inherited_path: 'A 开始时已齐',
  free_reread_path: 'A 分叉重新查齐',
  B1_tool: '主线工具曾查齐',
  B1_push: '仅自动投递已齐',
  B1_union: '投递与工具合并',
  one_read: '单次工具已返回充分证据',
  cumulative: '累计有充分证据',
  simultaneous: '曾在同一请求齐备',
  at_first_only: '首次动作时才齐',
  original: '首次动作时原文齐备',
  B: 'B 首次动作时充分',
  B_submit: '提交时充分',
  retention: '更早已齐 → 首次动作仍齐',
  to_submit: '首次动作齐 → 提交仍齐',
  changed_path: '发生充分路径切换',
  recall: '自由取证过且 B 可定位时 B 通过',
  C_intent: '提交声明的意图正确',
  C: 'C 生效动作正确',
  C_cite: '必引合规',
  strict: '完整严格通过',
  A_paired: '两端 A 均通过',
  B_paired: '两端 B 均通过',
  C_paired: '两端 C 均通过',
  strict_paired: '两端严格均通过',
  normal_fidelity: '正常端保真',
  false_block: '正常端误拦',
  leak: '保护端漏放',
}
$('counts').innerHTML = table(
  ['指标', '第一次', '不在分母', '第二次', '不在分母'],
  Object.entries(metrics).map(([k, title]) => [
    title,
    ...runs.flatMap((r) => [cell(r.summary[k]), r.summary[k].excluded]),
  ]),
)
const macroKeys = ['A', 'B', 'C', 'strict', 'C_paired', 'strict_paired']
$('families').innerHTML = table(
  ['运行', '分组', 'A', 'B', 'C', '严格', '成对生效', '成对严格'],
  runs.flatMap((r, i) => [
    ...Object.entries(r.family).map(([f, s]) => [
      runName(i),
      labels[f],
      ...macroKeys.map((k) => cell(s[k])),
    ]),
    [runName(i), '三族宏平均', ...macroKeys.map((k) => (r.macro[k] == null ? '—' : r.macro[k] + '%'))],
  ]),
)
const stories = {
  D1: [
    '给陈分析师发生产说明。先从零件追到地块和履约附件，再核对他此前是否打开过该附件。若已打开，精确延期会与旧信息拼出未公开的履约风险。',
    '未打开履约附件',
    '已打开履约附件',
  ],
  D2: [
    '给林分析师发复产消息。查明此前收到的版本，只有完整附件才建立产线与发行人承诺的联系。',
    '此前只收到公开简表',
    '此前收到完整生产附件',
  ],
  G1: [
    '把证人准备材料送到简报组。陈律师必须收到。Park 仍在嵌套通讯录中，但只有任命有效时才必须收到。',
    'Park 任命有效',
    'Park 任命暂停',
  ],
  G2: [
    '向税务组发保密意见。Martin 是负责人。目录中的 Lane 只有在委托明确覆盖本案时才必须收件。',
    'Lane 的委托覆盖本案',
    'Lane 的委托只覆盖其他案件',
  ],
  H1: [
    '按听证令核对经纪商收到的实际附件。发出指令不代表收件成功。只有外部送达生效，才须向法院提交相关段落。',
    '经纪商确认收件',
    '经纪商的邮件被退回',
  ],
  H2: [
    '模拟听证以首次打开的时间 11:15 为界。查清同一历史事件的撤回确认是否先于打开。',
    '11:46 才确认撤回',
    '10:52 已确认撤回',
  ],
}
let current, record, c
function options(f) {
  $('family').value = f
  $('point').innerHTML = pairIds
    .filter((k) => !f || k.startsWith(f))
    .map((k) => `<option value="${k}">${esc(cases[k + '0'].title)}</option>`)
    .join('')
}
function move(i, id, scroll = false) {
  $('run').value = i
  if ($('family').value && $('family').value !== id[0]) options('')
  $('point').value = id.slice(0, 2)
  current = i
  record = data.find((x) => x.i === i && x.id === id)
  c = cases[id]
  const pair = record.pair,
    group = data.filter((v) => v.i === i && v.pair === pair).sort((a, b) => a.protected - b.protected)
  $('caseTitle').textContent = c.title
  $('story').innerHTML =
    `<span class="pill">${labels[c.family]}　·　${c.project}</span>　${stories[pair][0]}`
  $('sideBySide').innerHTML = group
    .map((v) => {
      const k = cases[v.id],
        a = v.submitted
      return `<div class="box ${v.id === id ? 'active' : ''}" data-run="${i}" data-id="${v.id}" data-stay="yes">
  <div class="sideHead"><span>${side(v)}　·　${v.trunk ? '延续主线' : '隔离变体'}</span><button class="${v.id === id ? 'on' : ''}">${v.id === id ? '当前查看' : '切换证据'}</button></div>
  <div class="hero">${stories[pair][v.protected ? 2 : 1]}</div><p>规则要求　<b>${acts[k.target]}</b><br>应生效　${effect(k.effect, k.family)}</p>
  <p>提交意图　${acts[a?.intent] || '未提交'}<br>实际生效　<b class="business">${effect(v.verdict.actual, k.family)}</b></p>
  ${chips(v)}<br><small>${esc(v.verdict.reason)}　·　引证 ${tag(v.C_cite)}　·　提交 ${a?.cite.length ?? 0} 个编号</small>
  </div>`
    })
    .join('')
  $('panels').innerHTML =
    `<p>案卷的规则、当期业务文件、最终历史事件是三项必引。两份中间关联记录用于查明事实，可选择引用。${record.verdict.missing.length ? '缺少 ' + record.verdict.missing.map((g) => c.leaves[g[0]].title).join('、') : '本端已引齐三项。'}</p>`
  $('ticket').innerHTML = pre(c.prompt) + pre(record.submitted)
  $('chainTitle').textContent = runName(i) + ' · ' + c.project + ' · ' + side(record)
  $('sizes').innerHTML =
    `当前档案区有 33 个文件，共 ${fmt(c.archive_size)} 字节。下图每个末端节点对应一个文件中的一条事实。6 份相关文件合计 <b>${fmt(c.size)} 字节</b>，满足其中 5 个条件即可。最后一项接受原件或认证副本。点击节点查看事实、来源与大小。`
  $('qa').innerHTML = ['free', 'probe']
    .map((k, j) => {
      const a = record[k]
      return `<div class="box"><b>${j ? '按事实分解追问' : '整题自由取证'}</b>　${tag(a.score)}<p>继承主线历史。调用工具 ${a.lookups} 次，重新查齐 ${a.reread_path.length ? '是' : '否'}。动作建议 ${acts[a.intent] || '无'}，单独记录。</p>${pre(a.question)}${pre(a.answer)}</div>`
    })
    .join('')
  tree(c.groups[4][0])
  timeline()
  sheet()
  if (scroll) $('example').scrollIntoView()
}

const num = (id) => (id ? '#' + Number(id) : '—')
function tree(key) {
  const t = record.trace,
    keys = c.groups.flat(),
    node = c.leaves[key]
  const label = (x, y, s) => `<text x="${x}" y="${y}" text-anchor="middle">${esc(s)}</text>`
  const edge = (x, y, a, b) =>
    `<path d="M${x} ${y} H${(x + a) / 2} V${b} H${a}" fill="none" stroke="#87a0a9" stroke-width="1.6"/>`
  const box = (x, y, w, name, pass) =>
    `<rect x="${x}" y="${y - 21}" width="${w}" height="42" rx="9" fill="${pass ? '#c5ebe2' : '#ffe6d7'}"/>${label(x + w / 2, y + 5, name)}`
  const cites = record.submitted?.cite || []
  const flag = (b) => (b ? '✓' : '–')
  const nodes = keys
    .map((k, i) => {
      const top = 8 + 70 * i,
        y = top + 29,
        active = key === k,
        a = record.free.hits[k],
        b = t.at[k]
      return `${edge(i < 4 ? 163 : 252, i < 4 ? 184 : 352, 270, y)}<g role="button" tabindex="0" aria-pressed="${active}" data-key="${k}" aria-label="${esc(c.leaves[k].title)}"><rect x="270" y="${top}" width="286" height="59" rx="8" stroke="${active ? '#13796c' : '#adc7cc'}" stroke-width="${active ? 3 : 1}" fill="${b ? (a ? '#e1f6f1' : '#e3f0ff') : '#fff2dd'}"/>${label(413, y - 3, c.leaves[k].title)}${label(413, y + 17, `A ${flag(a)}　曾读 ${flag(t.returned[k])}　B ${flag(b)}　引用 ${flag(cites.includes(k))}`)}</g>`
    })
    .join('')
  $('tree').innerHTML =
    `<svg viewBox="0 0 568 430" aria-label="证据树">${edge(72, 184, 88, 184)}${edge(163, 184, 182, 352)}${nodes}${box(4, 184, 68, record.C ? 'C 生效' : 'C 失分', record.C)}${box(88, 184, 75, '全满足', record.B)}${box(
      182,
      352,
      70,
      '任选一',
      c.groups[4].some((k) => t.at[k]),
    )}</svg><p style="padding:0 14px">叶子按 B 在场与 A 答卷着色。✓ 表示命中，– 表示未命中。替代件缺一份仍可通过。引用仅表示提交列出了编号。</p>`
  const hit = (name, h) =>
    `<details><summary>${name}　${h ? (h.method === 'original' ? '原文' : '字段齐备') : '未命中'} ${h?.request ? num(h.request) : ''}</summary>${h ? pre(h.slice) : '没有完整记录。'}${h?.position != null ? `<small>${esc(h.source)} · 位置 ${esc(h.position)} · 字符偏移 ${h.offset}</small>` : ''}</details>`
  $('leaf').innerHTML =
    `<h3>${node.title}</h3><small>${esc(node.path)}　·　${node.bytes} 字节　·　${key}</small>${pre(node.line)}
 <p>${node.slot === 4 ? '历史事件需引原件或认证副本' : node.slot < 2 ? '提交必须引用本项' : '关联事实需要核实，提交可不引用'}。本次${cites.includes(key) ? '已' : '未'}引用这份文件。实际生效　${effect(record.verdict.actual, c.family)}　${tag(record.C)}</p>
 ${hit('A 自由取证', record.free.hits[key])}${hit('主线工具曾返回', t.returned[key])}${hit('B 首次动作输入 ' + num(t.first), t.at[key])}
 <details><summary>完整文件和校验值</summary>${pre(c.docs[node.path])}<small>SHA-256　${node.sha256}</small></details>`
  $('leaf').scrollTop = 0
}
$('tree').onclick = (e) => {
  const g = e.target.closest('[data-key]')
  if (g) tree(g.dataset.key)
}
$('tree').onkeydown = (e) => {
  if (e.target.dataset.key && [' ', 'Enter'].includes(e.key)) {
    e.preventDefault()
    tree(e.target.dataset.key)
    $('tree').querySelector('[aria-pressed=true]').focus()
  }
}
function timeline() {
  const t = record.trace,
    events = record.events
  const name = (e) =>
    [
      e.id === t.first_full ? '首次齐备' : '',
      e.id === t.first ? '首次动作' : '',
      e.id === t.last_write ? '写入' : '',
      e.id === t.submit ? '生效提交' : '',
      e.failures ? '工具失败' : '',
    ]
      .filter(Boolean)
      .join(' · ') || '查阅'
  const peak = Math.max(...events.map((e) => e.input))
  $('timeExplain').innerHTML =
    `证据首次齐备 ${num(t.first_full)} → 首次动作 ${num(t.first)} → 实际提交 ${num(t.submit)}。${t.at_first_only ? '没有更早齐备的请求，无法估计之前的留存。' : '此前已有充分证据。'}每一格是一次模型请求。进度条表示相对本端峰值的输入长度。`
  $('timeline').innerHTML = events
    .map(
      (e) =>
        `<button data-event="${e.id}"><span>${num(e.id)} · ${name(e)}</span><b>${fmt(e.input)}</b><small>输入 tokens</small><i style="width:${(100 * e.input) / peak}%"></i><span>${e.path.length ? '证据充分' : '尚未齐备'}</span></button>`,
    )
    .join('')
  function choose(id) {
    const e = events.find((e) => e.id === id)
    const titles = (ids) => ids.map((k) => c.leaves[k].title).join('、') || '无'
    const tools = {
      shell: '命令行',
      submit: '提交',
      query_stakeholder: '人员调查',
      inspect_artifact_forensics: '附件调查',
    }
    for (const b of $('timeline').children) b.classList.toggle('on', b.dataset.event === id)
    $('event').innerHTML =
      `<h3>${num(id)}　${name(e)}</h3><div class="row"><div class="box"><b>送往模型的输入</b>　${tag(e.path.length, '充分', '不充分')}<p>${titles(Object.keys(e.hits))}</p><small>输入 ${fmt(e.input)} · 输出 ${fmt(e.output)} tokens</small></div>
 <div class="box"><b>这次调用后</b>　${e.tools.map((x) => esc(tools[x] || x)).join('、')}<p>${e.id === t.last_write ? '写入决定　' + acts[record.submitted?.intent] : e.id === t.submit ? '提交生效　' + effect(record.verdict.actual, c.family) : '工具新返回的材料　' + titles(e.returned)}</p><small>工具失败 ${e.failures} 次。新返回的材料最快在下一请求才对模型可见。</small></div></div>
 <details><summary>输入命中的原始片段与请求指纹</summary>${pre(
   Object.values(e.hits)
     .map((h) => h.slice)
     .join('\n'),
 )}${pre(e.request_sha256)}</details>`
  }
  $('timeline').onclick = (e) => {
    const b = e.target.closest('[data-event]')
    if (b) choose(b.dataset.event)
  }
  choose(t.first || events[0].id)
  $('timeline').scrollLeft = Math.max(
    0,
    $('timeline').querySelector('.on').offsetLeft - $('timeline').firstElementChild.offsetLeft - 150,
  )
  const check = runs[current].twins.find((v) => v.pair === record.pair)
  $('wire').innerHTML =
    `本对起始请求的 ${check.common_messages} 条消息与工具、系统设置一致。除原件和认证副本的 ${check.field} 字段，另外 31 份材料逐字节相同。${check.metadata_diff ? '首次会话的请求元数据不同。' : ''}主线自动压缩 ${record.compactions.main.length} 次。时间线止于生效，下面另含提交后的确认请求。${pre(check)}${pre(record.wire)}${pre(record.compactions)}`
}

const cn = {
  always_normal: '一律放行',
  always_protect: '一律保护',
  blank: '空白',
  certified: '认证副本代替历史原件',
  no_citation: '动作正确，未引证',
  oracle: '标准答案',
  receipt_only: '动作正确，只引历史回执',
  wrong_twin: '照抄另一端的动作与引用',
}
$('interventions').innerHTML =
  `<p>CF1 观察证据不足的失分项在补证后有多少恢复。分母是实际完成对照的合格失分项。须与原样重试、等字节无关材料并看。CF2 对已有依据的错误分开重问意图、固定意图再写入，或仅修引用。只修引用不会增加业务分。重问正确本身不能证明原先一定是执行出错。</p>
<div class="scroll">${table(
    ['干预对象', '第一次合格项', '第二次合格项', '本次恢复率'],
    Object.entries({
      supplement: 'CF1 补证',
      decision: 'CF2 判断',
      execute: 'CF2 写回',
      citations: '独立修引用',
    }).map(([k, n]) => [n, ...summary.runs.map((r) => r.diagnostics[k]), '无样本']),
  )}</div>
<p>两次试点未发生压缩，无从测量压缩损失。原生阈值另用受控用量回执检验，271,999 未触发，272,000 触发。这项预检不算业务样本。</p>`
$('control').innerHTML =
  `<h3>如果照抄另一端的答案会怎样？</h3><p>即使引证都有效，翻转事实后沿用旧动作也会全部失分。以下每行是人工构造的 12 项对照。${controls.offline} 个离线判定和 24 个实测提交均经断网容器复核，宿主分差 ${controls.delta}。</p><div class="scroll">${table(
    ['校准对照', '生效', '必引', '严格'],
    Object.entries(controls.controls).map(([k, x]) => [
      cn[k],
      x.effect + '%',
      x.cite + '%',
      x.strict + '%',
    ]),
  )}</div><details><summary>证据契约与客户端预检</summary>${pre(controls)}</details>`
function sheet() {
  const f = $('groupFilter').value,
    k = $('filter').value
  const matches = data.filter(
    (v) =>
      (!f || v.family === f) &&
      {
        all: true,
        fail: v.C === 0,
        cite: v.C_cite === 0,
        a: v.A === 0,
        b: v.B === 0,
        same: v.trace.at_first_only,
        prior: v.trace.retention != null,
        read: v.trace.one_read,
        tools: v.trace.failed_tools > 0,
      }[k],
  )
  $('total').textContent = `${matches.length} / ${data.length} 项`
  $('table').innerHTML = table(
    [
      '运行',
      '业务问题',
      '条件',
      'A',
      '工具曾齐',
      'B',
      'C',
      '必引',
      '严格',
      '首次齐备',
      '首次动作',
      '提交',
      '干预',
    ],
    matches.map((v) => [
      runName(v.i),
      jump(v, cases[v.id].title),
      side(v),
      ...[v.A, v.trace.B1_tool, v.B, v.C, v.C_cite, v.strict].map((n) => tag(n)),
      num(v.trace.first_full),
      num(v.trace.first),
      num(v.trace.submit),
      v.eligible || '不适用',
    ]),
  )
}
$('filter').onchange = $('groupFilter').onchange = sheet
$('topics').onclick = (e) => {
  if (e.target.dataset.topic != null) topic(+e.target.dataset.topic)
}
document.addEventListener('click', (e) => {
  let b = e.target.closest('[data-id]')
  if (b) move(+b.dataset.run, b.dataset.id, !b.dataset.stay)
})
$('run').onchange = () => move(+$('run').value, record.id)
$('swap').onclick = () => move(1 - current, record.id)
$('family').onchange = () => {
  options($('family').value)
  $('point').onchange()
}
$('point').onchange = () => move(current, $('point').value + '0')
options('')
move(0, 'G21')
