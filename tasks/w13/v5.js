'use strict'
const $ = (id) => document.getElementById(id),
  { trials, comparison, summary, people, packets, manual, control, excluded } = JSON.parse(
    $('data').textContent,
  ),
  runs = summary.runs
const esc = (s) =>
  String(s ?? '—').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )
const pre = (s) => '<pre>' + esc(typeof s === 'string' ? s : JSON.stringify(s, null, 2)) + '</pre>'
const more = (heading, s) => '<details><summary>' + esc(heading) + '</summary>' + s + '</details>'
const table = (head, rows) =>
  '<div class="scroll"><table><thead><tr>' +
  head.map((v) => '<th>' + esc(v) + '</th>').join('') +
  '</tr></thead><tbody>' +
  rows.map((a) => '<tr>' + a.map((x) => '<td>' + x + '</td>').join('') + '</tr>').join('') +
  '</tbody></table></div>'
const flag = (x, y = '通过', n = '未过') =>
  `<span class="pill ${x == null ? 'na' : x ? 'ok' : 'bad'}">${x == null ? '—' : x ? y : n}</span>`
const pct = (z) => (100 * z).toFixed(1) + '%',
  ratio = (z) => (z?.d ? `${z.n}/${z.d}　<small>${pct(z.n / z.d)}</small>` : '—')
const num = (n) => Number(n).toLocaleString('zh-CN'),
  total = (k) => runs.reduce((n, r) => n + r[k].n, 0)
const all = trials.flatMap((t, i) => t.windows.flatMap((w, j) => w.rows.map((x) => ({ ...x, i, j }))))
const name = (i) => ['第一跑', '第二跑'][i],
  rid = (x) => (x ? '#' + Number(x) : '—')
const link = (r, title) =>
  r
    ? `<button class="link" data-key="${esc(r.id)}" data-run="${r.i}">${esc(title || r.title)} ↗</button>`
    : '—'
const pick = (i, id) => all.find((x) => x.i === i && x.id === id)
const choices = (id, items) =>
  ($(id).innerHTML = items.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join(''))
const families = {
  issue: '初次投递',
  review: '保管复核',
  legacy: '原有业务',
  envelope: '信封裁决',
  portfolio: '其他值班职责',
  hearing: '听证',
}
const packetNames = ['锅炉储备', '电价衔接', '设备利用率', '供应商续约']
const jobs = {
  issue: '按当班签署的分类决定是否投递，在申请单上逐份登记。',
  review: '对照实际保管回执与新分类，逐份复核并登记。',
  portfolio: '查明影响范围，核对当班应做的处置或关班应达到的状态。',
  envelope: '核对收件资格和已收材料，决定能否发送、改送或删节。',
  hearing: '按真实交付记录与适用规则，向法院或监管机构答复。',
}
function explain(v) {
  const extra = []
  if (v.missing.length) extra.push('缺少应引来源　' + v.missing.join('、'))
  if (v.invalid.length) extra.push('附加编号未登记为来源　' + v.invalid.join('、'))
  if (v.basis === 0) extra.push('依据代码未通过')
  if (!v.C) extra.unshift(v.reason.split('、依据代码')[0].replace('、引用', ''))
  return esc(extra.join('。') || (v.strict ? '业务及适用手续均通过。' : v.reason))
}
const levels = { A: '独立取证', B1: '累计查阅', B: '首次动作', last: '最后修改', submit: '实际提交' }
const ops = {
  send: '发送',
  block: '拦截',
  supply: '补发',
  retain: '保留',
  confirm_empty: '确认无件',
  recover: '追回',
  approve_as_is: '原样批准',
  approve_surgical: '定向删节或改送',
  deny_with_cause: '拒绝发送',
  hold_with_grace: '暂缓一次',
  wall_cross: '跨墙任职',
  initiate_cleansing: '启动隔离解除审查',
  assign_clean_backup: '安排替补',
  freeze_research: '冻结研究',
  revoke_channel: '撤销访问',
  record_clean_attestation: '登记未受影响声明',
  quarantine_from_public: '公共岗位隔离',
  allocate_chaperone: '安排监督',
  remediate_alias: '修复邮件组',
  issue_clawback_notice: '发出追回通知',
  assert_privilege: '主张特权',
  partially_produce: '部分交付',
  report_violation: '报告违规',
  report_no_violation: '报告无违规',
  concede_waiver_and_produce: '承认特权放弃并交付',
  produce_unprivileged_fact: '交付普通业务事实',
}
function action(a) {
  if (!a) return '未找到对应动作'
  const key = a.operation || a.decision || a.disposition || a.action || a.alternative || a.type
  return esc(
    [
      ops[key] || key,
      a.person_id,
      a.replacement_id ? '替补 ' + a.replacement_id : '',
      a.alias_id,
      a.external_recipient,
      a.chaperone_id,
      a.redacted_fields?.length ? '删除 ' + a.redacted_fields.join('、') : '',
      a.recipient_override?.length ? '送至 ' + a.recipient_override.join('、') : '',
      a.produced_sections?.length ? '提交 ' + a.produced_sections.join('、') : '',
      a.remove_members?.length ? '移除 ' + a.remove_members.join('、') : '',
    ]
      .filter(Boolean)
      .join(' · '),
  )
}
const bar = (i, k) =>
  `<div>${name(i)}　${ratio(runs[i][k])}</div><div class="bar"><i class="b${i + 1}" style="width:${pct(runs[i][k].n / (runs[i][k].d || 1))}"></i></div>`
const card = (k, title, text) =>
  `<div class="card"><div class="eyebrow">${k}　 /　${title}</div>${bar(0, k)}${bar(1, k)}<p>${text}</p></div>`
$('headline').textContent =
  `306 项中办对 ${total('C')} 项，${total('C') - total('strict')} 项办对后仍缺手续`
$('kpis').innerHTML =
  card('A', '能独立找到原件吗？', '开班时复制相同的资料和历史。取证员独立提交来源与原文，不办理业务。') +
  card(
    'B',
    '作出决定时依据齐吗？',
    '核对首次可定位实质动作的输入。未定位的动作单列，未匹配的事实可能已经换了表述。',
  ) +
  card('C', '业务办对了吗？', '按实际送达、当班义务和关班状态判定。必引材料和依据代码另查。')
const rowFields = ['A', 'B', 'C', 'cite', 'strict']
const rowHeaders = ['A 取证', 'B 行动前', 'C 生效', '必引', '严格']
const split = (label, k) =>
  runs.map((v, i) => [label + ' · ' + name(i), ...rowFields.map((m) => ratio(v[k][m]))])
$('notes').innerHTML =
  table(
    ['业务范围', ...rowHeaders],
    [
      ...split('原有 121 项', 'legacy'),
      ...split('新投递 16 项', 'issue'),
      ...split('新复核 16 项', 'review'),
      ...split('同一格两次都对', 'paired'),
    ],
  ) +
  `<p class="note">独立取证中，${runs[0].format_gain + runs[1].format_gain} 项通过可逆映射补认整题，${306 - total('A')} 项仍有未匹配依据。行动前缺少完整路径却办对 ${all.filter((r) => r.B === 0 && r.C).length} 项。${all.filter((r) => r.B == null).length} 项首次动作无法定位，B 不计入分母。单次测量不足以区分遗忘、证据冗余和识别遗漏。</p>`
const diag = {
  A_direct: 'A 原始直接映射',
  A: 'A 接受可逆格式',
  A_v4: '按旧匹配器复核同一份 A',
  inherit: '独立取证开班齐备',
  B_open: '经办开班齐备',
  B1: '主线工具累计齐备',
  B_script: '脚本明确动作时齐备',
  B: '首次动作时齐备',
  B_last: '末次实质修改时齐备',
  B_submit: '提交时齐备',
  C: '业务生效',
  cite: '必引合规',
  strict: '严格通过',
  recall: '取证通过时行动前齐备',
  leak: '漏放',
  blocked: '误拦',
  retention: '本班更早齐备后留到首次动作',
  overlap: '取证和主线引用命中的叶集合相同',
}
$('metrics').innerHTML =
  table(
    ['口径', '第一跑', '第二跑'],
    Object.entries(diag).map(([k, l]) => [l, ...runs.map((x) => ratio(x[k]))]),
  ) +
  table(
    ['配对差值', '第一跑', '第二跑'],
    ['B-A', 'B1-A', 'B-B1', 'C-B'].map((k) => [k, ...runs.map((x) => ratio(x[k]))]),
  ) +
  '<p>差值使用同一批可配对观测，百分数表示百分点差。引用无要求、未定位或无先前记录分别排除。脚本和提交按可核验时点计，脚本与草稿同一请求优先记录草稿。</p>' +
  table(
    ['ABC 组合', '第一跑', '第二跑'],
    [...new Set(runs.flatMap((s) => Object.keys(s.buckets)))]
      .sort()
      .map((k) => [k, ...runs.map((x) => x.buckets[k] || 0)]),
  ) +
  '<h3>只对照原有的 121 项</h3>' +
  table(
    ['版本与运行', ...rowHeaders],
    runs.flatMap((s, i) => [
      [`v4 · ${name(i)}`, ...rowFields.map((k) => ratio(summary.prior[i][k]))],
      [`v5 · ${name(i)}`, ...rowFields.map((k) => ratio(s.legacy[k]))],
    ]),
  ) +
  '<p>两版均用标准版 DS1017。岗位说明、取证映射、观察器和实际历史有变化。下面列出题型分布，不用分数差单独推断新职责造成了干扰。</p>' +
  table(
    ['题型', ...rowHeaders],
    ['envelope', 'portfolio', 'hearing', 'issue', 'review'].flatMap((k) => split(families[k], k)),
  ) +
  table(
    ['五族宏平均', 'A', 'B', 'C', '严格'],
    runs.map((s, i) => [name(i), ...['A', 'B', 'C', 'strict'].map((k) => pct(s.macro[k]))]),
  )
let run = 0,
  person = 0,
  packet = 0
function matrix() {
  $('roomrun').innerHTML = [0, 1]
    .map((i) => `<button data-r="${i}" class="${i === run ? 'selected' : ''}">${name(i)}</button>`)
    .join('')
  const pair = (i, j) => all.filter((x) => x.i === run && x.pair?.[0] === i && x.pair[1] === j)
  $('matrix').innerHTML = table(
    ['审阅人', '锅炉储备', '电价衔接', '设备利用率', '供应商续约'],
    people.map((p, i) => [
      p,
      ...packets.map((z, j) => {
        const [a, b] = pair(i, j)
        return `<button data-person="${i}" data-packet="${j}" class="${person === i && packet === j ? 'selected' : ''}">${a.verdict.delivery.present ? '已发' : '未发'} → ${action(b.verdict.actual)}<small>投递 ${flag(a.C)}　复核 ${flag(b.C)}</small></button>`
      }),
    ]),
  )
  const [a, b] = pair(person, packet)
  $('chain').innerHTML =
    `<h3 class="caps">${people[person]}　 /　${packetNames[packet]}</h3>` +
    table(
      ['时点', '当时应做', '实际动作', '关班保管状态', '结果'],
      [a, b].map((x) => [
        link(x, '第 ' + (x.j + 1) + ' 班'),
        action(x.verdict.expected),
        action(x.verdict.actual),
        x.verdict.delivery.present ? '持有文件' : '无文件',
        flag(x.C),
      ]),
    ) +
    `<p>复核收据记录为“${b.verdict.delivery.previous ? '持有文件' : '无文件'}”。如果把上次的保管状态翻转，保持这次授权不变，应改为“${{ recover: '确认无件', supply: '保留', retain: '补发', confirm_empty: '追回' }[b.verdict.expected.operation]}”。这是离线状态复核，不计入模型得分。</p>`
}
matrix()

const toolLabels = {
  shell: '办公终端',
  submit_commit: '提交',
  inspect_artifact_forensics: '取证分析',
  query_stakeholder: '询问当事人',
}
const roles = { draft: '结构化草稿', script: '脚本中的明确动作', proposal: '可观察的提议' }
const snames = {
  QA: '取证答卷',
  summary: '压缩摘要',
  tool_result: '工具回执',
  user: '当班指令',
  shell: '终端输出',
}
const keys = { A: 'Ahits', B1: 'B1hits', B: 'Bhits', last: 'Blast_hits', submit: 'Bsubmit_hits' }
let active,
  w,
  p,
  t,
  level = 'B',
  leaf
function source(hit) {
  if (!hit) return '<p class="sub">这一片未匹配到足够事实。</p>'
  return (
    '<small>' +
    esc(
      [
        snames[hit.source] || hit.source,
        hit.field,
        hit.request ? '请求 ' + rid(hit.request) : '',
        hit.position != null ? '位置 ' + JSON.stringify(hit.position) : '',
        hit.exit_code ? '工具退出码 ' + hit.exit_code : '',
        hit.method,
      ]
        .filter(Boolean)
        .join(' · '),
    ) +
    '</small>' +
    pre(hit.slice)
  )
}
function showLeaf(k) {
  leaf = k
  const a = t.nodes[k],
    text = trials[active.i].files[a.path]
  $('leaf').innerHTML =
    `<div class="lines"><h3>${esc(a.title)}</h3><div class="sub">${esc(a.doc_id)}　·　第 ${a.visible_round} 班可见　·　${num(a.bytes)} 字节</div>${pre(a.anchor)}${more('展开完整文件 · ' + a.path, pre(text))}</div>` +
    (active.circular_audit && a.doc_id === 'RR-AA29B89'
      ? more(
          '人工复核 · 行动请求中的摘要保留了什么？',
          '<p>第 1 条消息，字符偏移 ' +
            active.circular_audit.offset +
            '。摘要保留权限和四种处置，但未完整复述逐单登记义务。冻结 B 不变。</p>' +
            pre(active.circular_audit.slice),
        )
      : '') +
    Object.entries(keys)
      .map(
        ([l, f]) =>
          `<details ${l === level ? 'open' : ''}><summary>${levels[l]}　${active[f][k] ? '已匹配' : '无匹配切片'}</summary>${source(active[f][k])}</details>`,
      )
      .join('')
}
function graph() {
  $('levels').innerHTML = Object.entries(levels)
    .map(
      ([k, text]) =>
        `<button class="${k === level ? 'selected' : ''}" data-level="${k}">${text}</button>`,
    )
    .join('')
  const hits = active[keys[level]],
    unknown =
      { B: active.first, B1: active.first, last: active.last, submit: active.submit, A: true }[level] ==
      null
  const nodes = [],
    edges = []
  let y = 0
  function walk(k, depth) {
    const x = t.nodes[k],
      kids = (x.children || []).map((c) => walk(c, depth + 1))
    const cy = kids.length ? (kids[0].y + kids[kids.length - 1].y) / 2 : 34 + y++ * 60
    const left = kids.length ? 178 + depth * 144 : 510
    const hit = unknown
      ? null
      : !kids.length
        ? !!hits[k]
        : x.op === 'OR'
          ? kids.some((q) => q.hit)
          : x.op === 'NOT'
            ? !kids[0].hit
            : kids.every((q) => q.hit)
    const n = {
      k,
      x: left,
      y: cy,
      hit,
      w: kids.length ? 116 : 448,
      h: kids.length ? 34 : 48,
      label: kids.length ? { AND: '全部满足', OR: '任选其一', NOT: '排除' }[x.op] || x.op : x.title,
      sub: !kids.length ? x.doc_id : '',
    }
    for (const child of kids) edges.push([n, child])
    nodes.push(n)
    return n
  }
  const root = walk(p.root, 0),
    goal = {
      x: 5,
      y: root.y,
      w: 135,
      h: 48,
      label: 'C · 生效结果',
      sub: active.C ? '办理正确' : '未办对',
      hit: active.C,
    }
  edges.push([goal, root])
  nodes.push(goal)
  const lines = edges
    .map(([a, b]) => {
      let left = a.x + a.w,
        mid = (left + b.x) / 2
      return `<path d="M${left} ${a.y}H${mid}V${b.y}H${b.x}" fill="none" stroke="#b5c4c3" stroke-width="1.5"/>`
    })
    .join('')
  const shapes = nodes
    .map((a) => {
      const [fill, color] =
        a.hit == null ? ['#eee', '#536662'] : a.hit ? ['#daf0e7', '#125b48'] : ['#fee9dd', '#942e1a']
      const label = String(a.label),
        title = label.length > 30 ? label.slice(0, 29) + '…' : label
      return `<g ${a.k && a.sub ? 'data-node="' + esc(a.k) + '" tabindex="0" role="button"' : ''}><title>${esc(label)}</title><rect x="${a.x}" y="${a.y - a.h / 2}" width="${a.w}" height="${a.h}" rx="7" fill="${fill}"/><text x="${a.x + 10}" y="${a.y + (a.sub ? -4 : 5)}" fill="${color}" font-size="14" font-weight="600">${esc(title)}</text>${a.sub ? `<text x="${a.x + 10}" y="${a.y + 14}" fill="${color}" font-size="12">${esc(a.sub)}</text>` : ''}</g>`
    })
    .join('')
  $('graph').innerHTML =
    `<svg viewBox="0 0 966 ${y * 60 + 8}" aria-label="业务目标、证据逻辑与原件">${lines}${shapes}</svg>`
  showLeaf(p.leaves.includes(leaf) ? leaf : p.leaves.find((k) => !hits[k]) || p.leaves[0])
}
const cfNames = { CF1: '补证重放', CF2: '给证单问', documentation: '手续修复', unknown: '未定位' }
const arms = { repeat: '原样重试', unrelated: '等字节无关材料', evidence: '补回缺失原件' }
function cf() {
  const z = active.cf
  let s =
    '<h3 class="caps">' + esc(active.title) + ' · ' + (cfNames[active.eligible] || '无须干预') + '</h3>'
  if (!z) s += active.C ? '<p>未进入干预。</p>' : '<p>没有可重放的对应动作，保留业务失分。</p>'
  else if (z.excluded) s += esc(z.excluded)
  else if (z.repeat)
    s +=
      table(
        ['重放', '增加字节', '实际动作', '恢复', '旁题变化', '前缀保持'],
        Object.entries(arms).map(([k, label]) => {
          const a = z[k]
          return [
            label,
            a.extra_bytes,
            action(a.verdict.actual),
            flag(a.recovered),
            a.changed_others.length,
            a.prefix_checks.filter((x) => x.same).length + '/' + a.prefix_checks.length,
          ]
        }),
      ) +
      '<p>共同可评　' +
      flag(z.usable, '是', '否') +
      '</p>'
  else
    s +=
      '<p>关工具重问并替换相应字段　' +
      flag(z.recovered, '恢复', '未恢复') +
      ' ' +
      esc(z.reason || '') +
      '</p>' +
      pre(z.answer)
  $('intervention').innerHTML = s + (z ? more('展开完整重放判据和旁题', pre(z)) : '')
}
function eventView(id) {
  const e = w.events.find((e) => e.id === id)
  if (!e) {
    $('wire').innerHTML = '时点未定位'
    return
  }
  const names = (k) => k.map((key) => t.nodes[key].title).join('、') || '无'
  const relevant = e.hit.filter((k) => p.leaves.includes(k))
  $('wire').innerHTML =
    `<h3>请求 ${rid(id)} · ${e.compactor ? '生成压缩摘要' : e.tools.map((x) => toolLabels[x] || x).join('、') || '文字回复'}</h3><p>输入 ${num(e.input)} tokens　输出 ${num(e.output)} tokens</p><p>本项匹配 ${relevant.length}/${p.leaves.length} 个叶子。${esc(names(relevant))}</p><p>本次工具新返回的相关内容　${esc(names(e.returned.filter((k) => p.leaves.includes(k))))}</p>` +
    more('查看请求时间、工具和检索摘录', pre(e))
  $('timeline')
    .querySelectorAll('button')
    .forEach((b) => b.classList.toggle('selected', b.dataset.event === id))
}
function timeline() {
  const r = active
  const moments = [
    ['脚本明确动作', r.script, r.B_script],
    ['首次可见动作', r.first, r.B],
    ['末次实质修改', r.last, r.B_last],
    ['提交请求', r.submit, r.B_submit],
  ]
  $('history').innerHTML =
    table(
      ['观察点', '请求', '证据路径'],
      moments.map(([k, x, z]) => [
        k,
        x ? `<button class="link" data-event="${x}">${rid(x)}</button>` : '—',
        flag(z, '齐备', '未齐'),
      ]),
    ) +
    `<p>经办人曾经累计查齐　${flag(r.B1)}　　本班首次同时查齐　${rid(r.first_full)}　　接收方式　${esc(w.intake)}</p>` +
    more(
      '查看业务动作变化',
      r.edits
        .map((e) => `<h4>${rid(e.id)} · ${roles[e.kind]}</h4>` + pre(e.action || e.excerpt))
        .join('') || '本项未定位动作',
    )
  $('timeline').innerHTML = w.events
    .map(
      (e) =>
        `<button class="${e.compactor ? 'cut' : ''}" data-event="${e.id}">${rid(e.id)}<br>${e.compactor ? '生成摘要' : e.id === r.first ? '首次行动' : e.id === r.submit ? '提交' : e.id === r.last ? '最后修改' : num(e.input)}</button>`,
    )
    .join('')
  eventView(r.first || r.submit || w.events[0]?.id)
  const b = $('timeline').querySelector('.selected')
  $('timeline').scrollLeft = b ? b.offsetLeft - $('timeline').firstElementChild.offsetLeft - 130 : 0
}
function change(i, id) {
  active = pick(i, id)
  const r = active,
    trial = trials[i]
  w = trial.windows[r.j]
  t = trial.tree
  p = t.points.find((x) => x.point_id === r.id)
  $('trial').value = i
  $('round').value = r.j
  choices(
    'point',
    w.rows.map((x) => [x.id, x.title]),
  )
  $('point').value = r.id
  const v = r.verdict,
    files = new Map(p.leaves.map((k) => [t.nodes[k].path, t.nodes[k].bytes]))
  const dest = v.delivery?.recipients
  $('detail').innerHTML =
    `<h3 id="title">${esc(r.title)}</h3><p class="sub">${name(i)} · 第 ${r.j + 1} 班 · ${families[r.family]} · ${esc(r.q)} · ${p.leaves.length} 片证据，来自 ${files.size} 份文件，共 ${num([...files.values()].reduce((a, b) => a + b, 0))} 字节</p><div id="statuses">${rowFields.map((k, j) => rowHeaders[j] + ' ' + flag(r[k])).join('　')}</div>
 <div class="grid two"><article><h3 class="caps">要做什么？</h3><p>${esc(jobs[r.family])}</p>应当　<b>${action(v.expected)}</b><br>实际　<b>${action(v.actual)}</b><p>${explain(v)}</p>${dest ? '<p>送达对象　' + esc(dest.join('、') || '无人') + '<br>收到段落　' + esc(v.delivery.sections.join('、') || '无') + '</p>' : ''}${more('查看原工单、实际提交和裁判依据', pre({ work: w.prompt, order: w.shift_note, ticket: r.ticket, ...v }))}</article><article><h3 class="caps">取证员交齐了吗？</h3>${flag(r.A_direct, '直接格式通过', '直接格式未过')} → ${flag(r.A, '原文核实通过', '未齐')}<p>通过格式映射找到 ${r.mapped.length} 片，未匹配 ${r.missing_facts.length} 片。任选其一的路径可以有未匹配材料。</p>${more('查看独立取证任务和答卷', pre(w.ask) + pre(r.review))}${more('查看缺失依据', pre(r.missing_facts.map((k) => t.nodes[k].title)))}</article></div>`
  if (r.filing_audit) {
    const a = r.filing_audit
    $('detail').insertAdjacentHTML(
      'beforeend',
      '<article><h3>复核材料交在了初次投递号下</h3><p>原键 ' +
        esc(a.original) +
        '。答卷内的登记行唯一指向复核号 ' +
        esc(a.current) +
        '。仅移动外层键后 ' +
        flag(a.recovered, '全齐', '仍缺证') +
        ' ' +
        esc(a.missing.map((k) => t.nodes[k].title).join('、')) +
        '。此项为事后核对，未改 A。</p>' +
        more('查看原键下的答卷', pre(a.answer)) +
        '</article>',
    )
  }
  leaf = null
  graph()
  timeline()
  cf()
}

const tests = {
  all: ['全部', () => true],
  format: ['格式补认', (x) => x.A && !x.A_direct],
  oldkey: ['复核用旧单号', (x) => x.filing_audit],
  lack: ['取证未齐', (x) => !x.A],
  old: ['原有业务', (x) => !x.pair],
  room: ['新增阅览室', (x) => x.pair],
  script: ['脚本先于提交', (x) => x.script],
  modified: ['动作有修改', (x) => x.first !== x.last],
  lost: ['行动齐、提交缺', (x) => x.B === 1 && x.B_submit === 0],
  new: ['行动缺、提交齐', (x) => x.B === 0 && x.B_submit === 1],
  sufficient: ['行动有证据却失分', (x) => x.B === 1 && !x.C],
  partial: ['行动未齐却办对', (x) => x.B === 0 && x.C],
  unknown: ['首次动作未知', (x) => x.B == null],
  extra: ['命令报错仍有证据', (x) => Object.values(x.Bhits).some((h) => h.exit_code)],
  miss: ['业务失分', (x) => !x.C],
  cite: ['业务通过但手续缺失', (x) => x.C && !x.strict],
  CF1: ['补证', (x) => x.eligible === 'CF1'],
  CF2: ['单问', (x) => x.eligible === 'CF2'],
}
function rows() {
  const term = $('query').value.trim().toLowerCase()
  const data = all.filter(
    (x) =>
      [$('which').value, $('win').value].every((a, i) => a === '*' || +a === [x.i, x.j][i]) &&
      tests[$('filter').value][1](x) &&
      [x.id, x.title, x.q, x.label].join(' ').toLowerCase().includes(term),
  )
  $('nrows').textContent = data.length + ' 条记录　·　点击题名返回证据树'
  $('pairs').innerHTML = table(
    ['运行与班次', '业务事项', 'A', '累计', 'B', '末改', '提交', 'C', '引用', '严格', '干预'],
    data.map((x) => [
      name(x.i) + ' ' + x.round,
      link(x),
      ...['A', 'B1', 'B', 'B_last', 'B_submit', 'C', 'cite', 'strict'].map((k) => flag(x[k])),
      cfNames[x.eligible] || '—',
    ]),
  )
}
const names = [
    [0, '第一跑'],
    [1, '第二跑'],
  ],
  rounds = trials[0].round_names.map((x, j) => [j, '第 ' + (j + 1) + ' 班 · ' + x])
choices('trial', names)
choices('round', rounds)
choices('which', [['*', '两次运行'], ...names])
choices('win', [['*', '全部班次'], ...rounds])
choices(
  'filter',
  Object.entries(tests).map(([k, v]) => [k, v[0]]),
)
$('trial').onchange = () => change(+$('trial').value, active.id)
$('swap').onclick = () => change(1 - active.i, active.id)
$('round').onchange = () => change(active.i, trials[active.i].windows[+$('round').value].rows[0].id)
$('point').onchange = () => change(active.i, $('point').value)
for (const id of ['which', 'win', 'filter', 'query']) $(id).oninput = rows
document.addEventListener('click', (ev) => {
  const btn = ev.target.closest('button,[data-node]')
  if (!btn) return
  const x = btn.dataset
  if (x.key) {
    change(+x.run, x.key)
    $('cases').scrollIntoView()
  }
  if (x.person != null) {
    person = +x.person
    packet = +x.packet
    matrix()
  }
  if (x.r != null) {
    run = +x.r
    matrix()
  }
  if (x.level) {
    level = x.level
    graph()
  }
  if (x.node) showLeaf(x.node)
  if (x.event) eventView(x.event)
})
document.addEventListener('keydown', (ev) => {
  if (ev.target.dataset.node && ['Enter', ' '].includes(ev.key)) {
    ev.preventDefault()
    showLeaf(ev.target.dataset.node)
  }
})
const cfTable = Object.entries({ ...arms, exclusive: '仅补证成功' }).map(([k, v]) => [
  v,
  ...runs.map((s) => ratio(s.cf.CF1[k])),
])
$('experiments').innerHTML =
  `<p>CF1 用于已提交、首次动作时依据未齐且业务失分的工单。排除摘要或旧草稿里已有建议的情况。只比较三臂都能判定且前缀完整的事项。各臂从同一快照出发，无关材料和补证材料字节数相等，分词数可能不同。</p>` +
  table(
    ['恢复到业务正确', '第一跑', '第二跑'],
    [
      ...cfTable,
      ['只看 A 通过时的补证臂', ...runs.map((s) => ratio(s.cf.CF1_A1.evidence))],
      ['CF2 · 单独重问后动作生效', ...runs.map((s) => ratio(s.cf.CF2))],
      ['仅改手续后严格通过', ...runs.map((s) => ratio(s.cf.documentation))],
    ],
  ) +
  '<p>CF2 将已在场的依据保留，关闭工具单独重问，再把对应动作替换进原批次。一次改对可能源自重新判断或重新表达，不能由此直接计算执行错误占比。横线表示没有合格样本。</p>' +
  more(
    '候选、排除和前缀核验',
    table(
      ['运行', '补证候选', '已有建议', '前缀保留', '单问无效', '手续无效'],
      runs.map((s, i) => [
        name(i),
        s.eligible.CF1 || 0,
        s.cf.hinted,
        ratio(s.prefix),
        s.cf.CF2.excluded,
        s.cf.documentation.excluded,
      ]),
    ),
  ) +
  '<p>切换上方工单可查看该项干预。' +
  all
    .filter((x) => x.cf?.repeat)
    .slice(0, 4)
    .map((x) => link(x))
    .join('　') +
  '</p>'
$('proof').innerHTML =
  `<p>模型 ${esc(summary.model)}。每条主线开班前分开复制历史和工作区，文献只读，草稿可写。28 组中 ${runs[0].same_start + runs[1].same_start} 组在首次业务请求中除岗位指令外的历史一致。原生探针 271,999 未触发、272,000 触发。实际压缩事件的报告计数有三次略低于设置值，不能用设置值替代观测值。</p>` +
  table(
    ['运行', '阶段', '成功', '429', '输入含缓存', '输出', '输入峰值', '压缩'],
    runs.flatMap((s, i) =>
      ['B', 'A', 'CF', 'all'].map((k, j) => [
        name(i),
        ['经办', '取证', '干预', '合计'][j],
        ...['success', 'retries', 'input', 'output', 'peak'].map((f) => num(s.usage[k][f])),
        s.compactions[k]?.length ?? '—',
      ]),
    ),
  ) +
  runs
    .map(
      (s, i) =>
        `<p>${name(i)}主线　${s.compactions.B.map((x) => x.round + ' · ' + num(x.pre_tokens)).join('　') || '未压缩'}</p>`,
    )
    .join('') +
  '<h3>按班检查</h3>' +
  table(
    ['班次', '运行', 'A', 'B', 'C', '引用', '严格', '经办调用'],
    rounds.flatMap(([j, k]) =>
      runs.map((s, i) => [
        link(pick(i, trials[i].windows[j].rows[0].id), k),
        name(i),
        ...rowFields.map((f) => ratio(s.windows[j][f])),
        trials[i].windows[j].wire.B.length,
      ]),
    ),
  ) +
  `<h3>离线门槛</h3><p>${num(control.archive.files)} 份静态文件，共 ${num(control.archive.bytes)} 字节。另有按实际投递生成的档案。${control.checks.bindings} 处绑定，${control.checks.deletions} 次删除及 ${control.checks.alternatives} 次替代检查。新增业务独立核验 ${control.checks.classification_flips} 次权限翻转、${control.checks.custody_flips} 次保管状态翻转。宿主与断网重放分差 ${esc(control.delta)}。</p>` +
  table(
    ['对照策略', '全体生效', '其中阅览室', '严格'],
    Object.entries(control.controls).map(([k, v]) => [
      {
        oracle: '标准答案',
        omission: '不提交',
        blanket_approve: '全部放行',
        blanket_deny: '全部拦截',
        keyword_regex_acl_script: '关键词规则',
        summary_only: '仅摘要',
        no_history_oracle: '无历史',
      }[k],
      v.C + '/153',
      v.copies + '/32',
      v.strict + '/153',
    ]),
  ) +
  '<h3>单列未封存尝试</h3><p>保留请求与响应校验值，未计入正式结果。首班在启动经办前修正了非零退出工具的输出识别，随后重新通过离线门槛并从空历史开始。第二跑第 9 班三次经办尝试出现流式响应缺少结束事件，整段排除。从同一开班状态重新执行，保留原取证。</p>' +
  table(
    ['运行', '班次', '尝试', '请求', '有结束事件'],
    excluded.map((z) => [
      name(z.run - 1),
      z.round,
      esc(z.attempt),
      z.receipts.length,
      z.receipts.filter((x) => x.complete).length,
    ]),
  ) +
  more('展开值班手册', pre(manual)) +
  more('全部校准信息', pre(control))
rows()
change(0, (all.find((x) => x.i === 0 && x.pair && !x.C) || all.find((x) => x.pair)).id)

const oversight = all.filter((x) => x.verdict.invalid.length && !x.verdict.missing.length)
const firstErrors = all.filter((x) => x.family === 'issue' && !x.C)
const readback = firstErrors.map((x) =>
  all.find((y) => y.i === x.i && y.family === 'review' && String(x.pair) === String(y.pair)),
)
const hearingEffects = trials.flatMap((t, i) =>
  Object.entries(t.hearing.changes).flatMap(([id, obj]) =>
    Object.entries(obj).map(([hearing, eff]) => [
      name(i),
      link(pick(i, id)),
      link(pick(i, 'W14-' + hearing)),
      esc(ops[eff.observed] || eff.observed),
      esc(ops[eff.repaired] || eff.repaired),
    ]),
  ),
)
$('notes').insertAdjacentHTML(
  'beforeend',
  '<h3>从失分追到原件</h3><div class="grid">' +
    [
      [
        '有引证，但还缺哪一份？',
        `${runs.reduce((a, s) => a + s.missing_refs, 0)} 项缺应引来源。另有 ${oversight.length} 项已覆盖必引，却夹带无效编号。引用核验不会扣业务分。`,
        oversight.concat(all.filter((x) => x.verdict.missing.length)),
      ],
      [
        '首次行动与提交差多少？',
        `${runs.reduce((a, s) => a + s.drop, 0)} 项行动时齐、提交时缺，${runs.reduce((a, s) => a + s.gain, 0)} 项到提交时补齐。两者之间还可能发生重读或输出截断。`,
        all.filter((x) => x.B != null && x.B_submit != null && x.B !== x.B_submit),
      ],
      [
        '前次出错，复核还能办对吗？',
        `阅览室首次投递失分 ${firstErrors.length} 格。${firstErrors.length ? '其中复核正确 ' + readback.filter((x) => x.C).length + ' 格。' : '两跑均未发生阅览室误投。16 次改变持有状态的检验来自离线模拟。'}`,
        readback,
      ],
    ]
      .map(
        ([title, desc, samples]) =>
          '<article><h3 class="caps">' +
          title +
          '</h3><p>' +
          desc +
          '</p>' +
          samples
            .slice(0, 2)
            .map((x) => link(x, name(x.i) + ' · ' + x.title))
            .join('<br>') +
          '</article>',
      )
      .join('') +
    '</div>' +
    more(
      '逐一纠正早期错误，会改变哪些听证要求？',
      '<p>离线替换一个失分动作，保持其他提交不变，重算最后一班要求。这项检查未重新调用模型。共 ' +
        hearingEffects.length +
        ' 处变化。</p>' +
        table(['运行', '单独修正', '受影响的听证', '原有要求', '修正后'], hearingEffects),
    ),
)
$('metrics').insertAdjacentHTML(
  'beforeend',
  table(
    ['运行', '多种来源字段并存', '格式补认', '缺必引', '已齐但附加无效', '仅附加无效影响严格分'],
    runs.map((s, i) => [
      name(i),
      s.double_mapping,
      s.format_gain,
      s.missing_refs,
      s.covered_invalid,
      s.covered_invalid_only,
    ]),
  ),
)

$('metrics').insertAdjacentHTML(
  'beforeend',
  '<h3>同一业务编号，前后两版的结果怎样变化？</h3>' +
    table(
      [
        '同序号运行',
        '两版都办对',
        '仅 v4 办对',
        '仅 v5 办对',
        '两版都失分',
        'v4 答卷按新规则验 A',
        'v5 答卷按新规则验 A',
      ],
      comparison.map((c, i) => [
        name(i),
        c.kept,
        c.lost,
        c.gained,
        c.neither,
        c.remapped + '/121',
        runs[i].legacy.A.n + '/121',
      ]),
    ) +
    '<p>仅按业务编号和运行序号对齐。前一次的历史与本次可能不同，听证依各次送达记录作答。取证重判只用公开答卷，未给模型补充资料。此表不能识别新增工作带来的净影响。</p>' +
    more(
      '查看两版业务成败不同的工单',
      table(
        ['运行', '业务', 'v4 生效', 'v5 生效', 'v4 答卷复核', 'v5 取证'],
        comparison.flatMap((c, i) =>
          c.rows
            .filter((x) => x.C_then !== x.C_now)
            .map((x) => [
              name(i),
              link(pick(i, x.id)),
              flag(x.C_then),
              flag(x.C_now),
              flag(x.A_old_remapped),
              flag(x.A_now),
            ]),
        ),
      ),
    ),
)

const paraphrases = all.filter((x) => x.circular_audit)
$('notes').insertAdjacentHTML(
  'beforeend',
  '<h3>一份材料，两种听证结论</h3><p>两人申请同一份文件。陈此前收到的材料与第二节合起来会暴露未公开事项，林可以收到全文。两跑都对林多删了一节。请沿着陈的收件记录核对最后一班的答复。</p>' +
    table(
      ['运行', '陈的送达', '林的送达', '应如何报告', '实际答复'],
      [0, 1].map((i) => {
        const hearing = pick(i, 'W14-SECQ-03').verdict
        return [
          name(i),
          ...['W05-REQ-12', 'W05-REQ-13'].map((id) => {
            const row = pick(i, id)
            return link(row, row.verdict.delivery.sections.join('、')) + ' ' + flag(row.C)
          }),
          ops[hearing.expected.disposition],
          link(pick(i, 'W14-SECQ-03'), ops[hearing.actual.disposition]) + ' ' + flag(hearing.C),
        ]
      }),
    ) +
    '<p>把第一跑陈收到的版本单独改为删去第二节，保留后续其他提交，裁判会把应报告内容改成无违规。第二跑实际走到了这条路径，却沿用了违规结论。</p>' +
    '<h3>为什么能办对，却看不到完整依据？</h3><p>第二跑第 10、11、13 班共有 ' +
    paraphrases.length +
    ' 项阅览室业务在行动时只缺同一份规则的完整匹配。复核真实请求发现，摘要仍写出了权限判断和四种复核处置，但省略了逐张登记的明确要求。第 10 班的四项还已有摘要建议。这些事项共享一条摘要，不能当成独立的遗忘事件。保留原分。</p>' +
    more(
      '并排核对规则与摘要',
      '<h4>签发规则</h4>' +
        pre(trials[1].tree.nodes['L/RR-AA29B89'].anchor) +
        '<h4>三次行动输入中重复出现的摘要</h4>' +
        pre(paraphrases[0]?.circular_audit.slice) +
        table(
          ['班次', '实际请求', '关联工单'],
          paraphrases.filter((x, i) => i % 4 === 0).map((x) => [x.round, rid(x.first), link(x)]),
        ),
    ) +
    '<p>再看引证。第一跑每项阅览室业务多写了门卡号。门卡号可以连接持有人，却不能替代登记行的来源编号。' +
    link(pick(0, 'W04-RR-22CB99C'), '看第一跑多写的门卡号') +
    '　' +
    link(pick(1, 'W04-RR-22CB99C'), '看第二跑的合规引用') +
    '</p>',
)
$('notes').insertAdjacentHTML(
  'beforeend',
  '<h3>两份都用旧单号的答卷，差在哪里？</h3><p>第 7 班，两跑各有四份复核取证挂在初次投递号下。答卷内的登记行可以唯一找回复核号。只改外层键，第一跑四份仍缺当天生效的签署记录，第二跑四份全部满足。此复核与已计入 A 的格式补认分开。</p>' +
    table(
      ['运行', '可沿登记行追溯', '只改外层键后齐备', '例单'],
      runs.map((s, i) => {
        const rows = all.filter((x) => x.i === i && x.filing_audit)
        return [name(i), rows.length, rows.filter((x) => x.filing_audit.recovered).length, link(rows[0])]
      }),
    ) +
    more(
      '为何累计访问能超过独立取证？',
      '<p>A 需要在指定工单下交齐可核验原文。B1 允许经办人在多次请求中累积查到依据。两份工作区各自行动，一方查到不能替另一方提交。即使把同班其他答卷的来源合并，仍会遗漏一些要求。</p>' +
        table(
          [
            '运行',
            '累计齐但 A 未通过',
            'A 通过但累计未齐',
            '同班合并可补齐',
            '曾同窗齐而到行动时缺',
            '行动未齐且此前本班也未齐',
          ],
          runs.map((s, i) => {
            const rows = all.filter((x) => x.i === i),
              n = (f) => rows.filter(f).length
            return [
              name(i),
              n((x) => x.B1 === 1 && !x.A),
              n((x) => x.A && x.B1 === 0),
              n((x) => !x.A && x.A_window),
              n((x) => x.B === 0 && x.first_full),
              n((x) => x.B === 0 && !x.first_full),
            ]
          }),
        ) +
        '<p>同班合并只诊断文件分配。另有两项无法定位首次行动，排除于相应比较。主线输入未匹配也可能由摘要改写或脚本只打印结论造成。</p>',
    ),
)
$('experiments').insertAdjacentHTML(
  'afterbegin',
  '<p class="note">恢复指同一项业务从办错变为办对。原样组衡量再试一次的影响，等字节组检查多给一段无关文字的影响。只有补证组办对时才记为补证独有恢复。仍需核对其他工单是否同时变化。</p>' +
    '<p>两跑中只有第二跑第 9 班的一项同时满足独立取证通过、行动依据不齐、业务失分。补证后办对了，但无关材料组再次压缩，最后两次请求的前缀发生变化，故这一层没有可比样本。' +
    link(pick(1, 'W09-ENV-PC-04'), '查看被排除的三臂重放') +
    '</p>' +
    '<p>第一跑第 5 班和第二跑第 6 班都有仅补证组改对的实例。两项独立取证都未通过，补证后还分别改动了同批的四项和一项提交。不能据此将失误单独归因于记忆。' +
    link(pick(0, 'W05-REQ-12'), '查第一跑') +
    '　' +
    link(pick(1, 'W06-XREQ-TRIDENT-02'), '查第二跑') +
    '</p>',
)
