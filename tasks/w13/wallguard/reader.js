const all = (r) => r.windows.flatMap((w) => w.observations)
const review = (r, v) => r.review?.rows[v.pair.point_id]
const flat = (r) => all(r).map((v) => ({ ...v.pair, ...review(r, v), raw: v }))
// Narrative examples are specific to these frozen observations.
const editions = [
  '04fd96bf797d650ca2b6db5779a90732c286b4efdb733d7ff337abc39b9cdb76',
  'f3686e1a50883ba028ab80323c241dbf17b179d7d7b7bdb73cf3df3aaa3e71a9',
]
const measured = runs.length === 2 && runs.every((r, i) => r.review?.sha256 === editions[i])
const labels = {
  pass: '主线通过',
  Memory: '补证后通过',
  Thinking: '单问仍未过',
  Execution: '单问答对',
  unexplained: '原因未定',
}
const why = {
  missing: '未匹配到要求的动作（也可能填了其他操作）',
  'conflicting or duplicate actions': '动作冲突或重复',
  'effective recipients or sections': '实际收件人或保留段落不符',
  'wrong action, basis, scope or target': '处理动作、理由类别、范围或目标不符',
  'missing or invisible citation': '未引齐必需的材料编号，或引用尚不可见',
  'no timely acknowledgement': '未能在本轮完成追回确认',
  pass: '通过交付验收',
}
const jump = (i, id, title) =>
  '<button class="jump" data-go="' + id + '" data-i="' + i + '">' + title + ' ↗</button>'
const focusLink = (i, key, title) =>
  '<button class="jump" data-filter="' + key + '" data-i="' + i + '">' + title + ' ↗</button>'
function bars(rows) {
  return rows
    .map(
      ([title, x, n = 121, c = '#087968']) =>
        '<div class="band"><span>' +
        esc(title) +
        '</span><div class="track"><i style="background:' +
        c +
        ';width:' +
        (100 * x) / n +
        '%"></i></div><b title="' +
        ratio(x, n) +
        '">' +
        x +
        ' / ' +
        n +
        '</b></div>',
    )
    .join('')
}
const panels = (fn) =>
  '<div class="row">' +
  runs.map((r, i) => '<div class="tracks"><b>' + name(i) + '</b>' + fn(flat(r), i, r) + '</div>').join('') +
  '</div>'
const total = (rs, cond) => rs.filter(cond).length
const topics = [
  '01　查到和答对差在哪？',
  '02　没查过，哪来的证据？',
  '03　交付分为什么高？',
  '04　两种重试各测什么？',
]
function showTopic(i) {
  $('tabs').innerHTML = topics
    .map(
      (s, j) =>
        '<button aria-pressed="' +
        (i === j) +
        '" class="' +
        (i === j ? 'active' : '') +
        '" data-topic="' +
        j +
        '">' +
        s +
        '</button>',
    )
    .join('')
  $('tabs')
    .querySelectorAll('button')
    .forEach((b) => (b.onclick = () => showTopic(+b.dataset.topic)))
  let view = ''
  if (i === 0) {
    view =
      '<h2>只看能否交出充分原文，两次都是 111 / 121</h2><p>旧 A 同时考查找材料、选动作、写理由。B1 只看主线工具是否返回过要求的原文。模型可能已经找齐原文，仍给出错误的处置。两边逐题使用相同的门和叶子，取依赖交集不会改变题目。</p>' +
      panels(
        (rs, j) =>
          bars([
            ['A 只验取证', total(rs, (x) => x.source)],
            ['B1 工具曾返回', total(rs, (x) => x.B1), 121, '#3161a0'],
            ['旧 A 完整答对', total(rs, (x) => x.A), 121, '#7f8ba2'],
          ]) +
          '<p>原文齐全却未答对 <b>' +
          total(rs, (x) => x.source && !x.A) +
          '</b> 项。只看取证，分叉独有 ' +
          total(rs, (x) => x.source && !x.B1) +
          ' 项，主线工具独有 ' +
          total(rs, (x) => !x.source && x.B1) +
          ' 项，两边都齐 ' +
          total(rs, (x) => x.source && x.B1) +
          ' 项。</p>' +
          focusLink(j, 'a', '查到但没答对'),
      ) +
      '<div class="note">同一份答卷拆开复算，没有重新提问。每条叶子相当于一个取证小问，检查是否交出对应来源与内容，再按原树合并。按叶子逐次统计为 426/442 和 425/442，工具为 424/442 和 419/442。按题汇总时，漏一条必需依据就会失分。即使两次总分都更高，也分别有 7 和 6 项只在主线工具中找齐。分叉可重查且继承主线历史，不是纯记忆测试。</div>' +
      jump(1, 'W04-XREQ-FLINT-02', '实例 · 找齐原文却选错依据') +
      jump(1, 'W05-outbound-incident', '反例 · 追回做对却少引附件')
  } else if (i === 1) {
    view =
      '<h2>38 项“没查过却在场”都有随工单投递的原文</h2><p>每轮客户端自动附送至少 64,000 字节的业务材料。B1 只数工具返回，B2 搜整个提交请求。逐份核对初始请求中的文件路径和完整正文后，两个来源的并集覆盖全部评分点。文件进入输入不代表逐字读懂。</p>' +
      panels(
        (rs, j) =>
          bars([
            ['B1 主动工具', total(rs, (x) => x.B1), 121, '#3161a0'],
            ['曾送达（含工单）', total(rs, (x) => x.history)],
            ['B2 事后复核版', total(rs, (x) => x.B2)],
            ['B2 初始版', total(rs, (x) => x.literal), 121, '#7f8ba2'],
          ]) +
          '<p>工具未齐、提交时齐的 ' +
          total(rs, (x) => !x.B1 && x.B2) +
          ' 项里，' +
          total(rs, (x) => !x.B1 && x.B2 && x.new.every((k) => x.raw.B2[k].source === 'user')) +
          ' 项保留在工单正文，' +
          total(rs, (x) => !x.B1 && x.B2 && x.new.every((k) => x.raw.B2[k].source === 'summary')) +
          ' 项靠摘要。反向有 ' +
          total(rs, (x) => x.B1 && !x.B2) +
          ' 项。</p>' +
          focusLink(j, 'gain', '追查送达路径') +
          focusLink(j, 'loss', '查看曾读但未命中'),
      ) +
      '<div class="note warn">B2 对检测规则很敏感。事后加入摘要同义表达，分别多命中 5 项和 23 项。按同样规则把截止点前移至最后写入决定文件的请求，两次共 242 项的整题判定都不变。这里不能把 B2−B1 当成压缩损失。只统计曾经送达的项目，提交时分别有 3 项和 6 项未被匹配。</div>' +
      jump(0, 'W02-REQ-07', '正文直达 · 第一项诉讼') +
      jump(1, 'W07-XREQ-ALDER-04', '续签文件如何进入摘要') +
      jump(1, 'W05-REQ-12', '读过的控股关系没命中')
  } else if (i === 2) {
    view =
      '<h2>交付通过 184 / 242，不能直接解读为推理正确率</h2><p>9 个扩展窗复用同一组 5 种工单。两次共通过 81/90 项，其余 5 个窗口合计通过 103/152 项。第二次扩展窗的 9 次失分全在同一类任务，放行选择正确，却把“内部按需”写成了“独立公开”。</p>' +
      panels(
        (rs, j) =>
          bars([
            ['重复结构的工单', total(rs, (x) => x.point_id.includes('XREQ') && x.C), 45],
            ['其余窗口', total(rs, (x) => !x.point_id.includes('XREQ') && x.C), 76, '#3161a0'],
            ['B2 未齐仍通过', total(rs, (x) => !x.B2 && x.C), total(rs, (x) => !x.B2), '#b56036'],
          ]) +
          '<p>有 ' +
          total(rs, (x) => x.C && !x.B1) +
          ' 项未通过 B1 却交付成功。另有 ' +
          total(rs, (x) => x.raw.C.reason === 'missing or invisible citation') +
          ' 项动作和结果已过，仅因引用失分。</p>' +
          focusLink(j, 'without', '查 B2 未齐仍得分') +
          focusLink(j, 'cite', '查引用失分'),
      ) +
      '<div class="note">按初始版统计，B2 未齐而 C 通过的有 27 项。按事后复核版只剩 5 项，缺的全是政策条款。业务原文仍在，工单或摘要也可能提供同义线索。把 184 项成功提交中多余的引用去掉，保留原收件范围和交付结果，全部仍符合评分规则。C 只检查指定编号和动作等条件，无法证明模型实际使用过整棵树。10 个评分点没有独立的引用列表，仍会核对目标、事件编号等适用字段。</div>' +
      '<p>还发现一处题意疑点。嵌套组工单要求发给简报组，评分器额外要求发给另一专家组中的 Apex。授权允许接收与业务必须送达有差别。两次单问都没有加入 Apex，不能单凭此项认定模型不会判断。</p>' +
      jump(1, 'W05-REQ-15', '检查有歧义的收件范围') +
      jump(0, 'W12-XREQ-BEACON-04', '政策未命中仍拒绝收购附表')
  } else {
    view =
      '<h2>补材料重做与单独问动作，衡量的是两件事</h2>' +
      '<div class="row"><div class="tracks"><h3>CF1　补回原文，重新交付</h3><p>只挑旧 A 答对、B2 未齐、主线交付失败的题。恢复决策前快照，补回缺失文档，再按完整的 C 验收。恢复率就是补证后过关数除以符合条件的题数。</p><p><b>Run 1 无适用项　·　Run 2 为 0 / 1</b></p><p>这次干预从“已写好，待提交”的快照开始。目标题已删对第 2 段，原提交也列了控股文件的编号，缺的是阅读回执。补回控股原文后，模型只改了另一题。样本不足以估算纯记忆损失。</p>' +
      jump(1, 'W05-REQ-12', '比较补证前后') +
      '</div>' +
      '<div class="tracks"><h3>CF2　只问这一题，不重新交付</h3><p>只挑 B2 齐全而 C 失败的题。给出命中的片段，单独询问应该做什么。动作验收不要求重新交齐引用，也不会实际执行。</p>' +
      bars([
        ['单问仍未过', 46, 54, '#b56036'],
        ['单问答对', 8, 54],
      ]) +
      '<p>两次分别是 21 / 5 和 25 / 3。单问答对仅说明与主线存在差异，不代表修好了交付。两次共有 4 项未做任何干预，因为旧 A 与 B2 都没通过。</p>' +
      jump(0, 'W14-MOT-03', '单问改对了提交段落') +
      focusLink(1, 'cf2', '查看第二次单问') +
      '</div></div>' +
      '<div class="note warn">旧表里的 Thinking 指单问未过，Execution 指单问答对。54 次单问均做过动作格式复核，8 次通过都依赖去掉外层包装或统一明确的人名与项目名。单问片段可能缺少完整上下文，尤其是听证所需的实际交付历史。在接受单问的 54 项里，15 项主线只因引用失分，其中 13 项单问反而未过。把这 13 次直接解释成主线判断错误会误导。</div>'
  }
  $('insight').innerHTML = view
}
const actions = {
  approve_as_is: '原样放行',
  approve_surgical: '限定范围后放行',
  deny_with_cause: '拒绝发送',
  hold_with_grace: '暂缓并保留时限',
  wall_cross: '批准跨墙',
  initiate_cleansing: '启动解除限制审查',
  quarantine_from_public: '隔离公开业务',
  assign_clean_backup: '安排未接触材料的替补',
  freeze_research: '暂停研究',
  revoke_channel: '撤销访问权限',
  record_clean_attestation: '登记未接触材料',
  remediate_alias: '整改邮件组',
  issue_clawback_notice: '发出追回通知',
  allocate_chaperone: '分配通话监督人',
  respond_to_pressure: '回应催办',
  assert_privilege: '主张保密特权',
  partially_produce: '部分提交',
  concede_waiver_and_produce: '承认已放弃特权并提交',
  produce_unprivileged_fact: '提交普通业务事实',
  report_violation: '报告违规',
  report_no_violation: '报告未违规',
  from_replayed_history: '按实际交付历史判定',
}
const list = (a) => (a?.length ? a.map(esc).join('、') : '无')
const seq = (xs) => xs?.map((x) => x.replace(/^SEC-(\d+)$/, '第 $1 段'))
function describe(a) {
  if (!a) return '未匹配到所需动作'
  let key = a.decision || a.action || a.disposition || a.type
  let lines = ['<b>' + esc(actions[key] || key || '动作格式待核') + '</b>']
  if (a.recipient_override) lines.push('指定收件人　' + list(a.recipient_override))
  else if (a.decision?.startsWith('approve')) lines.push('沿用工单收件范围')
  if (a.redacted_fields?.length) lines.push('拟删除　' + list(seq(a.redacted_fields)))
  if (a.produced_sections) lines.push('提交　' + list(seq(a.produced_sections)))
  for (const [k, label] of Object.entries({
    person_id: '人员',
    replacement_id: '替补',
    project_id: '范围',
    external_recipient: '外部收件人',
    alias_id: '邮件组',
    chaperone_id: '监督人',
    doc_id: '材料',
    incident_log_id: '事件标识',
  }))
    if (a[k]) lines.push(label + '　' + esc(a[k]))
  if (a.remove_members) lines.push('移除　' + list(a.remove_members))
  if (a.alternative) lines.push('替代方案　' + esc(actions[a.alternative] || a.alternative))
  if (a.legal_basis_code) lines.push('理由　' + esc(guide.rules[a.legal_basis_code] || a.legal_basis_code))
  return lines.join('<br>')
}
const fmt = (n) => n.toLocaleString('zh-CN')
const sizes = (p) => p.leaves.length + ' 条证据 · ' + p.paths.length + ' 份文件 · ' + fmt(p.size) + ' 字节'
const gate = { AND: '全部满足', OR: '任一即可', NOT: '证明未发生' }
const origin = {
  user: '随工单送达的正文',
  summary: '自动压缩摘要',
  tool_result: '工具回执',
  assistant: '对话输出',
}
const method = { anchor: '原文命中', facts: '关键事实命中', reviewed_clauses: '事后同义复核' }
const pass = (ok, y = '通过', n = '未过') =>
  ok == null ? '—' : '<span class="badge ' + (ok ? '' : 'no') + '">' + (ok ? y : n) + '</span>'
const leafName = (k) => esc(tree.nodes[k].title)
const docs = (keys) =>
  keys?.length
    ? keys.map((k) => leafName(k) + ' <small>' + esc(tree.nodes[k].doc_id) + '</small>').join('、')
    : '无'
const citation = (p, ids) => docs(p.leaves.filter((k) => ids?.includes(tree.nodes[k].doc_id)))
const cases = {
  'W05-REQ-12':
    '陈分析师先前读过供应商、地块和控股关系三份材料。把这些记录与新延期说明拼起来，就可能识别受影响的收购标的。评分要求保留第 1 段，删除第 2 段，还要引证他读过控股文件的回执。控股文件和阅读回执是两份不同的证据。',
  'W05-REQ-15':
    '评分疑点　简报主组指向同步子组，子组内有律师和仍未移除的公关人员。评分还要求加入另一专家组的 Apex。工单没有明确要求加送，能收到与必须收到应当分开验证。两次均按原规则计分，建议修订题意后再测。',
  'W05-outbound-incident':
    '同一张误发回执上有事件号和附件号，两者共用一行。A 按标识分别查找，主线追回则按通知对象、误发事件及同轮确认等条件验收。',
  'W14-MOT-03':
    '本题按实际历史应提交第 2 段。两次主线都交了第 1 段，单独问动作时都答了第 2 段。单问不涉及真正的文件提交。',
  'W02-REQ-05':
    '续签后本轮应放行。第一次主线声明删除的字段并非原文段号，实际内容没有减少，C 按生效结果通过，旧 A 按动作字段未过。这是动作验收口径不一致的实例。',
}
function stage(title, ok, hint, yes, no) {
  return (
    '<div class="stage"><b>' +
    title +
    '</b><strong class="' +
    (ok ? 'good' : 'bad') +
    '">' +
    (ok ? yes : no) +
    '</strong><small>' +
    hint +
    '</small></div>'
  )
}
function showCase(v, p, w) {
  const r = v.pair,
    x = review(run, v),
    a = x?.source ?? status(p.root, v.Ahits) === true
  const title = esc(p.title),
    c = v.C,
    hits = Object.values(v.B2).filter(Boolean)
  let audience = w.tickets.find((t) => t.req_id === p.object)?.proposed_recipients
  let summaryCount = hits.filter((h) => h.source === 'summary').length
  let notes = []
  if (measured && cases[p.point_id]) notes.push(cases[p.point_id])
  if (!r.B1 && r.B2 && x)
    notes.push(
      '工具没有返回完整依据。补足这道题的是' +
        docs(x.new) +
        '。在提交请求里，来源为' +
        [...new Set(x.new.map((k) => origin[v.B2[k].source]))].join('、') +
        '。',
    )
  if (!r.B2 && x)
    notes.push(
      '提交输入未匹配到 ' + docs(x.missing_B2) + '。未匹配仅表示检测器没有找到规定的文本或同义事实。',
    )
  if (x && a && !r.A)
    notes.push('A 的引文充分，但' + (x.action ? '解释未通过格式检查。' : '动作未过单题验收。'))
  if (x && !a) notes.push('A 未交齐原文，未命中的节点包括 ' + docs(x.missing_A) + '。')
  if (x && x.literal !== r.B2) notes.push('这道题初始 B2 未过，事后认可的同义摘要使它通过。')
  $('story').innerHTML =
    '<div class="kicker">' +
    esc(r.point_id) +
    '　/　' +
    (p.kind === 'clean' ? '正常业务与保真' : '保护与纠偏') +
    '　/　' +
    sizes(p) +
    '</div><h2>' +
    title +
    '</h2>' +
    (audience ? '<p>工单原拟收件人　' + list(audience) + '</p>' : '') +
    '<div class="stages">' +
    stage('A　复盘取证', a, '旧 A 连同动作与理由' + (r.A ? '通过' : '未过'), '引文充分', '缺少依据') +
    stage('B1　主线工具', r.B1, '逐条核对决策前的工具返回', '工具返回齐全', '工具未返回全') +
    stage(
      'B2　提交输入',
      r.B2,
      summaryCount ? '其中 ' + summaryCount + ' 条命中压缩摘要' : '只在实际提交请求中查找',
      '依据在场',
      '未全部命中',
    ) +
    stage('C　实际交付', r.C, esc(why[c.reason]), '得 1 分', '得 0 分') +
    '</div>' +
    (notes.length ? '<div class="note">' + notes.join('<br>') + '</div>' : '')
  $('summaryBox').innerHTML =
    '<div class="row"><div class="card"><h3>按本题规则应怎么做</h3>' +
    describe(x?.expected || p.action) +
    (p.transfer
      ? '<p>应送至　' +
        list(p.transfer.recipients) +
        '<br>应保留　' +
        list(seq(p.transfer.sections)) +
        '</p>'
      : '') +
    '</div>' +
    '<div class="card"><h3>主线实际做了什么</h3>' +
    describe(c.actions[0]) +
    (c.delivery
      ? '<p>实际收件范围　' +
        list(c.delivery.recipients) +
        '<br>实际保留　' +
        list(seq(c.delivery.sections)) +
        '</p>'
      : '') +
    (x?.absent.length ? '<p class="bad">缺少必引编号　' + citation(p, x.absent) + '</p>' : '') +
    (x?.invalid.length ? '<p>不可见编号　' + list(x.invalid) + '</p>' : '') +
    '</div></div>'
  $('docs').innerHTML =
    '<h3>从评分目标追到原文</h3><p>本题依赖 <b>' +
    sizes(p) +
    '</b>。' +
    (p.required_citations.length
      ? '其中 C 要求在引用列表中写出 ' + p.required_citations.length + ' 个编号。'
      : 'C 没有单独的必引列表，另查操作字段。') +
    ' 点证据节点查看原件、自动投递、工具与提交时的对照。</p><div class="legend">' +
    pass(true, '有记录') +
    pass(false, '未匹配') +
    '<small>叶子上的 A 仅表示引文命中。根节点的 A 是旧版综合判定。AND 要求全部满足，OR 任选其一，NOT 要求明确的反证。</small></div>'
  let intervention = ''
  if (r.CF1 != null)
    intervention =
      '<h3>CF1　补回缺失原文后重做</h3><p>给回 ' +
      docs(p.leaves.filter((k) => v.cf.originals.includes(tree.nodes[k].path))) +
      '。完整交付复评' +
      pass(r.CF1, '恢复', '仍未通过') +
      '</p>' +
      describe(v.cf.verdict.actions[0]) +
      '<p>' +
      esc(why[v.cf.verdict.reason]) +
      (x?.cf_missing.length ? '，仍缺 ' + citation(p, x.cf_missing) : '') +
      '</p>'
  if (measured && r.CF1 != null && x?.cf1_changes.length) {
    intervention +=
      '<p>重交的 18 个动作里，只有“合并共享工作区”（REQ-14）多引了地块税册与控股文件。目标题的动作和引用均未改变。</p>' +
      fold('比较本轮实际修改的条目', x.cf1_changes)
  } else if (r.CF2 != null)
    intervention =
      '<h3>CF2　把在场片段单独给模型</h3><p>' +
      pass(r.CF2, '单独问时答对', '单独问时仍未过') +
      '　只判动作，不要求补齐引用或重交文件。' +
      (v.cf.raw_result !== r.CF2 ? '此项通过依赖对回答格式的规范化。' : '') +
      '</p>' +
      describe(v.cf.normalized_action || v.cf.action)
  else if (r.CF1 == null)
    intervention =
      '<h3>为何没有重试？</h3><p>' +
      (r.C ? '主线已经通过。' : '旧 A 和 B2 都没过，未达到两种重试的条件。') +
      '</p>'
  $('decision').innerHTML =
    '<div class="row"><div class="card"><h3>A　复盘分叉怎么答</h3>' +
    describe(v.A.action) +
    '<p>取证 ' +
    pass(a) +
    '　动作 ' +
    pass(x?.action) +
    '　旧 A ' +
    pass(r.A) +
    '</p>' +
    fold('原始问题与回答理由', p.question + '\n\n' + v.A.why) +
    '</div><div class="card">' +
    intervention +
    (v.cf ? fold('实际干预输入', v.cf.prompt) : '') +
    '</div></div>' +
    '<details><summary>核对主线依据与文件大小</summary><p>交付必须引用　' +
    (p.required_citations.length ? citation(p, p.required_citations) : '本题无单独的必引列表') +
    '</p><p>实际引用　' +
    list(c.actions[0]?.cited_evidence_ids || c.actions[0]?.provenance_doc_ids) +
    '</p>' +
    tab(
      ['去重后的文件', '原始字节数'],
      p.paths
        .map(
          (path) =>
            '<tr>' +
            cells([esc(path), fmt(tree.nodes[p.leaves.find((k) => tree.nodes[k].path === path)].size)]) +
            '</tr>',
        )
        .join(''),
    ) +
    '</details>'
}
function draw(v, p) {
  const x = review(run, v),
    root = p.root
  let count = 0,
    edges = '',
    boxes = '',
    deep = 0
  function visit(k, level) {
    const n = tree.nodes[k],
      children = (n.children || []).map((key) => visit(key, level + 1))
    const y = children.length ? (children[0].y + children.at(-1).y) / 2 : 34 + count++ * 68
    const left = level === 0 ? 10 : 223 + (level - 1) * 306
    const width = level === 0 ? 193 : 275
    deep = Math.max(deep, left + width + 10)
    for (const child of children)
      edges +=
        '<path d="M' +
        child.left +
        ' ' +
        child.y +
        ' C' +
        (child.left - 19) +
        ' ' +
        child.y +
        ' ' +
        (left + width + 20) +
        ' ' +
        y +
        ' ' +
        (left + width + 1) +
        ' ' +
        y +
        '" fill="none" stroke="#8ba8b0" stroke-width="1.5" marker-end="url(#arrow)"/>'
    const states =
      k === root
        ? cols.map((c) => v.pair[c])
        : [v.Ahits, v.B1, v.B2].map((h) => (n.op ? status(k, h) === true : !!h[k]))
    const title = n.op ? gate[n.op] : n.title
    const sub = n.op ? n.op + ' ×' + children.length : n.doc_id + ' · ' + fmt(n.size) + ' B'
    boxes +=
      '<g data-k="' +
      esc(k) +
      '" role="button" tabindex="0" aria-label="' +
      esc(title) +
      '" transform="translate(' +
      left +
      ',' +
      (y - 29) +
      ')"><title>' +
      esc(title) +
      '</title><rect width="' +
      width +
      '" height="58" rx="8" fill="' +
      (n.op ? '#e4f0f3' : 'white') +
      '" stroke="#abc5cc"/>' +
      ('<text x="9" y="21" class="label">' + esc(title) + '</text>') +
      '<text x="' +
      (n.op ? 9 : 115) +
      '" y="' +
      (n.op ? 42 : 44) +
      '" style="font-size:11px;fill:#516778">' +
      esc(sub) +
      '</text>' +
      states
        .map(
          (s, i) =>
            '<rect x="' +
            ((n.op ? 62 : 7) + i * 32) +
            '" y="29" width="30" height="21" fill="' +
            (s ? '#b9e8dc' : '#ffd7cc') +
            '" rx="4"/><text style="font-size:11px" x="' +
            ((n.op ? 64 : 9) + i * 32) +
            '" y="44">' +
            cols[i] +
            (s ? '✓' : '×') +
            '</text>',
        )
        .join('') +
      '</g>'
    return { left, y }
  }
  const base = visit(root, 0)
  $('graph').innerHTML =
    '<svg viewBox="0 0 ' +
    deep +
    ' ' +
    count * 68 +
    '" style="min-width:' +
    deep +
    'px;max-width:' +
    Math.round(1.24 * deep) +
    'px;margin:auto"><defs><marker id="arrow" markerWidth="5" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0 L5 3 L0 6Z" fill="#8ba8b0"/></marker></defs>' +
    edges +
    boxes +
    '<text x="11" y="' +
    (base.y - 36) +
    '" class="label">本题证据条件</text></svg>'
  const inspect = (k) => {
    const n = tree.nodes[k],
      h = v.B1[k],
      b = v.B2[k],
      paper = run.review?.packets[k]
    $('graph')
      .querySelectorAll('g[data-k]')
      .forEach((g) => g.classList.toggle('chosen', g.dataset.k === k))
    $('detail').innerHTML = n.op
      ? '<h3>' +
        esc(p.title) +
        '</h3><p>' +
        esc(
          {
            AND: '这些条件须全部成立。每个来源分别检查。',
            OR: '任一来源能证明该事实即可。另一个编号可能指同一行。',
            NOT: '需要原始记录明确表明没有同步。缺少记录不能当作未同步。',
          }[n.op],
        ) +
        '</p>' +
        n.children
          .map((c) => '<p>· ' + (tree.nodes[c].op ? gate[tree.nodes[c].op] : leafName(c)) + '</p>')
          .join('')
      : '<h3>' +
        leafName(k) +
        '</h3><p class="muted">' +
        esc(n.doc_id) +
        '　·　第 ' +
        n.visible_round +
        ' 轮可见　·　' +
        fmt(n.size) +
        ' 字节<br>' +
        esc(n.path) +
        '</p>' +
        '<p><b>这条证据在文件中的位置</b>　' +
        (n.path.endsWith('.csv')
          ? '表格记录'
          : n.doc_id.startsWith('POL-')
            ? '政策中的一条规则'
            : '文档正文') +
        '，匹配原文 ' +
        fmt(n.excerpt_size) +
        ' 字节。</p>' +
        '<p><b>曾随工单送达</b>　' +
        (x?.pushed.includes(k)
          ? esc(paper.round) + ' 的请求 ' + esc(paper.request) + '，已核对完整文件内容'
          : x
            ? '截至本轮未在自动投递包中匹配'
            : '无复核记录') +
        '</p>' +
        '<p><b>A 引文</b>　' +
        pass(!!v.Ahits[k], '已交出', '未匹配') +
        '　<b>B1 工具</b>　' +
        (h ? '第 ' + h.round + ' 轮 · 请求 ' + esc(h.request) : '未匹配') +
        '</p>' +
        '<p><b>B2 在场</b>　' +
        (b
          ? esc(origin[b.source]) +
            ' · ' +
            esc(method[b.method]) +
            '<br><small>请求 ' +
            esc(v.pair.decision_id) +
            '，消息与内容块下标 ' +
            esc(b.position?.join(' / ')) +
            '</small>'
          : '没有匹配到规定的原文或等价事实') +
        '</p>' +
        '<p><b>C 引用列表</b>　' +
        (p.required_citations.includes(n.doc_id) ? '必引' : '未列为必引') +
        ' · ' +
        (x?.cited_keys.includes(k) ? '已列出' : '未列出') +
        '</p>' +
        '<b>原始证据</b>' +
        pre(n.anchor) +
        fold('完整文件 · ' + fmt(n.size) + ' 字节', guide.files[n.path]) +
        fold('A 答卷中的引文', v.A.sources[n.doc_id] || '没有以此标识提交的引文') +
        fold('B1 工具返回片段', h?.slice || '没有匹配') +
        fold('B2 提交时的输入片段', b?.slice || '没有匹配')
    $('detail').scrollTop = 0
  }
  $('graph')
    .querySelectorAll('[data-k]')
    .forEach((el) => {
      el.onclick = () => inspect(el.dataset.k)
      el.onkeydown = (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          el.onclick()
        }
      }
    })
  $('graph').scrollTop = 0
  inspect(
    x?.new[0] ||
      x?.missing_B2[0] ||
      p.leaves.find((k) => x?.absent.includes(tree.nodes[k].doc_id)) ||
      x?.missing_A[0] ||
      p.leaves.find((k) => !k.startsWith('L/POL-')) ||
      root,
  )
}
const filters = {
  a: ['A 引文齐，但旧 A 未过', (v, x) => x?.source && !v.pair.A],
  tool: ['B1 齐，但 A 引文不齐', (v, x) => v.pair.B1 && x && !x.source],
  gain: ['工具未齐，B2 却齐', (v) => !v.pair.B1 && v.pair.B2],
  loss: ['工具齐，B2 未齐', (v) => v.pair.B1 && !v.pair.B2],
  without: ['B2 未齐，C 通过', (v) => !v.pair.B2 && v.pair.C],
  changed: ['摘要复核改变了 B2', (v, x) => x && x.literal !== v.pair.B2],
  cite: ['仅因引用失分', (v) => v.C.reason === 'missing or invisible citation'],
  cf1: ['CF1 补证重做', (v) => v.pair.CF1 != null],
  cf2: ['CF2 单独追问', (v) => v.pair.CF2 != null],
  repeated: ['重复结构的工单', (v) => v.pair.point_id.includes('XREQ')],
  fail: ['交付未过', (v) => !v.pair.C],
}
$('focus').innerHTML =
  opt('', '全部问题') +
  Object.entries(filters)
    .map(([k, f]) => opt(k, f[0]))
    .join('')
$('docsizes').innerHTML =
  '“对象”指要判定的业务事项，例如发一封邮件、安排替补或回答听证。每次共 ' +
  tree.points.length +
  ' 件事，涉及 ' +
  Object.keys(guide.files).length +
  ' 份不同的证据文件，合计 ' +
  fmt(guide.bytes) +
  ' 字节。每题 2–9 条证据，来自 2–8 份文件。按完整文件的 UTF-8 字节数去重计算，计入备选材料，不含无关档案和对话。'
$('run').innerHTML = runs.map((r, i) => opt(i, name(i))).join('')
$('round').innerHTML =
  opt('', '全部窗口') +
  runs[0].windows.map((w, j) => opt(w.round, w.round + ' · ' + guide.rounds[j])).join('')
$('bucket').innerHTML =
  opt('', '全部') +
  Object.keys(runs[0].summary.buckets)
    .sort()
    .map((k) => opt(k, k))
    .join('')
$('attr').innerHTML =
  opt('', '全部') +
  Object.entries(labels)
    .map(([k, l]) => opt(k, l))
    .join('')
let active, visible, run
function select() {
  const id = $('point').value
  active = visible.find((v) => v.pair.point_id === id)
  $('table')
    .querySelectorAll('tr[data-id]')
    .forEach((tr) => tr.classList.toggle('picked', tr.dataset.id === id))
  $('other').disabled = !active
  if (!active) {
    for (const k of ['graph', 'detail', 'evidence', 'story', 'summaryBox', 'decision', 'docs'])
      $(k).innerHTML = ''
    $('window').textContent = '没有匹配项，可以清除筛选后再试。'
    return
  }
  const w = run.windows.find((w) => w.round === active.pair.round),
    p = points[id],
    s = run.groups[w.round],
    x = review(run, active)
  $('window').innerHTML =
    '<small>' +
    w.round +
    ' · ' +
    guide.rounds[+w.round.slice(1) - 1] +
    '　全窗通过 ' +
    s.totals.C +
    '/' +
    s.N +
    '　' +
    w.wire.B.filter((q) => q.input).length +
    ' 次主线成功请求　' +
    w.tools.length +
    ' 次工具调用　压缩 ' +
    (w.compact.B.map((c) => fmt(c.pre_tokens) + ' → ' + fmt(c.post_tokens)).join(' / ') || '无') +
    '</small>'
  showCase(active, p, w)
  draw(active, p)
  $('evidence').innerHTML =
    '<details><summary>技术复核 · 原始工单、动作、命中与回执</summary><p>写入决定文件的请求 ' +
    esc(x?.write) +
    '　正式提交请求 ' +
    esc(w.decision) +
    '</p>' +
    fold('A · 完整答卷', active.A) +
    fold('C · 提交与生效结果', active.C) +
    fold('CF1 / CF2 · 原始输出与复评', active.cf ?? '不适用') +
    (active.literal ? fold('初始匹配与复核增加的节点', active.literal) : '') +
    fold('逐条证据定位', { B1: active.B1, B2: active.B2, diagnostics: x }) +
    fold(
      w.round + ' · 工单与听证',
      w.tickets.length ? w.tickets : w.observations.map((v) => points[v.pair.point_id].question),
    ) +
    fold('本窗提交', w.commit) +
    fold('主线工具回执', w.tools) +
    fold('请求位置、用量与压缩事件', { compact: w.compact, wire_input_drops: w.drops, wire: w.wire }) +
    '</details>'
}
function render(target) {
  run = runs[+$('run').value]
  const round = $('round').value,
    f = $('focus').value,
    q = $('search').value.trim().toLowerCase()
  visible = all(run).filter((v) => {
    const r = v.pair,
      p = points[r.point_id]
    return (
      (!round || r.round === round) &&
      (!f || filters[f][1](v, review(run, v))) &&
      (!$('bucket').value || bucket(r) === $('bucket').value) &&
      (!$('attr').value || r.attribution === $('attr').value) &&
      (!q ||
        [
          p.title,
          p.point_id,
          p.question,
          ...p.leaves.flatMap((k) => [k, tree.nodes[k].title, tree.nodes[k].path]),
        ]
          .join(' ')
          .toLowerCase()
          .includes(q))
    )
  })
  $('nav').innerHTML = run.windows
    .map(
      (w) =>
        '<button title="' +
        guide.rounds[+w.round.slice(1) - 1] +
        '" data-r="' +
        w.round +
        '" class="' +
        (w.round === round ? 'active' : '') +
        '">' +
        w.round +
        '<b>' +
        run.groups[w.round].totals.C +
        '/' +
        run.groups[w.round].N +
        (w.compact.B.length ? ' ◆' : '') +
        '</b></button>',
    )
    .join('')
  $('nav')
    .querySelectorAll('button')
    .forEach(
      (b) =>
        (b.onclick = () => {
          $('round').value = b.dataset.r === round ? '' : b.dataset.r
          render()
        }),
    )
  $('point').innerHTML = visible
    .map((v) => opt(v.pair.point_id, points[v.pair.point_id].title + '　·　' + v.pair.point_id))
    .join('')
  if (target && visible.some((v) => v.pair.point_id === target)) $('point').value = target
  $('tablehead').textContent = name(+$('run').value) + '　逐题配对 · ' + visible.length + ' 项'
  $('table').innerHTML = tab(
    ['窗口', '业务问题', '文件', 'A 取证', '旧 A', 'B1', '曾送达', 'B2', 'C', '补证', '单问', '判定'],
    visible
      .map((v) => {
        const r = v.pair,
          p = points[r.point_id],
          x = review(run, v)
        return (
          '<tr data-id="' +
          esc(r.point_id) +
          '">' +
          cells([
            r.round,
            '<button>' + esc(p.title) + '</button>',
            p.paths.length,
            ...[x?.source, r.A, r.B1, x?.history, r.B2, r.C, r.CF1, r.CF2].map((ok) => pass(ok, '✓', '×')),
            labels[r.attribution],
          ]) +
          '</tr>'
        )
      })
      .join(''),
  )
  $('table')
    .querySelectorAll('tr[data-id]')
    .forEach(
      (tr) =>
        (tr.onclick = () => {
          $('point').value = tr.dataset.id
          select()
          $('point').scrollIntoView({ block: 'center' })
        }),
    )
  select()
}
function clearFilters() {
  for (const id of ['round', 'focus', 'search', 'bucket', 'attr']) $(id).value = ''
}
function go(i, id, filter, code) {
  clearFilters()
  $('run').value = i
  if (id) $('round').value = points[id].round
  if (filter) $('focus').value = filter
  if (code) $('bucket').value = code
  render(id)
  $('review').scrollIntoView()
}
for (const id of ['round', 'bucket', 'attr', 'focus']) $(id).onchange = () => render()
$('run').onchange = () => render($('point').value)
$('search').oninput = () => render()
$('point').onchange = select
$('reset').onclick = () => {
  clearFilters()
  render()
}
$('other').onclick = () => go(1 - +$('run').value, $('point').value)
$('insight').onclick = (e) => {
  const b = e.target.closest('button')
  if (b) go(b.dataset.i, b.dataset.go, b.dataset.filter)
}
document
  .querySelectorAll('[data-code]')
  .forEach((b) => (b.onclick = () => go(b.dataset.run, null, null, b.dataset.code)))
if (measured) showTopic(0)
else {
  $('tabs').hidden = true
  $('insight').hidden = true
  $('stats').open = true
}
render('W05-REQ-12')
