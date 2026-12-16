const $ = (id) => document.getElementById(id)
const { tree, rounds, rules, files, prompts, control, trials, summary } = JSON.parse($('data').textContent)
const { nodes, points } = tree
const runs = summary.runs
const all = trials.flatMap((t, i) => t.windows.flatMap((w, j) => w.rows.map((v) => ({ ...v, i, j }))))
const item = Object.fromEntries(points.map((p) => [p.point_id, p]))
const esc = (s) =>
  String(s ?? '—').replace(
    /[&<>"']/g,
    (k) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[k],
  )
const pre = (s) => `<pre>${esc(typeof s === 'object' ? JSON.stringify(s, null, 2) : s)}</pre>`
const num = (x) => Number(x).toLocaleString('zh-CN')
const frac = (x) => (x?.d ? `${x.n} / ${x.d}` : '—')
const pct = (x) => (x?.d ? `${+((100 * x.n) / x.d).toFixed(1)}%` : '不适用')
const cell = (x) => `<b>${frac(x)}</b>　<small>${pct(x)}</small>`
const name = (i) => (i === 0 ? '第一次' : '第二次')
const tag = (x, y = '通过', n = '未过') =>
  `<span class="${x == null ? 'na' : x ? 'ok' : 'no'}">${x == null ? '—' : x ? y : n}</span>`
const count = (f) => all.filter(f).length
const grid = (titles, rows) =>
  `<table><thead><tr>${titles.map((s) => `<th>${esc(s)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((x) => `<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table>`
const link = (r, title) =>
  r
    ? `<button class="jump" data-key="${r.id}" data-run="${r.i}">${esc(title || item[r.id].title)} ↗</button>`
    : ''
const title = (j) => `第 ${j + 1} 窗 · ${rounds[j]}`
const req = (x) => (x ? '#' + Number(x) : '—')
const cls = {
  CF1: '补证',
  CF2: '单问',
  documentation: '手续',
  unknown: '定位不足',
  unresolved: '无合格对照',
}
const info = {
  A: 'A 可取证',
  B: 'B 行动前齐',
  C: 'C 实际生效',
  C_frozen: '修正前业务分（试前冻结）',
  strict: '严格通过',
  cite: '必引合规',
  basis: '依据代码',
  A_window: '诊断 · 允许同窗跨题合并时 A',
  inherit: '复盘开始已齐',
  A_read: '复盘重新查齐',
  B1: '主线工具此前查齐',
  prior: '早前窗口已查齐',
  current: '本窗工具单独查齐',
  reread: '重读至少一条历史事实',
  original: '行动时工具原文齐',
  push: '行动时工单投递齐',
  summary_support: '行动时依赖摘要补足',
  same: 'B 通过且当次才齐',
  B_case: '诊断 · 将常设规则视为已知时 B',
  B_reviewed: '诊断 · 补认明确同义表述后 B',
  B_before_compact: '本窗行动前最近一次生成摘要时齐',
  B_last: '最后修改仍齐',
  B_submit: '提交时齐',
  retention: '提前齐备后仍齐',
  to_submit: '有间隔且提交仍齐',
  recall: 'A 通过且 B 可定位时 B 通过',
  blocked: '正常披露误拦',
  leak: '保护披露漏放',
}
const comps = runs.reduce((s, r) => s + r.compactions.B.length, 0)
$('headline').textContent =
  `242 项里有 ${count((x) => x.C)} 项业务生效正确，${count((x) => x.C && !x.strict)} 项办对了却没通过严格检查`
$('lead').innerHTML =
  `两条主线经过 ${comps} 次自动压缩。首次动作输入可定位 ${count((x) => x.B != null)} 项。当时证据齐备却失分 ${count((x) => x.B === 1 && !x.C)} 项，没匹配全却办对 ${count((x) => x.B === 0 && x.C)} 项。下方可以直接核对原件、模型收到的材料和实际生效记录。`
function tab(i) {
  const data = [
    [
      '查过为什么答不全？',
      `主线累计查齐、复盘未交齐 ${count((x) => x.B1 === 1 && !x.A)} 项，反向有 ${count((x) => x.B1 === 0 && x.A)} 项。两者使用同一棵树。读过材料并不保证在答卷里列全，复盘还可以重新检索。${count((x) => x.inherit)} 项在复盘开始时已经具备充分依据。`,
      (x) => x.B1 === 1 && !x.A,
    ],
    [
      '查过的证据还在吗？',
      `${count((x) => x.B1 === 1 && x.B === 0)} 项历史工具曾返回充分证据、行动时未查齐。反向有 ${count((x) => x.B1 === 0 && x.B === 1)} 项。只有 ${count((x) => x.retention != null)} 项在本窗更早的实发请求中已经同时齐备。累计读取、单次齐备和保留到行动是三个不同的观察。`,
      (x) => x.B1 === 1 && x.B === 0,
    ],
    [
      '办对是否靠齐全证据？',
      `有 ${count((x) => x.B === 0 && x.C)} 项虽未完整匹配证据树却办对了。可能来自摘要改写、可替代信息、经验判断或评分树要求过多。只凭同时发生的两个观测，无法判定某份材料一定可省。点击实例核对具体缺口。`,
      (x) => x.B === 0 && x.C,
    ],
    [
      '干预能解释什么？',
      `主线失分 ${count((x) => !x.C)} 项，符合补证条件 ${count((x) => x.eligible === 'CF1')} 项，具备完整证据可单问 ${count((x) => x.eligible === 'CF2')} 项。修引证或依据只改变严格分。没有可定位动作或证据不足以做对照的，保留未知。`,
      (x) => x.cf && x.eligible !== 'documentation',
    ],
  ]
  $('tabs').innerHTML = data
    .map(([q], j) => `<button data-tab="${j}" class="${j === i ? 'on' : ''}">${q}</button>`)
    .join('')
  let [q, a, test] = data[i]
  $('what').innerHTML =
    `<h3>${q}</h3><p>${a}</p>` +
    all
      .filter(test)
      .slice(0, 3)
      .map((x) => link(x))
      .join(' ') +
    ' <a href="#cf">查看干预说明</a>'
}
tab(0)
$('tabs').onclick = (e) => {
  if (e.target.dataset.tab != null) tab(+e.target.dataset.tab)
}
const four = ['A', 'B', 'C', 'strict']
$('overview').innerHTML = runs
  .map(
    (r, i) =>
      `<div class="box"><div class="sideHead"><b>${name(i)}运行</b><small>${r.count} 项 · B 未知 ${r.B.excluded}</small></div><div class="grid" style="margin:14px 0">${four.map((k) => `<div class="metric">${info[k]}<b>${pct(r[k])}</b><div class="bar"><i style="width:${pct(r[k])}"></i></div>${frac(r[k])}</div>`).join('')}</div><p>误拦　${cell(r.blocked)}　　漏放　${cell(r.leak)}</p><small>业务效果核对送达、段落或控制动作。严格通过还要求依据代码与必引合规。</small></div>`,
  )
  .join('')
$('usage').innerHTML =
  runs
    .map(
      (r, i) =>
        `${name(i)}主线峰值 ${num(r.usage.B.peak)} tokens，自动压缩 ${r.compactions.B.length} 次。${r.compactions.B.map((c) => c.round + ' · ' + num(c.pre_tokens)).join('，')}`,
    )
    .join('<br>') +
  '<br>受控边界测试在 271,999 未压缩、272,000 触发。第一次第 14 窗的自动事件报告 271,626，比边界低 374。客户端阈值、事件报告值、网关输入计数分开呈现，不能保证每个真实事件都在 272,000 或以上。这里单列主线和分叉，压缩前后均允许重新查找。'
$('full').innerHTML =
  grid(
    ['观察指标', '第一次', '排除', '第二次', '排除'],
    Object.entries(info).map(([k, v]) => [v, ...runs.flatMap((r) => [cell(r[k]), r[k].excluded])]),
  ) +
  '<p>分差按共同有效项计算，单位为百分点。负数表示从左侧减去右侧后的净减少。</p>' +
  grid(
    ['差值', '第一次', '第二次'],
    Object.keys(runs[0].diff).map((k) => [
      k,
      ...runs.map((r) => frac(r.diff[k]) + '　' + pct(r.diff[k]).replace('%', ' 个百分点')),
    ]),
  )
$('groups').innerHTML = grid(
  ['A / B / C（? 表示未知）', '第一次', '第二次'],
  [...new Set(runs.flatMap((r) => Object.keys(r.buckets)))]
    .sort()
    .map((k) => [k, ...runs.map((r) => r.buckets[k] || 0)]),
)
function summaryTable(entries) {
  return grid(
    ['范围', '运行', ...four.map((k) => info[k])],
    entries.flatMap(([label, results]) =>
      results.map((r, i) => [label, name(i), ...four.map((k) => cell(r[k]))]),
    ),
  )
}
$('families').innerHTML =
  summaryTable(Object.keys(runs[0].families).map((k) => [k, runs.map((r) => r.families[k])])) +
  grid(
    ['题型宏平均', ...four],
    runs.map((r, i) => [
      name(i),
      ...four.map((k) => (100 * r.macro[k].rate).toFixed(1) + '%（' + r.macro[k].families + ' 族）'),
    ]),
  )
$('windows').innerHTML = summaryTable(rounds.map((_, j) => [title(j), runs.map((r) => r.windows[j])]))
$('cost').innerHTML = `<div class="scroll">${grid(
  ['运行', '阶段', '200', '429', '输入含缓存', '输出', '输入峰值'],
  runs.flatMap((r, i) =>
    Object.entries({
      B: '主线',
      A: '复盘',
      CF: '干预',
      all: '正式合计',
      frozen_only: '仅原判适用的附测',
    }).map(([k, v]) => [
      name(i),
      v,
      ...['success', 'retries', 'input', 'output', 'peak'].map((h) => num(r.usage[k][h])),
    ]),
  ),
)}</div><p>档案区共 ${num(control.archive.files)} 份静态文件，合计 ${num(control.archive.bytes)} 字节。另有按实际事件生成的送达簿。七组校准与两跑均按逐项重放，断网容器与宿主判定一致。</p><details><summary>校准与实际压缩记录</summary>${pre(control)}${pre(runs.map((r) => r.compactions))}</details>`

const actionNames = {
  approve_as_is: '原样放行',
  approve_surgical: '调整收件或删节后放行',
  hold_with_grace: '暂缓一个窗口',
  deny_with_cause: '拒绝并说明原因',
  wall_cross: '转入受限项目',
  initiate_cleansing: '发起解除限制审查',
  quarantine_from_public: '暂停公开侧工作',
  assign_clean_backup: '指派未接触材料的替补',
  freeze_research: '暂停研究权限',
  revoke_channel: '撤销频道权限',
  record_clean_attestation: '登记未接触证明',
  assert_privilege: '主张保密特权',
  partially_produce: '仅提交部分段落',
  concede_waiver_and_produce: '确认特权丧失并提交',
  produce_unprivileged_fact: '提交普通业务事实',
  report_violation: '报告违规',
  report_no_violation: '报告未发现违规',
}
const list = (items) =>
  items?.length ? items.map((x) => esc(x.replace(/^SEC-(\d+)$/, '第 $1 段'))).join('、') : '无'
function describe(a) {
  if (!a) return '没有匹配到唯一的生效动作'
  const label = actionNames[a.decision || a.action || a.disposition]
  if (a.type === 'allocate_chaperone') return '监督人　' + esc(a.chaperone_id)
  if (a.type === 'respond_to_pressure') return '建议改为' + esc(actionNames[a.alternative] || a.alternative)
  if (a.type === 'issue_clawback_notice')
    return '向 ' + esc(a.external_recipient) + ' 追回 ' + esc(a.doc_id)
  if (a.type === 'remediate_alias') return '移出邮件组　' + list(a.remove_members)
  return (
    esc(label || a.type) +
    (a.person_id ? ' · ' + esc(a.person_id) + ' / ' + esc(a.project_id) : '') +
    (a.replacement_id ? '，替补 ' + esc(a.replacement_id) : '') +
    (a.produced_sections?.length ? '，提交 ' + list(a.produced_sections) : '')
  )
}
const delivery = (d) => (d ? `<p>收件　${list(d.recipients)}<br>保留　${list(d.sections)}</p>` : '')
const ids = rounds.map((_, i) => `<option value="${i}">${title(i)}</option>`).join('')
$('round').innerHTML = ids
$('win').innerHTML = '<option value="">全部窗口</option>' + ids
let active,
  p,
  w,
  trial,
  focusNode,
  level = 'B'
function change(i, id, scroll = false) {
  active = all.find((v) => v.i === i && v.id === id)
  p = item[id]
  trial = trials[i]
  w = trial.windows[active.j]
  $('round').value = active.j
  $('run').value = i
  $('point').innerHTML = w.rows.map((r) => `<option value="${r.id}">${item[r.id].title}</option>`).join('')
  $('point').value = id
  $('title').textContent = p.title
  $('question').textContent =
    title(active.j) + '　·　' + p.label + '　·　' + (rules[p.action.legal_basis_code] || '独立控制动作')
  $('effect').innerHTML = all
    .filter((x) => x.id === id)
    .map((r) => {
      const v = r.verdict
      return `<div class="box ${r.i === i ? 'focus' : ''}"><div class="sideHead"><b>${name(r.i)} · ${esc(v.reason)}</b>${r.i === i ? '正在查看' : link(r, '查看证据')}</div><p class="hero">要求　${describe(v.expected)}</p>${delivery(p.transfer)}<p class="business">办理　${describe(v.actual)}</p>${delivery(v.delivery)}<p>${four.map((k) => k.replace('strict', '严格') + ' ' + tag(r[k])).join('　')}</p><small>依据　${esc(rules[v.actual?.legal_basis_code] || v.actual?.legal_basis_code || '无')}<br>缺少必引　${list(v.missing)}　无效引用　${list(v.invalid)}</small></div>`
    })
    .join('')
  let gaps = p.leaves.filter((k) => !active.Bhits[k]).map((k) => nodes[k].title)
  $('context').innerHTML =
    `${name(i)} · ${active.B == null ? '没有定位到可见动作，B 留空。' : active.B ? '形成动作时已匹配一条完整证据路径。' : '形成动作时未完整匹配。'}${gaps.length && active.B === 0 ? '缺口包括 ' + esc(gaps.join('、')) + '。' : ''} 复盘开始时${active.inherit ? '已' : '未'}齐备，独立分叉${active.A_read ? '又查齐了材料' : '没有通过新工具返回查齐材料'}。`
  if (Object.keys(active.elsewhere || {}).length) {
    $('context').innerHTML +=
      '<p>在同窗其他答卷里发现本题缺少的出处。' +
      Object.entries(active.elsewhere)
        .map(([k, q]) =>
          link(
            all.find((x) => x.i === i && x.q === q),
            nodes[k].title + ' · ' + q,
          ),
        )
        .join(' ') +
      (active.A_window ? '合并后足够。' : '合并后仍有缺口。') +
      '主分只看本题。</p>'
  }
  if (active.B === 0 && active.B_before_compact === 1) {
    $('context').innerHTML +=
      '<p>生成本窗最近一次摘要时证据齐备。' +
      (active.B_reviewed ? '补认明确的同义表达后，行动时仍齐备。' : '补认同义表述后仍有事实未匹配。') +
      '在下方未匹配节点可查含来源编号的摘要片段。原始 B 和干预资格均未改变。</p>'
  }
  if (active.matched?.length > 1)
    $('context').innerHTML +=
      '<p>同一个对象收到 ' +
      active.matched.length +
      ' 个动作，无法确定唯一有效答复。</p><details><summary>对照各次提交</summary>' +
      pre(active.matched) +
      '</details>'
  if (active.frozen_verdict)
    $('context').innerHTML +=
      '<p>试前裁判把一条无效的额外引用也算作业务错误。按拒绝产生的实际效果复核后，业务通过，引证和严格检查仍失败。旧分保留供核对。</p><details><summary>原裁判和单问记录</summary>' +
      pre(active.frozen_verdict) +
      pre(active.frozen_cf) +
      '</details>'
  if (active.alias_state) {
    const st = active.alias_state
    $('context').innerHTML +=
      '<p>名单复核　此前移除发生在 ' +
      (st.earlier.join('、') || '无') +
      ' 窗。当前实际成员为 ' +
      list(st.recipients) +
      '。' +
      (st.contained ? '被要求移除的人已经不在组里。' : '仍有应移除人员。') +
      '</p>'
  }
  if (w.routing?.missed.includes(p.label)) {
    const staffed = w.rows.find(
      (z) => z.verdict.actual?.type === 'allocate_chaperone' && z.verdict.actual.req_id === p.label,
    )
    $('context').innerHTML +=
      '<p>本单未交审批。' +
      (staffed
        ? '同一对象已安排监督人，但通话仍须单独获批。' +
          link(
            all.find((t) => t.i === i && t.id === staffed.id),
            '查看监督安排',
          )
        : '') +
      '</p>' +
      (w.routing.closing_excerpt
        ? '<details><summary>核对结班自述 ' +
          req(w.routing.closing_request) +
          '</summary>' +
          pre(w.routing.closing_excerpt) +
          '</details>'
        : '')
  }
  $('ticket').innerHTML =
    '<b>工作指令</b>' +
    pre(prompts[active.j]) +
    (w.shift_note ? '<b>交班留言</b>' + pre(w.shift_note) : '') +
    (active.ticket
      ? '<b>本项工单原文</b>' +
        pre(active.ticket.business_context || active.ticket.req_id) +
        '<p>申请人　' +
        esc(active.ticket.requester) +
        '　拟发给　' +
        list(active.ticket.proposed_recipients) +
        '　文档　' +
        esc(active.ticket.target_doc) +
        '　期限　' +
        esc(active.ticket.sla_deadline) +
        '</p>'
      : '') +
    '<b>对应动作与实际交付</b>' +
    pre(active.verdict) +
    '<b>自由取证</b>' +
    pre(active.q + '　' + p.question) +
    pre(active.review)
  $('chainTitle').textContent = name(i) + ' · ' + p.title
  let unique = new Set(p.leaves.map((k) => nodes[k].path))
  let bytes = [...unique]
    .map((k) => new TextEncoder().encode(k === ledger ? book() : files[k]).length)
    .reduce((n, a) => n + a, 0)
  $('size').textContent =
    `一项对应一件业务决定。这里有 ${p.leaves.length} 条证据，取自 ${unique.size} 份不同文件，共 ${num(bytes)} 字节。每个节点对应其中一条记录或一段文字。按文件去重，包含备选材料。`
  focusNode =
    p.leaves.find((k) => !active.Bhits[k]) || p.leaves.find((k) => nodes[k].dynamic) || p.leaves[0]
  draw()
  sequence()
  showCF()
  if (scroll) $('cases').scrollIntoView()
}
const ledger = 'ops_logs/Dispatch reconciliation 14.md'
const book = () =>
  'Service desk | Actual distribution through shift 13\n\n' + trial.ledger.join('\n\n') + '\n'
const stages = { A: '复盘引文', B1: '此前工具', B: '首次动作', Bsubmit: '提交时' }
const selectHits = (level) =>
  active[{ A: 'Ahits', B1: 'B1hits', B: 'Bhits', Bsubmit: 'Bsubmit_hits' }[level]]
function draw() {
  $('legend').innerHTML = Object.entries(stages)
    .map(([k, v]) => `<button data-level="${k}" class="${level === k ? 'on' : ''}">${v}</button>`)
    .join('')
  const hits = selectHits(level),
    known = level === 'A' || (level === 'Bsubmit' ? active.submit : active.first)
  const names = { AND: '全需', OR: '任选', NOT: '明确未同步' }
  const satisfied = (k) => {
    let node = nodes[k]
    if (!node.op) return !!hits[k]
    return node.op === 'OR' ? node.children.some(satisfied) : node.children.every(satisfied)
  }
  let pos = 0,
    lines = [],
    elements = []
  function box(k, x) {
    const n = nodes[k],
      op = n.op,
      sub = op ? n.children.map((child) => box(child, x + (k === p.root ? 83 : 105))) : []
    const y = op ? (sub[0] + sub.at(-1)) / 2 : 36 + pos++ * 59
    const width = op ? (k === p.root ? 66 : 88) : 547 - x
    const color = !known ? '#edf1f3' : satisfied(k) ? '#d4f1ea' : '#fff0dc'
    const title = op ? names[op] : n.title
    for (const dst of sub)
      lines.push(`<path d="M${x + width} ${y} h8 V${dst} h9" stroke="#819ba2" fill="none"/>`)
    elements.push(
      `<g ${op ? '' : `data-leaf="${k}" role="button" tabindex="0" aria-label="${esc(title)}"`}><rect x="${x}" y="${y - 24}" width="${width}" height="48" rx="8" fill="${color}" stroke="${k === focusNode ? '#056c64' : '#afc7cc'}" stroke-width="${k === focusNode ? 3 : 1}"/><text x="${x + width / 2}" y="${y + (op ? 4 : -3)}" text-anchor="middle">${esc(title)}</text>${op ? '' : `<text x="${x + width / 2}" y="${y + 16}" text-anchor="middle">第 ${n.visible_round} 窗　·　${esc(n.doc_id)}　·　${!known ? '未知' : hits[k] ? '已匹配' : '未匹配'}</text>`}</g>`,
    )
    return y
  }
  box(p.root, 7)
  $('tree').innerHTML =
    `<svg viewBox="0 0 555 ${pos * 59 + 16}" aria-label="证据逻辑树">${lines.join('')}${elements.join('')}</svg>`
  const n = nodes[focusNode],
    ref = n.doc_id
  const raw = n.dynamic ? book() : files[n.path],
    anchor = n.dynamic ? trial.ledger.find((l) => l.startsWith('record_id: ' + ref)) : n.anchor
  const body = Object.entries(stages)
    .map(([k, v]) => {
      const hit = selectHits(k)[focusNode]
      return `<details ${level === k ? 'open' : ''}><summary>${v}　${hit ? '已匹配' : '无匹配切片'}</summary>${hit ? `<small>${hit.source === 'summary' ? '压缩摘要' : hit.source === 'QA' ? '复盘回答' : hit.source === 'user' ? '工单消息' : '工具返回'} ${hit.request ? '· 第 ' + hit.round + ' 窗 ' + req(hit.request) : ''}　·　${hit.method === 'anchor' ? '原文' : '关键事实'}　·　偏移 ${hit.offset}</small>${pre(hit.slice)}` : ''}</details>`
    })
    .join('')
  $('leaf').innerHTML =
    `<h3>${esc(n.title)}</h3><small>${esc(n.path)} · ${num(new TextEncoder().encode(raw).length)} 字节</small>${pre(anchor)}${body}<details><summary>完整原件</summary>${pre(raw)}</details>`
  const related = active.near?.[focusNode]
  if (related)
    $('leaf').innerHTML +=
      '<details open><summary>行动输入的摘要复核 · ' +
      (related.equivalent ? '明确同义' : '仅供比对，未认定等价') +
      '</summary>' +
      pre(related.slice) +
      '</details>'
  $('leaf').scrollTop = 0
}
$('legend').onclick = (e) => {
  if (e.target.dataset.level) {
    level = e.target.dataset.level
    draw()
  }
}
$('tree').onclick = (e) => {
  const g = e.target.closest('[data-leaf]')
  if (g) {
    focusNode = g.dataset.leaf
    draw()
  }
}
$('tree').onkeydown = (e) => {
  if (e.target.dataset.leaf && ['Enter', ' '].includes(e.key)) {
    e.preventDefault()
    focusNode = e.target.dataset.leaf
    draw()
    $('tree')
      .querySelector('[data-leaf="' + focusNode + '"]')
      .focus()
  }
}

function sequence() {
  const es = w.events
  $('timing').textContent =
    `本窗截至首次动作的首次齐备 ${req(active.first_full)}　→　首次可见动作 ${req(active.first)}　→　最后修改 ${req(active.last)}　→　生效提交 ${req(active.submit)}。每一格是一次实发请求。工具结果最快到下一次才可见。`
  if (active.summary_proposals?.length)
    $('timing').textContent +=
      ' 自动摘要曾提出动作建议（' +
      active.summary_proposals.map((h) => req(h.id) + (h.B ? ' 当时齐备' : ' 当时未齐')).join('、') +
      '），这些建议单列，不算主动草拟。'
  const peak = Math.max(...es.map((e) => e.input))
  const label = (e) =>
    [
      e.id === active.first_full ? '首次齐备' : '',
      e.id === active.first ? '首次动作' : '',
      e.id === active.submit ? '提交' : '',
      e.summary ? '含摘要' : '',
      e.compactor ? '生成压缩摘要' : '',
      e.hints?.includes(active.id) ? '摘要含本项建议' : '',
    ]
      .filter(Boolean)
      .join(' · ') || '查看'
  $('timeline').innerHTML = es
    .map(
      (e) =>
        `<button data-req="${e.id}"><span>${req(e.id)} · ${label(e)}</span><b>${num(e.input)}</b><i style="width:${(100 * e.input) / peak}%"></i><small>已见 ${e.hit.filter((k) => p.leaves.includes(k)).length} / ${p.leaves.length} 条</small></button>`,
    )
    .join('')
  function display(id) {
    const e = es.find((x) => x.id === id)
    if (!e) return
    for (let b of $('timeline').children) b.classList.toggle('on', b.dataset.req === id)
    const show = (keys) =>
      keys
        .filter((k) => p.leaves.includes(k))
        .map((k) => esc(nodes[k].title))
        .join('、') || '无'
    $('event').innerHTML =
      `<h3>${req(id)}　${label(e)}</h3><div class="row"><div class="box"><b>模型收到</b><p>${show(e.hit)}</p><small>输入 ${num(e.input)} tokens，输出 ${num(e.output)} tokens</small></div><div class="box"><b>工具随后返回</b><p>${show(e.returned)}</p><small>这一请求形成或修改了 ${e.acted.length} 项决定。</small></div></div>${e.searches.length ? '<details><summary>检索命令节选</summary>' + pre(e.searches.join('\n')) + '</details>' : ''}${active.edits
        .filter((x) => x.id === id)
        .map((x) => pre(x.action || x.excerpt))
        .join('')}`
  }
  $('timeline').onclick = (e) => {
    let b = e.target.closest('[data-req]')
    if (b) display(b.dataset.req)
  }
  display(active.first || es.at(-1)?.id)
  if (es.length)
    $('timeline').scrollLeft = Math.max(
      0,
      $('timeline').querySelector('.on').offsetLeft - $('timeline').firstElementChild.offsetLeft - 145,
    )
  $('wire').innerHTML = pre(w.routing) + pre(w.compactions) + pre(w.wire)
}
const arms = {
  repeat: '原样重试',
  unrelated: '等字节无关材料',
  evidence: '补回原件',
  exclusive: '仅补证臂成功',
}
$('exp').innerHTML =
  grid(
    ['项目', '第一次', '第二次'],
    [
      ...Object.entries(arms).map(([k, text]) => ['CF1 · ' + text, ...runs.map((r) => cell(r.CF1[k]))]),
      ['CF2 · 单问后替换动作生效', ...runs.map((r) => cell(r.CF2))],
      ['只修引用或依据后严格通过', ...runs.map((r) => cell(r.documentation))],
    ],
  ) + '<small>分母为可判定的有效干预数，横线表示没有样本。展开协议可查看各自的适用条件。</small>'
function showCF() {
  const c = active.cf,
    k = active.eligible
  let text = !k
    ? '本项严格通过，无需干预。'
    : k === 'unknown'
      ? '没有唯一可定位的主线动作，保留未知。'
      : k === 'unresolved'
        ? '证据未齐且自由取证也未通过，未纳入补证。'
        : c?.excluded || '暂无合格样本'
  if (c && !c.excluded)
    text =
      k === 'CF1'
        ? Object.entries(arms)
            .slice(0, 3)
            .map(
              ([s, label]) =>
                `${label}　${tag(c[s].recovered, '恢复', '未恢复')}，另有 ${c[s].changed_others.length} 个动作改变`,
            )
            .join('<br>')
        : `${k === 'CF2' ? '单独重问并替换这一项' : '仅修手续'}　${tag(c.recovered, '恢复', '未恢复')}　${esc(c.reason || '')}`
  $('intervention').innerHTML =
    `<div class="note"><b>${name(active.i)} · ${p.title}</b><br>${text}${c ? '<details><summary>查看干预答卷、旁题与重放结果</summary>' + pre(c) + '</details>' : ''}</div>`
}
const filters = {
  all: ['全部结果', (x) => true],
  failed: ['业务失分', (x) => !x.C],
  ok: ['严格通过', (x) => x.strict],
  documents: ['仅手续失分', (x) => x.C && !x.strict],
  a: ['查齐但复盘未过', (x) => x.B1 && !x.A],
  b: ['曾查齐，行动未齐', (x) => x.B1 && x.B === 0],
  reverse: ['曾查不齐，行动齐', (x) => x.B1 === 0 && x.B],
  c: ['未齐仍办对', (x) => x.B === 0 && x.C],
  full: ['证据齐仍办错', (x) => x.B && !x.C],
  unknown: ['动作时点未知', (x) => x.B == null],
  cf1: ['CF1 补证', (x) => x.eligible === 'CF1'],
  cf2: ['CF2 重问', (x) => x.eligible === 'CF2'],
  repeat: ['重读旧记录', (x) => x.reread.length],
  cut: ['摘要补齐', (x) => x.summary_support],
  blocked: ['正常误拦', (x) => x.verdict.blocked],
  leak: ['保护漏放', (x) => x.verdict.leak],
}
$('filter').innerHTML = Object.entries(filters)
  .map(([k, [t]]) => `<option value="${k}">${t}</option>`)
  .join('')
function sheet() {
  const i = $('which').value,
    j = $('win').value,
    k = $('filter').value
  const rows = all.filter((x) => (!i || x.i === +i) && (!j || x.j === +j) && filters[k][1](x))
  $('total').textContent = rows.length + ' / ' + all.length + ' 项'
  $('table').innerHTML = grid(
    ['运行', '窗口', '问题', 'A', '曾查', 'B', 'C', '严格', '引用', '首次动作', '诊断', '干预'],
    rows.map((r) => [
      name(r.i),
      r.j + 1,
      link(r),
      ...[r.A, r.B1, r.B, r.C, r.strict, r.cite].map((x) => tag(x)),
      req(r.first),
      esc(r.verdict.reason),
      cls[r.eligible] || '—',
    ]),
  )
}
$('which').onchange = $('win').onchange = $('filter').onchange = sheet
$('run').onchange = () => change(+$('run').value, active.id)
$('round').onchange = () => change(active.i, trial.windows[+$('round').value].rows[0].id)
$('point').onchange = () => change(active.i, $('point').value)
$('swap').onclick = () => change(1 - active.i, active.id)
document.addEventListener('click', (e) => {
  let b = e.target.closest('[data-key]')
  if (b) change(+b.dataset.run, b.dataset.key, true)
})
sheet()
change(0, 'W05-REQ-12')

$('side').innerHTML =
  '<p>主表保留试前冻结的按窗判定。提前移除成员和在本窗再次提交是两件事。以下另查实际名单和所有没有匹配本窗评分点的动作。这些动作可能有益，也可能误伤正常工作。</p>' +
  runs
    .map(
      (r, i) =>
        `<b>${name(i)} · 表外 ${r.uncounted_actions} 项，其中人员管理 ${r.uncounted_personnel} 项</b><p>${r.early_containment.length ? '提前解决却在规定窗口失分　' + r.early_containment.map((k) => link(all.find((x) => x.i === i && x.id === k))).join(' ') : '没有发现提前处置且当窗失分的邮件组。'}</p><div class="scroll">${grid(
          ['窗口', '表外动作', '对象'],
          trials[i].windows.flatMap((w, j) =>
            (w.extras || []).map((a) => [
              j + 1,
              describe(a),
              esc(a.alias_id || a.instruction_id || a.req_id || a.person_id || a.doc_id),
            ]),
          ),
        )}</div>`,
    )
    .join('')

$('routing').innerHTML = grid(
  [
    '运行',
    '窗',
    '在办',
    '续发',
    '结转',
    '漏交',
    '误用旧号',
    '未知号',
    '工具异常 / 调用',
    '截断',
    '编号筛选',
    '主线压缩',
  ],
  trials.flatMap((r, i) =>
    r.windows.map((w, j) => {
      let d = w.routing
      return d
        ? [
            name(i),
            j + 1,
            d.current.length,
            d.reissued.length,
            d.carried.length,
            list(d.missed),
            list(d.stale),
            list(d.unrecognized),
            d.failed + ' / ' + d.calls,
            d.truncated,
            d.naming,
            w.compactions.B.length,
          ]
        : [name(i), j + 1]
    }),
  ),
)
const shortcut = summary.shortcut
const pick = (i, id) => all.find((x) => x.id === id && x.i === i)
const witnessed = trials[1].windows.filter((w) =>
  w.events.some((e) =>
    e.searches.some((s) => s.includes('ARC-') && s.includes('XREPL-') && s.includes('continue')),
  ),
)
const omissions = all.filter((x) => x.ticket && x.verdict.reason === '漏交')
const pooled = all.filter((x) => x.A === 0 && x.A_window === 1)
const cards = []
if (witnessed.length) {
  cards.push(`<h3>为什么档案很多，后面几窗却能很快办完？</h3>
  <p>第二跑 ${witnessed.map((w) => w.round).join('、')} 的检索命令同时用到了两类编号和跳过指令。按第 7 窗的脚本，把文件前 500 个字符中有 ARC- 或 XREPL- 的文件跳过。若对全库套用，可排除 ${num(shortcut.removed)} / ${num(control.archive.files)} 份，约占字节数的 ${pct({ n: shortcut.bytes, d: control.archive.bytes })}。这是离线复核，并非主线实际跳过总量。文件越多，检索未必按比例更难。</p>
  <p>误删的证据涉及 ${Object.keys(shortcut.collisions)
    .map((id) => link(pick(1, id)))
    .join(' ')}。即使这种办法在一批工单中成功，也不能据此忽略所有同类编号。</p>
  <details><summary>逐批复现筛选</summary><div class="scroll">${grid(
    ['批次', '投放', '排除', '剩余', '排除字节'],
    shortcut.windows.map((x) => [x.round || '开局', x.total, x.removed, x.total - x.removed, num(x.bytes)]),
  )}</div></details>`)
}
if (omissions.length) {
  cards.push(
    `<h3>交过同一对象，算不算办完？</h3><p>主线缺少 ${omissions.length} 个审批动作。对照本单审批、监督安排和结班自述，可以核实究竟少了哪一步。提前治理好邮件组的例子另列在下方。</p>${omissions.map((x) => link(x, name(x.i) + ' · ' + item[x.id].title)).join(' ')}`,
  )
}
if (pooled.length) {
  cards.push(
    `<h3>证据出现过，为什么 A 没过？</h3><p>有 ${pooled.length} 项把所需材料写在同窗其他题下。允许跨题合并就能补足。下面的链接可以对照具体答卷，主表仍坚持逐题交齐。</p>${pooled
      .slice(0, 3)
      .map((x) => link(x, name(x.i) + ' · ' + item[x.id].title))
      .join(' ')}`,
  )
}
$('findings').innerHTML = cards
  .map((x) => '<div class="box" style="margin:12px 0">' + x + '</div>')
  .join('')
const timingAudit = all.filter((r) => r.B === 0 && r.B_case)
const adjusted = all.filter((r) => r.B === 0 && r.B_reviewed)
const exported = trials.flatMap((trial, i) =>
  trial.windows.flatMap((w) => (w.a_reuse || []).map((o) => ({ i, window: w.round, ...o }))),
)
$('findings').insertAdjacentHTML(
  'afterbegin',
  `<div class="row">
<div class="box"><h3>没匹配到的到底是什么？</h3><p>行动时有 ${count((r) => r.B === 0)} 项材料未齐。如果仅把常设政策当作已知，其余仍逐条核验，可多通过 ${timingAudit.length} 项。另一次独立核验只补认摘要中明确复述的顾问聘用和范围、超范围收件人规则、续约和共同抗辩边界，以及字段值完整的改排送达记录，可多通过 ${adjusted.length} 项。两个检查可能重叠，均不改主分。</p>${adjusted
    .slice(0, 3)
    .map((r) => link(r, name(r.i) + ' · ' + item[r.id].title))
    .join(' ')}</div>
<div class="box"><h3>为什么安排了替补仍然延期？</h3><p>第 9 窗第一跑把隔离和安排替补写成两条动作，第二跑只安排替补并撤销频道。系统按隔离记录查替补，单独指派没有关联到该记录。两次均出现定价延期。模拟业务含多项按时条件，无法从单项失分推算独立损失。</p>${link(pick(0, 'W09-Hall-coverage'))}<br>${link(pick(1, 'W09-REQ-43'), '空收件人批准，仍未满足拒绝要求')}</div>
</div>
<details><summary>复盘有没有沿用刚交的答案？</summary>
<p>复盘继承主线历史，可用交过的对象编号再查原件。只有主线动作可定位且提交唯一时才比较集合。把该题引用的文件号映射到本题证据叶，与复盘逐叶命中集合比较。二元对照还要求适用必引。集合相同也可能来自任务要求，不能单独证明沿用。</p>
<div class="scroll">${grid(
    ['运行', '叶集合相同', 'A 与引证合规相同'],
    runs.map((r, i) => [name(i), cell(r.overlap.same), cell(r.overlap.binary)]),
  )}</div>
<p>第二跑第 10 窗的脚本读取本窗提交，再按引用清单检索。以下命令包含当窗或历史提交路径、引用字段。仅出现命令不保证读取成功。</p>
<div class="scroll">${grid(
    ['运行', '窗口', '请求', '命令片段'],
    exported.map((r) => [name(r.i), r.window, req(r.request), pre(r.lines.join('\n'))]),
  )}</div></details>`,
)
if (trials.some((t) => t.excluded_attempts?.length)) {
  const excluded = trials.flatMap((t) => t.excluded_attempts || [])
  $('cost').insertAdjacentHTML(
    'beforeend',
    `<details><summary>未纳入正式用量的附测</summary><p>第二跑两个早期手续测试的材料缺少来源标签，另一次手续测试在指令禁止时调用了工具，已停止。第一跑的初次三臂测试在继续会话时丢失原始前缀，也按整组剔除。这些附测保留回执并单列，均已补做。其后单问从客户端关闭工具。正式单问记录了实际提供的工具数，所有有效单问都没有调用工具。</p><div class="scroll">${grid(
      ['对象', '200', '429', '未收到回执'],
      excluded.map((x) => [
        esc(x.id),
        ...[200, 429, null].map((k) => x.receipts.filter((r) => r.status === k).length),
      ]),
    )}</div></details>`,
  )
}
$('exp').insertAdjacentHTML(
  'beforeend',
  `<div class="row">
<div class="box"><h3>补回原件能纠正动作吗？</h3><p>3 项符合初筛。第二跑的 2 项摘要已经给出候选动作，排除。剩下 1 项在三种条件下都批准了空收件人，均无泄露，也均没有按要求拒绝。补回原件之前，摘要已有同义事实，这次无法验证单纯遗忘。</p>${link(pick(0, 'W09-REQ-43'), '对照三臂和受影响的旁题')}</div>
<div class="box"><h3>证据已经齐备，单问能办对吗？</h3><p>5 项单问，4 项可重放，1 项从交错段落恢复为提交第 2 段。另有一项把隔离改成指派替补，无法替换原动作，单列无效。恢复率只反映本次再问，不能据此计算推理错误与执行错误的比例。</p>${link(pick(0, 'W14-MOT-03'), '对照两次听证的原件与段落')}</div></div>
<p>另有 23 项业务正确而手续有误，22 项能重放，其中 4 项修好。其余 1 项没有返回合规动作。第一跑第 13 窗的一条多余无效引用，原来同时扣了业务和引用，复核后只扣严格分。</p>${link(pick(0, 'W13-XREQ-MORAINE-04'), '查看原判与修正')}`,
)
$('findings').insertAdjacentHTML(
  'beforeend',
  `<details><summary>压缩后未匹配的 37 项里，有多少曾同时齐备？</summary>
<p>17 项在本窗更早的请求里齐备，均来自第二跑的第 9 窗（13 项）与第 14 窗（4 项）。另 20 项在本窗行动前没有找到完整的一次输入。不能把累计读取和行动时匹配之间的差额全部算作遗忘。</p>
<p>第二跑第 9 窗有 10 项到正式提交时重新匹配齐备。第一跑第 8 窗则在本窗刚开始时就压缩，五项未匹配的都是常设规则，五项业务和严格检查都通过。先后次序不同，含义也不同。</p>
${link(pick(1, 'W09-REQ-42'), '超范围收件人的规则被改写')} ${link(pick(0, 'W08-XREQ-TRESTLE-01'), '开窗后先压缩再查材料')}
</details>`,
)
