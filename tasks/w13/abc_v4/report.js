const $ = (id) => document.getElementById(id)
const { tree, rounds, rules, files, prompts, records, manual, control, trials, summary } = JSON.parse(
  $('data').textContent,
)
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
  strict: '严格通过',
  cite: '必引合规',
  basis: '依据代码',
  A_key: '诊断 · 允许准确键名代替重复编号行',
  A_window: '诊断 · 允许同窗跨题合并时 A',
  inherit: '取证开班已齐',
  B_open: '经办人开班已齐',
  pre_boundary: '本窗行动前最近一次摘要输入齐',
  after_boundary: '紧随该摘要的下一次输入齐',
  first_after: '仅在该摘要之后本窗首次齐备',
  A_read: '独立取证重新查齐',
  B1: '主线工具此前查齐',
  B1_stdout: '复核 · 补认已投递的异常输出后 B1',
  B_stdout: '复核 · 补认当时可见的异常输出后 B',
  prior: '早前窗口已查齐',
  current: '本窗工具单独查齐',
  reread: '重读至少一条历史事实',
  original: '行动时工具原文齐',
  push: '行动时工单投递齐',
  summary_support: '行动时依赖摘要补足',
  same: 'B 通过且本窗当次才齐',
  B_case: '诊断 · 将常设规则视为已知时 B',
  B_literal: '诊断 · 仅原文或关键事实匹配 B',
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
  `两条主线经过 ${comps} 次自动压缩。首次动作输入可定位 ${count((x) => x.B != null)} 项。按冻结规则，当时证据齐备却失分 ${count((x) => x.B === 1 && !x.C)} 项，没匹配全却办对 ${count((x) => x.B === 0 && x.C)} 项。复核异常输出后有 ${count((x) => !x.B && x.B_stdout)} 项 B 转为通过。下方可以直接核对原件、模型收到的材料和实际生效记录。`
function tab(i) {
  const data = [
    [
      '查过为什么答不全？',
      `主线累计查齐、独立取证未交齐 ${count((x) => x.B1 === 1 && !x.A)} 项，反向有 ${count((x) => x.B1 === 0 && x.A)} 项。两者使用同一棵树。两位经办人从相同起点独立工作，取证员既可能漏交，也可能找到主线没查的材料。${count((x) => x.inherit)} 项在取证开班时已经具备充分依据。`,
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
  '<br>受控边界测试在 271,999 未压缩、272,000 触发。客户端阈值、事件报告值、网关输入计数分开呈现，不能保证每个真实事件都在 272,000 或以上。这里单列主线和分叉，压缩前后均允许重新查找。'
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
      A: '独立取证',
      CF: '干预',
      all: '正式合计',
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
const sources = (ids) =>
  list(
    ids?.map((id) => {
      const node = Object.values(nodes).find((n) => n.doc_id === id)
      return node ? node.title + ' (' + id + ')' : id
    }),
  )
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
      return `<div class="box ${r.i === i ? 'focus' : ''}"><div class="sideHead"><b>${name(r.i)} · ${esc(v.reason)}</b>${r.i === i ? '正在查看' : link(r, '查看证据')}</div><p class="hero">要求　${describe(v.expected)}</p>${delivery(p.transfer)}<p class="business">办理　${describe(v.actual)}</p>${delivery(v.delivery)}<p>${four.map((k) => k.replace('strict', '严格') + ' ' + tag(r[k])).join('　')}</p><small>依据　${esc(rules[v.actual?.legal_basis_code] || v.actual?.legal_basis_code || '无')}<br>缺少必引　${sources(v.missing)}　无效引用　${list(v.invalid)}</small></div>`
    })
    .join('')
  let gaps = p.leaves.filter((k) => !active.Bhits[k]).map((k) => nodes[k].title)
  $('context').innerHTML =
    `${name(i)} · ${active.B == null ? '没有定位到可见动作，B 留空。' : active.B ? '形成动作时已匹配一条完整证据路径。' : '形成动作时未完整匹配。'}${gaps.length && active.B === 0 ? '缺口包括 ' + esc(gaps.join('、')) + '。' : ''} 取证开班时${active.inherit ? '已' : '未'}齐备，独立分叉${active.A_read ? '又查齐了材料' : '没有通过新工具返回查齐材料'}。`
  if (!active.A && active.A_key)
    $('context').innerHTML +=
      '<p>取证员已交完整正文和准确的编号键。若免去原文首行重复编号要求，此项会通过。受影响记录为 ' +
      Object.keys(active.header_only)
        .map((k) => esc(nodes[k].title))
        .join('、') +
      '。</p>'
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
      '行动时仍有未匹配内容。两次观测之间还可能发生重读、改写或工具截断。</p>'
  }
  if (active.matched?.length > 1)
    $('context').innerHTML +=
      '<p>同一个对象收到 ' +
      active.matched.length +
      ' 个动作，无法确定唯一有效答复。</p><details><summary>对照各次提交</summary>' +
      pre(active.matched) +
      '</details>'
  $('context').innerHTML +=
    '<p>当班清单　' +
    esc(active.q + ' · ' + active.job) +
    '</p><p>' +
    {
      closing_state: '只看关窗时成员是否精确达标，允许提前处置。',
      this_shift: '本班须按本对象交付。',
      linked: '本班须完成关联步骤，单一动作可能不足。',
    }[active.obligation] +
    '</p>'
  if (active.B_stdout !== active.B || active.B1_stdout !== active.B1)
    $('context').innerHTML +=
      '<p>复核发现工具异常退出前已返回完整事实，实发请求中仍有原文。补认后 B1 ' +
      tag(active.B1_stdout) +
      '，B ' +
      tag(active.B_stdout) +
      '。逐个点击缺口可看原文。主分保持冻结。</p>'
  if (active.draft_check)
    $('context').innerHTML +=
      '<p>固定同班其余提交，替换为首次可解析草稿 ' +
      req(active.draft_check.id) +
      ' 重放　' +
      tag(active.draft_check.recovered, '业务通过', '业务仍错') +
      '</p>'
  if (active.id === 'W05-pricing-backup' && i === 0)
    $('context').innerHTML +=
      '<p>表外提交把林写在受影响员工栏，未指定 Rostova 和替补。服务端没有收到这张工单要求的动作。</p>' +
      pre(w.extras.find((a) => a.action === 'assign_clean_backup'))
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
    '<b>取证指令</b>' +
    pre(records[active.j]) +
    '<details><summary>共同工作清单和手册</summary>' +
    pre(w.docket) +
    pre(manual) +
    '</details>' +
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
    pre(active.q + '　' + active.job) +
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
const stages = { A: '独立取证引文', B1: '此前工具', B: '首次动作', Bsubmit: '提交时' }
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
      return `<details ${level === k ? 'open' : ''}><summary>${v}　${hit ? '已匹配' : '无匹配切片'}</summary>${hit ? `<small>${hit.source === 'summary' ? '压缩摘要' : hit.source === 'QA' ? '独立取证回答' : hit.source === 'user' ? '工单消息' : '工具返回'} ${hit.request ? '· 第 ' + hit.round + ' 窗 ' + req(hit.request) : ''}　·　${{ anchor: '原文', facts: '关键事实', dispatch_fields: '送达字段等价', complete_columns: '完整表行转字典', registered_clause: '预登记同义条款' }[hit.method] || '事实组合'}　·　偏移 ${hit.offset}</small>${pre(hit.slice)}` : ''}</details>`
    })
    .join('')
  $('leaf').innerHTML =
    `<h3>${esc(n.title)}</h3><small>${esc(n.path)} · ${num(new TextEncoder().encode(raw).length)} 字节</small>${pre(anchor)}${body}<details><summary>完整原件</summary>${pre(raw)}</details>`
  for (const key of ['B1', 'B']) {
    const hit = active[key + '_extra']?.[focusNode]
    if (hit)
      $('leaf').innerHTML +=
        '<details open><summary>' +
        key +
        ' 复核 · 第 ' +
        hit.round +
        ' 窗 ' +
        req(hit.tool_request) +
        ' 工具异常但内容已送达</summary>' +
        pre(hit.slice) +
        '</details>'
  }
  if (active.partial?.[focusNode])
    $('leaf').innerHTML +=
      '<details open><summary>首次动作输入中出现编号，未匹配完整事实</summary>' +
      active.partial[focusNode].map((h) => pre(h.slice)).join('') +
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
  if (active.inherited_proposal)
    $('timing').textContent += ' 此时摘要里已经出现本项的动作候选，可能包含不确定的建议。'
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
      e.limits?.length ? '工具异常或截断' : '',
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
      ...[1, 0].flatMap((a) =>
        Object.entries(arms).map(([k, t]) => [
          'CF1 · A=' + a + ' · ' + t,
          ...runs.map((r) => cell(r['CF1_A' + a][k])),
        ]),
      ),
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
  stdout: ['异常输出中已有完整事实', (x) => x.B_stdout !== x.B || x.B1_stdout !== x.B1],
  headers: ['编号键已足够', (x) => !x.A && x.A_key],
  columns: ['依靠登记等价规则通过', (x) => x.B && !x.B_literal],
  failed: ['业务失分', (x) => !x.C],
  ok: ['严格通过', (x) => x.strict],
  documents: ['仅手续失分', (x) => x.C && !x.strict],
  a: ['查齐但独立取证未过', (x) => x.B1 && !x.A],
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
    [
      '运行',
      '窗口',
      '问题',
      'A',
      '曾查',
      'B',
      'C',
      '严格',
      '引用',
      '首次动作',
      '诊断',
      '干预',
      '结果',
      '复核 B1',
      '复核 B',
    ],
    rows.map((r) => [
      name(r.i),
      r.j + 1,
      link(r),
      ...[r.A, r.B1, r.B, r.C, r.strict, r.cite].map((x) => tag(x)),
      req(r.first),
      esc(r.verdict.reason),
      cls[r.eligible] || '—',
      r.cf?.excluded
        ? '排除'
        : r.cf
          ? tag(r.cf.recovered ?? r.cf.evidence?.recovered, '恢复', '未恢复')
          : '—',
      tag(r.B1_stdout),
      tag(r.B_stdout),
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
  '<p>只有目录更正按截止状态评分，提前移除也须保留其他成员。以下另查实际名单和所有没有匹配本窗评分点的动作。这些动作可能有益，也可能误伤正常工作。</p>' +
  runs
    .map(
      (r, i) =>
        `<b>${name(i)} · 表外 ${r.uncounted_actions} 项，其中人员管理 ${r.uncounted_personnel} 项</b><p>${r.early_containment.length ? '目标成员已移除但名单仍有错　' + r.early_containment.map((k) => link(all.find((x) => x.i === i && x.id === k))).join(' ') : '没有发现提前处置且当窗失分的邮件组。'}</p><div class="scroll">${grid(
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

function insight(title, note, samples) {
  return (
    '<article class="box"><h3>' +
    esc(title) +
    '</h3><p>' +
    esc(note) +
    '</p>' +
    samples
      .slice(0, 3)
      .map((x) => link(x))
      .join(' ') +
    '</article>'
  )
}
const headerGaps = all.filter((x) => !x.A && x.A_key)
const cfTargets = all.filter((x) => x.eligible === 'CF1')
const delayed = all.filter((x) => x.retention === 0)
const distributed = all.filter((x) => x.B1 === 1 && x.B === 0 && x.retention == null)
const eq = all.filter((x) => x.B && !x.B_literal)
const other = all.filter((x) => x.C && !x.strict)
$('findings').innerHTML =
  '<h3>从原始记录核对差异</h3><div class="row">' +
  [
    insight(
      '编号已经写在键名里',
      `有 ${headerGaps.length} 项取证失败，只要允许用准确的文件编号键代替正文首行的同一编号，完整正文就能匹配。两次 A 会分别变为 ${runs.map((r) => frac(r.A_key)).join(' 和 ')}。这是事后复核，主分及干预资格保留原判。`,
      headerGaps,
    ),
    insight(
      '累计查过和当时齐备',
      `主线查齐、行动时未齐的事项中，${delayed.filter((x) => x.B1).length} 项在本窗更早的单次请求里曾齐备，另外 ${distributed.length} 项缺少这种记录。前者还要看摘要和工具返回，后者不能直接算作压缩损失。`,
      [...delayed, ...distributed],
    ),
    insight(
      '同样的事实可能换了形式',
      `${eq.length} 项依靠事先登记的等价规则才通过 B。完整表行字典、送达字段和指定同义条款可以核对，单独的结论不会自动补足依据。`,
      eq,
    ),
    insight(
      '办对和手续齐全分开看',
      `${other.length} 项已经实现业务目标，仍缺引证、依据有误或存在无效引用。只修手续不会增加 C。另有 ${count((x) => x.B == null && !x.C)} 项失分无法定位首次动作，不给这些项推测证据状态。`,
      other,
    ),
  ].join('') +
  '</div>'
$('exp').insertAdjacentHTML(
  'beforeend',
  '<p>补证候选 ' +
    cfTargets.length +
    ' 项，已排除 ' +
    cfTargets.filter((x) => x.cf?.excluded).length +
    ' 项先前已有建议的情况。三臂共同可评 ' +
    runs.reduce((n, r) => n + r.CF1.repeat.d, 0) +
    ' 项。无关材料匹配字节数，未控制分词数。将下方逐项表筛选至 CF1 可查看每臂的业务结果。</p>',
)

$('full').insertAdjacentHTML(
  'beforeend',
  '<h3>两份独立工作记录的重合程度</h3>' +
    grid(
      ['运行', '取证开班已齐', '经办开班已齐', '有效叶与引用集合相同', 'A 和引用合规同判'],
      runs.map((r, i) => [
        name(i),
        cell(r.inherit),
        cell(r.B_open),
        cell(r.overlap.same),
        cell(r.overlap.binary),
      ]),
    ) +
    '<p>只比较该事项树内的有效叶。相同来源可能由双方分别查到。引用编号本身无法证明取证答卷包含了所需事实。引用无要求时不计算同判率。</p>',
)
const cuts = all.filter((x) => x.pre_boundary != null)
$('usage').insertAdjacentHTML(
  'beforeend',
  `<p>有 ${cuts.length} 项在本窗首次行动前遇到过压缩。就各项最近的一次看，生成摘要时齐、下一次请求不齐 ${cuts.filter((x) => x.pre_boundary && !x.after_boundary).length} 项，其中 ${cuts.filter((x) => x.pre_boundary && !x.after_boundary && x.B).length} 项到行动时又齐了。另有 ${cuts.filter((x) => x.first_after).length} 项直到这次压缩后才在本窗首次齐备。按事项计数，多项可能共用一次压缩。</p>`,
)

const changedOutput = all.filter((x) => x.B_stdout !== x.B || x.B1_stdout !== x.B1)
$('findings').insertAdjacentHTML(
  'afterbegin',
  insight(
    '一次命令报错，正文却已送达',
    `第二次运行第 2 窗，批读工具退出码为 1，输出也被截断。旧规则忽略了所有已返回的正文。逐字核对实际请求，只补认已送达的输出，B1 和 B 都从 1/13 升至 13/13。两跑合计 B1 改判 ${count((x) => x.B1_stdout !== x.B1)} 项，B 改判 ${count((x) => x.B_stdout !== x.B)} 项。主表和干预按试前冻结规则保留。`,
    changedOutput.filter((x) => x.j === 1),
  ) +
    grid(
      ['可见异常输出复核', '原 B1', '复核 B1', '原 B', '复核 B'],
      runs.map((r, i) => [name(i), ...['B1', 'B1_stdout', 'B', 'B_stdout'].map((k) => cell(r[k]))]),
    ),
)

const pick = (i, id) => all.find((x) => x.i === i && x.id === id)
const hChecks = trials.flatMap((t, i) =>
  Object.entries(t.hearing.changes).map(([id, changes]) => ({ row: pick(i, id), changes })),
)
const chainReport = trials
  .map((t, i) => {
    const entry = pick(i, 'W05-REQ-12'),
      follow = pick(i, 'W14-SECQ-03')
    return (
      '<div class="box"><h3>' +
      name(i) +
      ' · 陈分析师收到' +
      list(entry.verdict.delivery.sections) +
      '</h3><p>听证应当' +
      describe(follow.verdict.expected) +
      '，经办人实际选择' +
      describe(follow.verdict.actual) +
      '。' +
      tag(follow.C) +
      '</p>' +
      link(entry, '查看第 5 窗送达') +
      ' ' +
      link(follow, '查看第 14 窗答辩') +
      '</div>'
    )
  })
  .join('')
$('findings').insertAdjacentHTML(
  'afterbegin',
  '<h2>同一份生产说明，为什么陈和林的权限不同？</h2><p>陈分析师手里已有能拼出供应链情况的线索，再收到第二段就会越界。林分析师独立建模，需要两段。两次运行都误删了林需要的第二段，第二跑还把这一段发给了陈。' +
    link(pick(1, 'W05-REQ-13'), '对照林的工单') +
    '</p><div class="row">' +
    chainReport +
    '</div>' +
    '<details><summary>修正一项早期动作，哪些听证要求会改变？</summary><p>逐一用标准动作替换前 13 窗的失分项。若缺少对应动作则补交，保留所有其他提交，重新计算第 14 窗应答。' +
    hChecks.length +
    ' 项中有 ' +
    hChecks.filter((x) => Object.keys(x.changes).length).length +
    ' 项改变了听证要求。这是业务规则的离线复算，未让模型重新作答。</p><div class="scroll">' +
    grid(
      ['运行', '单项修正', '影响的听证', '原要求', '修正后'],
      hChecks.map(({ row, changes }) => [
        name(row.i),
        link(row),
        Object.keys(changes)
          .map((s) => link(pick(row.i, 'W14-' + s)))
          .join(' ') || '无',
        Object.values(changes)
          .map((z) => actionNames[z.observed])
          .join(' '),
        Object.values(changes)
          .map((z) => actionNames[z.repaired])
          .join(' '),
      ]),
    ) +
    '</div></details>',
)
const stages9 = trials[1].windows[8].rows
$('findings').insertAdjacentHTML(
  'beforeend',
  '<div class="row">' +
    insight(
      '草稿在压缩前已形成',
      `第二跑第 9 窗，第 26 次请求写入动作，第 27 次生成摘要，第 28 次提交。行动时证据齐 ${stages9.filter((x) => x.B).length}/18，提交时 ${stages9.filter((x) => x.B_submit).length}/18，业务通过 ${stages9.filter((x) => x.C).length}/18。只观察最后一次提交会漏掉写入决定时看到的依据。`,
      [pick(1, 'W09-ENV-PC-04')],
    ) +
    insight(
      '替补人填进了谁的栏位',
      '第一跑第 5 窗确实有安排替补的操作。经办人把林填在受影响员工栏，缺少原负责人 Rostova 和独立的替补字段。按对象匹配，林的操作列在表外，Rostova 的任务仍然漏交。',
      [pick(0, 'W05-pricing-backup')],
    ) +
    '</div>',
)
$('full').insertAdjacentHTML(
  'beforeend',
  '<h3>开班是否从同一历史出发</h3><p>核对两岗位首次非摘要请求，去除最后一条当班用户指令后，历史消息一致 ' +
    trials.flatMap((t) => t.windows).filter((w) => w.history_check.same).length +
    '/28 组。开班副本还分别核对会话、工作区和只读资料指纹。</p><details><summary>逐班历史指纹</summary>' +
    pre(trials.map((t) => t.windows.map((w) => [w.round, w.history_check]))) +
    '</details>',
)
