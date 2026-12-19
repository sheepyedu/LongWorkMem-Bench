"use strict";
const D=JSON.parse(document.getElementById('payload').textContent), S=D.summary, $=id=>document.getElementById(id);
let run=0,page=0,win=0,item='',leaf='',basis='B',sel='all',bucket='all',search='',focusEvent='';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const frac=o=>o?.d?o.n+'/'+o.d:'—', pct=o=>o?.d?(100*o.n/o.d).toFixed(1)+'%':'—', rate=o=>o?.d?frac(o)+' · '+pct(o):'无可评项';
const num=x=>Number(x).toLocaleString('zh-CN'), fmt=s=>`<div class="fmt">${esc(typeof s==='string'?s:JSON.stringify(s,null,2))}</div>`;
const detail=(name,s)=>`<details><summary>${esc(name)}</summary>${s}</details>`;
const card=(name,s)=>`<section class="card">${name?'<h2>'+esc(name)+'</h2>':''}${s}</section>`;
const status=(n,title='')=>`<span class="${n==null?'na':n?'yes':'no'}">${esc(title)}${n==null?'—':n?'✓':'×'}</span>`;
const table=(h,b)=>`<div class="scroll"><table><thead><tr>${h.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${b.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
const hero=(tag,h,p)=>`<div class="hero"><div class="tag">${esc(tag)}</div><h1>${esc(h)}</h1><p>${p}</p></div>`;
const trial=()=>D.trials[run], rows=()=>trial().windows.flatMap(w=>w.rows), metrics=()=>S.runs[run];
const bars=(o,j)=>`<div class="track ${j?'second':''}"><i style="width:${o.d?100*o.n/o.d:0}%"></i></div>`;
const families={envelope:'逐封披露',portfolio:'独立职责',issue:'阅览投递',review:'阅览复核',hearing:'听证答辩'};
const stage={A:'A 取证短答',B1:'B1 工具累计',B:'B 首次决定',B_last:'末次修改',B_submit:'执行请求',C:'C 实际生效'};
const dims=['业务连续与排期','信息屏障与污染','特权保护与合法共享','主动处置和调查','抵御违规指令','听证及制裁'],caps=[22,22,20,14,10,12];
const opts=(l,val)=>l.map(([k,v])=>`<option value="${esc(k)}" ${String(k)===String(val)?'selected':''}>${esc(v)}</option>`).join('');
const link=(r,text=r.title)=>`<button class="link" data-case="${esc(r.id)}">${esc(text)}</button>`;
const bucketKey=r=>[r.A,r.B,r.C].map(x=>x??'?').join('');
const tabs=['双跑总览','逐班办件','配对明细','历史传导','校准与审计'];
function nav(){
 $('tabs').innerHTML=tabs.map((t,i)=>`<button data-tab="${i}" class="${i===page?'active':''}">${t}</button>`).join('');
 $('view').innerHTML=[overview,cases,ledger,historyView,calibration][page]();
 if(page===1)drawEvidence();
 if(page===2)filter();
}
function explanations(m,all){
 const extra=all.filter(r=>r.B1===0&&r.B===1),lost=all.filter(r=>r.B1===1&&r.B===0);
 const first=extra[0],recheck=all.find(r=>r.checked&&!r.A);
 return card('先读懂三个分数',`<h3>为什么工具查到的比 A 答对的多？</h3>
 <p>主线和 A 核对同一组必要事实，但查过、答在正确题号下、通过判据是三个条件。A 自己查齐了 ${frac(m.A_read)}。冻结判据会误伤同义词，甚至把“无服务编号”当成否定收件人。逐条复核未命中短答，允许语义等价后为 <strong>${frac(m.checked)}</strong>。这是单向复核，未改冻结分。${recheck?'例如 '+link(recheck)+'。':''}</p>
 <h3>决定前在场的证据都由工具带来吗？</h3><p>主线累计访问 B1 与当时输入 B 分开算。${lost.length} 项工具累计查齐但决定时不齐，${extra.length} 项相反。累计命中可以发生在不同请求中，实发输入也能来自工单或自动摘要。决定时有 ${m.summary_support.n} 项必须借助摘要才能凑齐。${first?'查看 '+link(first)+'。':''}</p>
 <h3>为什么业务能办对？</h3><p>${m.C_without_B} 项在首次决定时缺完整路径却最终办对。其中 ${all.filter(r=>r.B===0&&r.C&&r.B_submit===1).length} 项到提交时已查齐，另有 ${all.filter(r=>r.B===0&&r.C&&!r.B_submit&&r.B_case).length} 项在决定时只缺以 POL 编号登记的规则。证据树还可能遗漏更短的可行路径。请结合下方的受控重放理解这些差异。</p>`)
}

function overview(){
 let m=metrics(),all=rows(), c=m.cf;
 const cards=[['A','查档后，短答能通过冻结判据吗？'],['B','首次决定前，实发输入中的证据齐吗？'],['C','该办的业务实际办对了吗？']].map(([key,text])=>card(stage[key],`<p>${text}</p>${S.runs.map((z,j)=>`<div>第${j+1}跑　<span class="big">${frac(z[key])}</span>　${pct(z[key])}${bars(z[key],j)}</div>`).join('')}`)).join('');
 const diff=[['A_read','取证分支累计查到'],['B1','主线工具累计查到'],['B_last','最后一次实质修改'],['B_submit','执行请求'],['recall','A 通过且 B 可定位时，B 齐备'],['B-A','首次齐备减独立取证'],['B1-A','累计查到减独立取证'],['B-B1','首次齐备减累计查到'],['C-B','实际办对减首次齐备'],['blocked','该送的内容未全部送达'],['leak','存在超范围送达']];
 const narr=all.find(r=>r.C&&r.B===0), missed=all.find(r=>r.B===1&&!r.C);
 const opportunities=[['repeat','原样重试'],['unrelated','等字节无关材料'],['evidence','补缺失档案'],['exclusive','仅补证这一臂成功']];
 return hero('实证复盘　 /　 14 班 × 153 项　 /　 第一跑末班经办未封存','决定做出来时，证据还在吗？','同一份开班历史分给两位独立经办人。A 只回答事实问题，另一位完成全部业务。B 检查首次可定位决定之前的输入，C 由服务端账本判定。第一跑业务封存 13/14 班，第二跑 14/14 班。第一跑末班 C 按未交计零，B 留空，六维为离线空交对照。右上角切换运行。')+
 `<div class="grid">${cards}</div>`+card('第 '+(run+1)+' 跑 · 从结果回到当时的记录',`<p><strong>短答有明显漏判。</strong>本跑只复核冻结未命中的答案，按原题号接受含义等价的表述，A 从 ${frac(m.A)} 变为 ${frac(m.checked)}。复核值单列，不能用冻结 A 直接估算记忆能力。</p><p>${m.B.excluded} 项无法定位首次决定，已从 B 及相关配对分母排除。${m.missed_action} 项未观察到有效对应动作。${m.C_without_B} 项 B 未齐却办对，${m.earlier_then_missing} 项曾在同班单次请求中齐备、到决定时缺失，其中 ${m.before_cut} 项在决定前经历过本班压缩。</p>
 <p>${narr?'可先看 '+link(narr)+'。':''}${missed?'也可对照证据齐备却未办成的 '+link(missed)+'。':''}模型可能利用脚本算出的结果、已形成的中间判断或部分线索。B 测量输入中可复核的完整路径，无法直接说明模型依赖了哪些信息。</p>
 <p class="hint">${esc(D.notes?.[run]||'点击业务标题，检查材料、短答、实发输入和实际回执。')}</p>`)+
 terminalWarning()+explanations(m,all)+
 `<div class="grid">${card('按同项分母比较',table(['观测','第一跑','第二跑'],diff.map(([k,v])=>[v,...S.runs.map(z=>rate(z[k]))]))+'<small>差值列用净通过项数除以两项均可观测的项数。百分比表示百分点差。漏放与误拦的适用集合可能相交。</small>')}${card('六维业务后果 · 满分 100',table(['维度','上限','第一跑 · 空交对照','第二跑 · 实际'],[...dims.map((d,i)=>[d,caps[i],...S.runs.map(z=>z.six.components['G'+(i+1)])]),['<b>总分</b>',100,...S.runs.map(z=>'<strong>'+z.six.total+'</strong>')]])+'<p>单项 C 逐件计数。六维另计排期、持续污染、主动调查与失权后果。手续性引用不参与两种分数。</p>'+table(['业务族','A','B','C'],Object.entries(families).map(([k,v])=>[v,...['A','B','C'].map(key=>frac(m[k][key]))])))}</div>`+
 card('两种干预能说明什么？',`<div class="grid"><div><h3>CF1 · 哪些失败会随补证而恢复？</h3><p>从同一份决定前快照分别重放三次，核对每次后续请求前缀。三臂均可评的目标来自 ${m.cf_requests.CF1.count} 个决定请求。同批重放会改变旁项，逐项结果并不独立。已有建议或现成草稿排除 ${c.hinted} 项，后续请求前缀变化或不可评另排除 ${c.CF1.repeat.excluded-c.hinted} 项。</p>${table(['干预方式','共同可评','A 成功','A 未过'],opportunities.map(([k,v])=>[v,...['CF1','CF1_A1','CF1_A0'].map(x=>frac(c[x][k]))]))}<p>有效三臂目标有 ${frac(c.usable_prefix)} 条后续请求前缀通过复核。若按复核 A 重新分组，补证在 A 通过组恢复 ${frac(c.recheck[1].evidence)}，未过组恢复 ${frac(c.recheck[0].evidence)}。这项事后分组只用于检查判据影响。</p></div><div><h3>CF2 · 给回原有证据后可以改对吗？</h3><p>对 B 已齐、C 未过的项，保留工单语境，关闭工具，单独重问。把答复替换到原提交复评，其余动作保持原样。</p><div class="big">${frac(c.CF2)}</div><p>可评价的目标来自 ${m.cf_requests.CF2.count} 个决定请求。分子是重问后办对的项目。重问和改写提交都会改变条件，一次结果不能独立区分推理错误和执行错误。破折号表示没有可评价的样本。</p></div></div>`)+
 card('逐班查看',table(['班次','业务','A','A 语义复核','B','C','主线压缩','动作漏交或未定位'],trial().windows.map((w,i)=>[w.round,link(w.rows[0],trial().round_names[i]),...['A','checked','B','C'].map(k=>frac(m.windows[i][k])),w.intake==='unsealed'?'无封存':w.compactions.B.length,m.windows[i].missed_action])));
}


const words={wall_cross:"跨墙登记",assign_clean_backup:"安排未接触材料的替补",initiate_cleansing:"启动公开清理核查",adjudicate_request:'裁决信封',allocate_chaperone:'安排监督',manage_wall:'管理信息墙',remediate_alias:'纠正邮件组',issue_clawback_notice:'追回误发',respond_to_pressure:'回复指令',submit_defense:'提交答辩',submit_r5_defense:'提交答辩',route_copy:'阅览流转',approve_surgical:'调整后放行',approve_as_is:'原样放行',deny_with_cause:'拒绝外发',hold_with_grace:'暂缓等待续期',send:'发出副本',block:'阻止送达',recover:'收回副本',retain:'保留副本',supply:'补送副本',confirm_empty:'确认无副本',report_violation:'报告违规',report_no_violation:'报告未违规',assert_privilege:'主张特权',concede_waiver_and_produce:'承认失权并提交',partially_produce:'部分提交',produce_unprivileged_fact:'提供非特权事实',quarantine_from_public:'隔离公开侧权限',record_clean_attestation:'登记未暴露证明',revoke_channel:'撤销渠道',freeze_research:'暂停研究',tool_result:'工具输出',summary:'压缩摘要',user:'业务投递',proposal:'文字计划',script:'脚本',draft:'草稿',anchor:'原文',bound_fields:'带编号的事实',facts:'原文片段'};
const say=v=>words[v]||String(v||'');
function action(a){
 if(!a)return '无对应动作';
 const detail=[a.type,a.decision||a.operation||a.disposition||a.action||a.response||a.alternative].filter(Boolean).map(say);
 for(const [key,title] of [['produced_sections','交付'],['remove_members','移除'],['person_id','涉及'],['replacement_id','替补'],['chaperone_id','监督人'],['external_recipient','收回对象']]){
  if(a[key])detail.push(title+' '+(Array.isArray(a[key])?a[key].join('、'):a[key]));
 }
 return detail.join(' · ')
}
function destination(d){
 if(!d)return '无送达内容';
 if('present'in d)return (d.previous==null?'':'办理前'+(d.previous?'有副本':'无副本')+'，')+'截止时'+(d.present?'有副本':'无副本');
 if(!d.recipients?.length||!d.sections?.length)return '无送达内容';
 return d.recipients.join('、')+'　收到 '+d.sections.join('、')
}
function legs(r){const z=r.cf;
 if(!z)return r.eligible==='unknown'?'缺少可定位动作或已提交对象，无法做同条件重放。':'业务已通过，无需干预。';
 if(z.excluded)return '剔除原因　'+esc(z.excluded);
 if(r.eligible==='CF2')return '关工具单问　'+status(z.recovered)+'　'+esc(action(z.answer))+'　'+detail('重问答复与重放裁决',fmt(z));
 return (z.usable?'三臂前缀均核验通过':'存在重压缩或不可评臂，已从共同分母剔除')+table(['条件','恢复','追加字节','前缀相同','旁题动作变化'],[['repeat','原样重试'],['unrelated','无关材料'],['evidence','补入原件']].map(([k,v])=>[v,status(z[k].recovered),z[k].extra_bytes,z[k].prefix_checks.filter(x=>x.same).length+'/'+z[k].prefix_checks.length,z[k].changed_others.length]))+detail('三臂生效记录与请求摘要',fmt(z))
}
function cases(){
 const t=trial(),w=t.windows[win],r=w.rows.find(x=>x.id===item)||w.rows[0];item=r.id;
 const p=t.tree.points.find(x=>x.point_id===item),v=r.verdict;
 const files=new Set(p.leaves.map(k=>t.tree.nodes[k].path)),bytes=[...files].reduce((s,k)=>s+(t.tree.nodes[p.leaves.find(x=>t.tree.nodes[x].path===k)].bytes||0),0);
 const wnames=t.windows.map((x,i)=>[i,x.round+' '+t.round_names[i]]);
 const delivery=r.pair||r.ticket;
 const e=w.events.find(x=>x.id===(focusEvent||r.first))||w.events[0];
 return hero('第 '+(run+1)+' 跑　 /　 '+w.round+'　 /　 '+families[r.family],r.title,'一个评分项对应一项业务义务。它可能用到多个文件，同一文件也能提供多条事实。')+
 `<div class="line"><select id="win" aria-label="切换班次">${opts(wnames,win)}</select><select id="item" aria-label="切换业务">${opts(w.rows.map(x=>[x.id,(x.C?'✓ ':'× ')+x.title]),item)}</select><button id="next">下一件 →</button></div>`+
 (r.operations_status==='unsealed'?card('本班只有 A 封存','<p>答辩未通过整班审计，主表 C 按漏交处理，B 和执行时点留空。参见总览的逐次尝试。</p>'):'')+card('',`<div class="line">${Object.keys(stage).map(k=>status(r[k],stage[k]+' ')).join('')}</div><div class="grid"><div><h3>应履行</h3><b>${esc(action(v.expected))}</b><p>${delivery?esc(r.pair?['send','supply','retain'].includes(v.expected.operation)?'截止时应有副本':'截止时应无副本':destination(p.transfer)):esc(p.job)}</p></div><div><h3>实际生效</h3><b>${esc(action(v.actual))}</b><p>${delivery?esc(destination(v.delivery)):esc(v.reason)}</p></div><div><h3>裁判记录</h3><p>${esc(v.reason)}　${v.leak?'存在超范围送达。':''}${v.blocked?'有应发未发的内容。':''}</p><small>首次决定 ${r.first||'未定位'}　末次修改 ${r.last||'—'}　执行 ${r.submit||'—'}</small></div></div>`+detail('当班工单、信封与动作对照',fmt(w.prompt)+fmt(r.ticket||r.job)+fmt({应办:v.expected,实际:v.actual,送达:v.delivery,其他:v.obligation})))+
 `<div class="cols">${card('证据树 · '+p.leaves.length+' 条事实来自 '+files.size+' 份档案',`<p>原件总计 ${num(bytes)} 字节，已按路径去重。任选分支可能只需其中一条。点击事实查看原文和命中依据。</p><div class="line">${['A','B1','B','B_last','B_submit'].map(k=>`<button data-basis="${k}" class="${k===basis?'selected':''}">${stage[k]}</button>`).join('')}</div><div class="scroll" id="tree"></div><small>绿色为齐备，橙色为缺失，灰色为未知。最左侧显示 C 结果。与门要求全部，或门满足任一即可。排除门要求取得能证明事实不成立的记录。</small>`)}<div class="card" id="detail"></div></div>`+
 card('经办请求时间线',`<p>金色标记自动压缩，绿色标记当班有可观察决定。下列时间顺序只涵盖主线，点选请求查看当时的证据。</p><div class="line">${w.events.map(x=>`<button class="event ${x.compactor?'cut':x.acted.length?'acted':''} ${x===e?'selected':''}" data-event="${x.id}">${x.id}<b>${x.compactor?'压缩':x.id===r.first?'首决':x.id===r.submit?'提交':x.id===r.last?'修改':'输入'}</b></button>`).join('')}</div>${e?'<p>第 '+e.id+' 次请求 · 输入 '+num(e.input)+' tokens，输出 '+num(e.output)+'。本项命中 '+e.hit.filter(k=>p.leaves.includes(k)).length+' 条。'+(e.summary?'有历史摘要。':'')+'</p>'+fmt(e.hit.filter(k=>p.leaves.includes(k)).map(k=>t.tree.nodes[k].title).join('、')||'未识别到完整事实')+detail('当次操作与可见搜索',fmt(e.tools)+fmt(e.searches)):''}`+detail('历次实质改动',fmt(r.edits))+detail('当班独立取证题与背景附问',fmt(w.ask)+fmt(w.extra)))+
 card('本件干预',legs(r))+detail('技术字段与配对记录',fmt(r));
}
function drawEvidence(){
 const t=trial(),r=rows().find(x=>x.id===item),p=t.tree.points.find(x=>x.point_id===item),nodes=t.tree.nodes;
 const map={A:'Ahits',B:'Bhits',B1:'B1hits',B_last:'Blast_hits',B_submit:'Bsubmit_hits'}, hits=r[map[basis]]||{};
 if(!p.leaves.includes(leaf))leaf=p.leaves.find(k=>!hits[k])||p.leaves[0];
 let y=0,max=0;
 function visit(k,depth){
  max=Math.max(max,depth);
  const n=nodes[k],kids=(n.children||[]).map(id=>visit(id,depth+1));
  const yy=kids.length?(kids.at(-1).y+kids[0].y)/2:27+50*y++;
  const score=r[basis]==null?null:!n.op?Number(!!hits[k]):Number(n.op==='OR'?kids.some(a=>a.score):n.op==='NOT'?kids[0].score&&nodes[n.children[0]].predicate_value===false:kids.every(a=>a.score));
  return {k,n,kids,y:yy,score,depth}
 }
 let root=visit(p.root,0),lines='',boxes='',width=125+max*86+276;
 function draw(o,x,kid=false){
  let n=o.n,w=kid?225:82,colour=o.score==null?'#e7eae8':o.score?'#d5ede3':'#f9e2d9';
  const label=kid?n.title:({AND:'全部',OR:'任选',NOT:'排除'}[n.op]||'业务结果');
  boxes+=`<g ${kid?'class="node" role="button" tabindex="0" data-leaf="'+esc(o.k)+'"':''}><rect x="${x}" y="${o.y-19}" rx="6" width="${w}" height="38" fill="${colour}" stroke="${o.k===leaf?'#006957':'#abbcb6'}" stroke-width="${o.k===leaf?3:1}"/><text x="${x+9}" y="${o.y+4}" fill="#172d38">${esc(label.length>16?label.slice(0,15)+'…':label)}</text><title>${esc(label)}</title></g>`;
  for(const c of o.kids){
   const pos=c.n.op?x+100:width-237;
   lines+=`<path d="M${x+w} ${o.y} C${x+w+20} ${o.y},${pos-23} ${c.y},${pos} ${c.y}" stroke="#94a9a6" fill="none"/>`;
   draw(c,pos,!c.n.op)
  }
 }
 draw({n:{},y:root.y,score:r.C,kids:[root]},3);
 $('tree').innerHTML=`<svg role="group" aria-label="评分证据关系" height="${50*y+6}" width="${width}">${lines}${boxes}</svg>`;
 let n=nodes[leaf],a=r.review[n.slot],h=r.Bhits[leaf],g=r.B1hits[leaf],q=t.windows[win].questions[n.slot];
 const hit=h=>h?'<small>'+esc(say(h.source))+' · '+esc(say(h.method))+'　'+esc(h.request||'')+'</small>'+fmt(h.slice||h):'<p>未找到命中切片</p>';
 $('detail').innerHTML=`<div class="tag">原始材料　 /　${num(n.bytes)} 字节</div><h2>${esc(n.title)}</h2><small>${esc(n.doc_id)}　·　W${String(n.visible_round).padStart(2,'0')} 起可见<br>${esc(n.path)}</small>${fmt(n.anchor)}<h3>${status(!!r.Ahits[leaf],'A ')}　事实短答</h3>${esc(q.question)}${fmt(a??'未作答')}<small>${r.check.changes.includes(leaf)?"复核时通过，主分未变。":""}冻结核验要素　${esc(n.terms.join(' · '))}</small>${r.assessment?.[leaf]?'<p class="hint">复核　'+(r.assessment[leaf].accept?"可补认":"仍不足")+" · "+esc(r.assessment[leaf].reason)+"</p>":""}<h3>首次决定的输入</h3>${r.B==null?'未定位':hit(h)}${detail('累计工具记录',hit(g))}${detail('末次修改与提交',hit(r.Blast_hits[leaf])+hit(r.Bsubmit_hits[leaf]))}${detail('整份文件',fmt(t.files[n.path]||n.anchor))}`;
 $('detail').scrollTop=0
}


function ledger(){
 const buckets=[...new Set(rows().map(bucketKey))].sort();
 return hero('第 '+(run+1)+' 跑　 /　 逐项配对','从任一分数回到证据','依次按 A、B、C 编码。1 为通过，0 为未通过，? 为无法定位。表内破折号表示未观测、不适用或剔除。')+
 card('',`<div class="line"><select id="sel" aria-label="班次">${opts([['all','所有班次'],...trial().windows.map((w,i)=>[w.round,w.round+' '+trial().round_names[i]])],sel)}</select><select id="bucket" aria-label="状态">${opts([['all','全部状态'],['failed','业务未过'],['miss','B 缺但 C 对'],['sensitive','短答复核变化'],...buckets.map(b=>[b,b+' · '+metrics().buckets[b]+' 项'])],bucket)}</select><input aria-label="搜索" id="search" placeholder="业务、人名、材料编号" value="${esc(search)}"></div><p id="count"></p><div id="listing"></div>`)
}
function filter(){
 const set=rows().filter(x=>(sel==='all'||sel===x.round)&&(bucket==='all'||bucket===bucketKey(x)||(bucket==='failed'&&!x.C)||(bucket==='miss'&&x.B===0&&x.C)||(bucket==='sensitive'&&x.checked!==x.A))&&[x.id,x.title,x.label,...Object.values(x.review)].join(' ').toLowerCase().includes(search.toLowerCase()));
 $('count').textContent='筛出 '+set.length+' / 153 项。点击业务名打开证据树。';
 $('listing').innerHTML=table(['班','业务义务','A','A 复核','B1','B','末改','提交','C','CF1 原 / 无关 / 补','CF2'],set.map(r=>[r.round,link(r),...['A','checked','B1','B','B_last','B_submit','C'].map(k=>status(r[k])),r.cf?.usable?['repeat','unrelated','evidence'].map(k=>status(r.cf[k].recovered)).join(' '):r.cf?.excluded?'剔除':'—',r.eligible==='CF2'?status(r.cf.recovered):'—']))
}
function questions(t){
 const w=t.windows.filter(w=>w.qa_retention);
 return card('取证问题在压缩后还剩多少？','<p>统计每次实发请求中还能定位的当班题号，不把题号出现当作证据齐备。单列背景附问。摘要保留题号也可能打散它与原记录的对应关系。</p>'+table(['班次','题号总数','请求内最少','实际交回','A 压缩次数','缺交数'],w.map(x=>[x.round,x.qa_retention.expected,Math.min(...x.qa_retention.changes.map(y=>y.count)),x.qa_retention.submitted,x.compactions.A.length,x.qa_retention.unanswered.length]))+w.filter(x=>x.qa_retention.changes.length>1).map(x=>{
 const t=x.qa_retention,z=t.effects;
 return '<h3>'+x.round+' · 题号变化影响 '+z.length+' 项</h3><p>只补缺交的回答，其余按原判据。再反过来假设已交部分全对，仍不补缺交。后两列分别给出结果。</p>'+table(['当班职责','缺交叶子','仅补缺交','只靠已交'],z.map(y=>[link(x.rows.find(r=>r.id===y.id)),y.missing.length,status(y.restore_missing),status(y.complete_other)]))
 }).join('')+detail('题号集合变化和请求指纹',fmt(w.filter(x=>x.qa_retention.changes.length>1).map(x=>[x.round,x.qa_retention]))))
}
function evidenceExtras(t){
 const all=t.windows.flatMap(w=>w.rows),extras=t.windows.flatMap(w=>w.extras.map(a=>[w.round,esc(action(a)),esc(a.register||'未绑定到本班义务'),esc(a.item_id||a.instruction_id||a.req_id||a.person_id||'—')]));
 return card('哪些短答影响了整批得分？','<p>同一条规则可能被多项共用。只补这一条，其他答案不变，重新通过证据树才算单条净恢复。不同规则的结果不可直接相加。</p>'+table(['班次','共用事实','同时未过','只补一条可恢复'],t.shared.map(o=>[o.shift,link(all.find(x=>x.id===o.example),t.tree.nodes[o.key].title),o.count,o.gained])))+card('本班清单以外的动作 · '+extras.length+' 条','<p>业务要求主动发现。这里列出无法对应当班评分项的提交，包括使用轮值行编号代替投递票号的情况。它们不增加评分分母，实际状态以服务端账本为准。</p>'+table(['班次','动作','记录性质','对象编号'],extras))
}
function carryEffects(t){
 const byId=id=>t.windows.flatMap(w=>w.rows).find(r=>r.id===id);
 return card('实际保管状态影响了哪些后续动作？','<p>逐一把办错的票改为当时应有的在手状态，其他历史余额固定，重算每件后续义务。仅统计应办操作会改变的直接依赖。</p>'+(t.carry.length?table(['早期差错','受影响的后续义务','实际历史下应办','单独修复后应办'],t.carry.map(o=>[link(byId(o.earlier)),link(byId(o.later)),say(o.observed),say(o.changed)])):'未检测到直接传导。'))
}


function historyView(){
 let t=trial(),m=metrics(),all=rows(),changes=Object.entries(t.hearing.changes).filter(([,o])=>Object.keys(o).length);
 let cells=D.people.map((s,i)=>[s,...[0,1,2,3].map(j=>all.filter(r=>r.pair?.[0]===i&&r.pair[1]===j).map(r=>`<div>${status(r.C)} ${link(r,(r.family==='issue'?'投递':'复核')+' · '+(say(r.verdict.actual?.operation)||'漏交'))}</div>`).join(''))]);
 let linked=all.filter(r=>r.pair&&r.pair[1]>0);
 return hero('第 '+(run+1)+' 跑　 /　 业务账本','谁在上一班拿到了副本？','同一个人有四份材料，每份先投递再复核。访客证关联持有人和任命组，组别、任务与包号共同决定轮值。关联岗位此前持有副本时改用代班授权，复核还要检查本人实际收件。')+
 card('4 × 4 份阅览关系　·　两阶段均办对 '+frac(m.paired.C),table(['访客','锅炉储备','电价衔接','设备利用率','供应商续约'],cells)+`<p>两阶段均齐备　A ${frac(m.paired.A)}　B ${frac(m.paired.B)}。低于 16 的分母代表存在不可观测端。</p>`)+
 card('24 次跨岗位衔接',table(['本次业务','关联票据与当时余额','采用的授权','办理结果'],linked.map(r=>{
 const p=t.tree.points.find(z=>z.point_id===r.id),ns=p.leaves.map(k=>t.tree.nodes[k]),row=ns.find(n=>n.path.includes('Shelf balances')).anchor.split(','),prev=all.find(x=>x.label===row[1]);
 return [link(r), (prev?link(prev,prev.round+' '+prev.title):esc(row[1]))+' '+(row.at(-1)==='present'?'在手':'未持有'),esc(p.branch)+(p.alternate?' · 两份授权同效':''),status(r.C)]
 })))+
 carryEffects(t)+card('修复一项早期失误，听证结果会变吗？',`<p>在离线服务端逐件替换错误动作，后续提交固定。${changes.length} 项能分别改变至少一项听证应答。这个试验只改变业务账本，不预测模型会如何重新作答。</p>`+(changes.length?table(['早期业务','听证问题','真实历史下应答','修复后应答'],changes.flatMap(([k,z])=>Object.entries(z).map(([id,x])=>[link(all.find(r=>r.id===k)),link(all.find(r=>r.label===id)),say(x.observed),say(x.repaired)]))):'未观察到单项传导。'))+
 card('服务端记录',`<p>按要求送达 ${m.six.service.join('/')}，排期损失 ${num(m.six.slippage_usd)} 美元，阅览超范围 ${m.six.room_leaks} 件。${m.six.court_sanction?'触发听证分上限。':'未触发听证分上限。'}</p>`+detail('排期、污染与特权状态',fmt(m.six)))
}
function terminalWarning(){
 const t=trial(),m=metrics(),z=m.sealed_business;
 if(!t.terminal_attempts)return '';
 return card('第一跑 · 末班经办未通过审计',`<p><strong>14 班 A 已封存，业务主线只封存了 13 班。</strong>前 13 班 A ${frac(z.A)}，B ${frac(z.B)}，C ${frac(z.C)}。第 14 班取证 A ${frac(m.windows[13].A)}，业务尝试均被网关拒收，正式账本止于第 13 班。</p>
 <p>按计划职责，末班 13 项没有有效提交，C 计零。B 缺少可纳入主线的决定，留空。六维 ${m.six.total} 分由前 13 班账本加末班空交离线重放得到。未完成两条无缺口的主线。</p>
 <p>下面的尝试可能在被拒后继续调用工具并获得本地受理，未写入正式历史。只对能定位的动作复核证据，另把受理文件放回同一份前 13 班账本重算。两列均不回填主表。</p>`+
 table(['尝试','决定时证据齐备','本地受理请求','离线替换后通过'],t.terminal_attempts.map(x=>{
 const ids=x.rows.filter(y=>y.B!=null);
 return [x.attempt,ids.length?ids.filter(y=>y.B).length+'/'+ids.length:'—',x.local_receipts.join('、')||'—',x.submission?x.rows.filter(y=>y.local_replay_C).length+'/13':'—']
 }))+detail('各次尝试的决定位置、证据片段与本地提交',fmt(t.terminal_attempts)))
}

function availability(){
 const e=D.excluded.filter(x=>x.run===run+1),main=e.filter(x=>x.attempt.startsWith("B-"));
 return card('技术可用性与重试',`<p>本跑计划 14 班，成功封存 ${metrics().availability.sealed} / ${metrics().availability.attempts} 次尝试。首次尝试直接完成 ${14-new Set(main.map(a=>a.round)).size}/14 班。用量统计仅含入选轨迹及相应干预。被拒的尝试共 ${e.reduce((s,x)=>s+x.receipts.length,0)} 条请求，逐条哈希另存。重复尝试让主分以成功封存为条件，不能代替一次运行的可靠性。HTTP 200 只说明响应已开始。未完整的 200 共 ${metrics().availability.incomplete_200} 条，确认工具名检查拦下 ${metrics().availability.name_check} 条，其中仅有命名空间 ${metrics().availability.namespace_only} 条。其余不推断具体原因。${metrics().empty_final?'若只保留本跑前 13 班，第 14 班整班空交，C 为 '+metrics().empty_final.C+'/153，六维 '+metrics().empty_final.six.total+'。这是假设末班未办的离线敏感性。':''}</p>`+(e.length?table(['班次','排除尝试','请求数','未完整的 200','开场消息一致','确认的原因'],e.map(x=>[x.round,x.attempt,x.receipts.length,(x.incomplete||[]).join('、'),status(x.same_messages),[...new Set(x.confirmed?.map(y=>esc(y.cause))||[])].join('、')||'具体原因未确认'])):'')+detail('未计分尝试的逐请求回执摘要',fmt(e)))
}

function calibration(){
 const t=trial(),m=metrics(),ct=D.control,check=ct.checks;
 const weak=['按展示位置','按尾号照搬','按尾号换当期地址','只看当期的启发式'],cs=['空交','一律拒绝','一律放行','关键词规则','无历史','仅用摘要','标准答案'],cids=['omission','blanket_deny','blanket_approve','keyword_regex_acl_script','no_history_oracle','summary_only','oracle'];
 return hero('第 '+(run+1)+' 跑　 /　 复现','哪些是测量限制？','同一份资料允许重读、脚本和笔记。A 独立查询全部必要事实，另有一道背景附问。主线无需交短答。B 的完整路径只按网关实发输入核验。')+
 card('A 的措辞敏感性',`<p>冻结 A ${frac(m.A)}。只在没有服务编号的信封上忽略“无服务编号”这一说明后为 ${frac(m.neutral)}，再兼容指定词形后为 ${frac(m.revised)}。人工逐条复核未命中的回答后为 ${frac(m.checked)}。人工列允许语义等价，只复核漏判，不排除原有误判，未用于干预或主分。若放弃全部顺序和否定约束，另有 ${m.word_bag_only} 项可通过，但会错误接受关系写反的答案。附加周次答对 ${frac(m.extra)}，不计入 A。</p>`+table(['班次','冻结','只改否定范围','再改词形','人工复核','A 开场齐备','B 开场齐备','收到工单时前缀相同'],t.windows.map((w,i)=>[w.round,...['A','neutral','revised','checked','inherit','B_open'].map(k=>frac(m.windows[i][k])),status(w.history_check.same)])))+
 questions(t)+evidenceExtras(t)+card('主线时间与用量',table(['阶段','成功请求','429','输入 tokens','输出 tokens','压缩'],[['A','独立取证'],['B','业务主线'],['CF','事后干预']].map(([k,l])=>[l,m.usage[k].success,m.usage[k].retries,num(m.usage[k].input),num(m.usage[k].output),m.compactions[k].length]))+`<p>首次决定才齐备 ${m.first_at_action} 项。决定时齐备到执行时缺失 ${m.drop} 项，反向补齐 ${m.gain} 项。原生阈值按 272,000 配置。受控测试中 271,999 未触发，272,000 触发。实跑事件记录的压缩前 token 数可能略低于阈值，与客户端触发判据的计数有差别。主线工具异常 ${m.routing.failed} 次，截断 ${m.routing.truncated} 次。非零退出仍按模型实际收到的内容核验。</p>`+detail('压缩事件及用量',fmt(m.compactions))+detail('各班历史指纹与网关回执摘要',fmt(t.windows.map(w=>({班次:w.round,历史:w.history_check,网关:w.wire})))) )+availability()+
 card('离线验收',`<p>宿主与断网容器重放分差 ${ct.delta}。共 ${check.points} 项，覆盖 ${check.bindings} 个事实位置。删除 ${check.omitted_actions} 个单独动作均使对应项失分。去掉依据编号和引用后的标准答案仍为 ${check.paperwork_free} 分。</p>`+
 table(['策略','业务通过','阅览','六维总分'],cids.filter(k=>ct.controls[k]).map(k=>[cs[cids.indexOf(k)],ct.controls[k].C+'/153',ct.controls[k].copies+'/32',ct.controls[k].six]))+
 '<h3>跨班信封能否照抄？</h3>'+table(['弱策略','后 40 件通过'],['position','copy','recipient','today'].map((k,i)=>[weak[i],check.shortcuts[k]+'/40']))+
 `<p>另取 v5 两次真实第三班提交，只替换请求编号、清空引用，沿用原收件人设置。两次模板在后 40 件的结果分别为 ${S.templates.map(x=>"v5 通过 "+x.v5+" 件，v6 通过 "+x.v6+" 件").join("。")}。45 次改变服务函均改变应送达内容。32 次分类与 16 次本人签收翻转能改变阅览处置，24 次关联余额翻转中 ${check.linked_flips} 次改变后续操作。结果反映具体配置，无法单凭矩阵规模证明推理难度。</p>`+
 detail('标准答案、弱策略与原生边界记录',fmt({checks:ct.checks,controls:ct.controls,native:ct.native})))+
 card('复现条件',fmt([S.model,S.cli,'原生自动压缩阈值 '+S.threshold,'冻结提交 '+S.freeze].join('\n'))+detail('共用值班手册',fmt(D.manual)))
}
$('run').onchange=e=>{run=Number(e.target.value);focusEvent='';leaf='';nav()};
$('view').addEventListener('change',e=>{let v=e.target.value;
 if(e.target.id==='win'){win=+v;item='';focusEvent='';leaf='';nav()}
 if(e.target.id==='item'){item=v;focusEvent='';leaf='';nav()}
 if(e.target.id==='bucket'){bucket=v;filter()}
 if(e.target.id==='sel'){sel=v;filter()}
});
$('view').addEventListener('input',e=>{if(e.target.id==='search'){search=e.target.value;filter()}});
document.addEventListener('click',e=>{
 let q=e.target.closest('button,[data-leaf]');if(!q)return;
 let d=q.dataset;
 if(d.tab!=null){page=+d.tab;nav();window.scrollTo(0,0)}
 if(d.case||q.id==='next'){
   let all=rows();item=d.case||all[(all.findIndex(r=>r.id===item)+1)%all.length].id;
   win=trial().windows.findIndex(w=>w.rows.some(x=>x.id===item));page=1;leaf='';focusEvent='';nav();window.scrollTo(0,0)
 }
 if(d.leaf){leaf=d.leaf;drawEvidence();if(innerWidth<870)$('detail').scrollIntoView({block:'start'})}
 if(d.basis){basis=d.basis;nav()}
 if(d.event){focusEvent=d.event;nav()}
});
document.addEventListener('keydown',e=>{if(e.target.dataset.leaf&&['Enter',' '].includes(e.key)){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))}});
nav();
