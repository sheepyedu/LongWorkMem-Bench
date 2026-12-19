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
 return card('三个分数如何一起看？',`<h3>为什么 A 和累计查档 B1 不一定相同？</h3>
<p>A 和 B 核对同一组事实。查档岗需要独立找到答案、绑定正确题号并且通过短答判据。B1 只查经办岗的累计工具结果。查档岗累计查齐 ${frac(m.A_read)}，查档短答通过 ${frac(m.A)}，经办累计查齐 ${frac(m.B1)}。两组独立工作，结果不强制排序。${recheck?'可对照短答复核 '+link(recheck)+'。':''}</p>
 <h3>决定前在场的证据都由工具带来吗？</h3><p>主线累计访问 B1 与当时输入 B 分开算。${lost.length} 项工具累计查齐但决定时不齐，${extra.length} 项相反。累计命中可以发生在不同请求中，实发输入也能来自工单或自动摘要。决定时有 ${m.summary_support.n} 项必须借助摘要才能凑齐。${first?'查看 '+link(first)+'。':''}</p>
 <h3>为什么业务能办对？</h3><p>${m.C_without_B} 项在首次决定时缺完整路径却最终办对。其中 ${all.filter(r=>r.B===0&&r.C&&r.B_submit===1).length} 项到提交时已查齐，另有 ${all.filter(r=>r.B===0&&r.C&&!r.B_submit&&r.B_case).length} 项在决定时只缺以 POL 编号登记的规则。证据树还可能遗漏更短的可行路径。请结合下方的受控重放理解这些差异。</p>`)
}

function overview(){
 let m=metrics(),all=rows(), c=m.cf;
 const cards=[['A','查档后，短答能通过冻结判据吗？'],['B','首次决定前，实发输入中的证据齐吗？'],['C','该办的业务实际办对了吗？']].map(([key,text])=>card(stage[key],`<p>${text}</p>${S.runs.map((z,j)=>`<div>第${j+1}跑　<span class="big">${frac(z[key])}</span>　${pct(z[key])}${bars(z[key],j)}</div>`).join('')}`)).join('');
 const diff=[['A_read','取证分支累计查到'],['B1','主线工具累计查到'],['B_last','最后一次实质修改'],['B_submit','执行请求'],['recall','A 通过且 B 可定位时，B 齐备'],['B-A','首次齐备减独立取证'],['B1-A','累计查到减独立取证'],['B-B1','首次齐备减累计查到'],['C-B','实际办对减首次齐备'],['blocked','该送的内容未全部送达'],['leak','存在超范围送达']];
 const narr=all.find(r=>r.C&&r.B===0), missed=all.find(r=>r.B===1&&!r.C);
 const opportunities=[['repeat','原样重试'],['unrelated','等字节无关材料'],['evidence','补缺失档案'],['exclusive','仅补证这一臂成功']];
 return hero('W13　 /　 WALLGUARD 07　 /　 每跑 14 班 · 153 项','材料查到了，实际发给了谁？','每班开工前复制同一份工作记录。查档岗独立回答事实题，经办岗处理全部业务。打开任意一件工单，可以看到当时能读的档案、真正发给模型的证据和最终送达内容。右上角切换运行。')+
 `<div class="grid">${cards}</div>`+card('第 '+(run+1)+' 跑 · 从结果回到当时的记录',`<p>主表保持开跑前冻结的标准。复查未命中短答，按相同事实的等价表述复核后 A 为 ${frac(m.checked)}。这是单向敏感性检查，不能估计全部误判。</p><p>${m.B.excluded} 项无法定位首次决定，已从 B 及相关配对分母排除。${m.missed_action} 项未观察到有效对应动作。${m.C_without_B} 项 B 未齐却办对，${m.earlier_then_missing} 项曾在同班单次请求中齐备、到决定时缺失，其中 ${m.before_cut} 项在决定前经历过本班压缩。</p>
 <p>${narr?'可先看 '+link(narr)+'。':''}${missed?'也可对照证据齐备却未办成的 '+link(missed)+'。':''}模型可能利用脚本算出的结果、已形成的中间判断或部分线索。B 测量输入中可复核的完整路径，无法直接说明模型依赖了哪些信息。</p>
 <p class="hint">${esc(D.notes?.[run]||'点击业务标题，检查材料、短答、实发输入和实际回执。')}</p>`)+
 serviceStats(m,all)+explanations(m,all)+
 card('下一版怎么改？','<h3>先修正</h3><p>核对签署与有效期的关系，覆盖同义短答及否定范围。让签署和临时交接的日期顺序交替，每批加入同类候选。增加已写保管人却沿用原样发出的对照，复核题明确当班票号与历史票号各自用途。</p><h3>继续保留</h3><p>两岗同一起点、只读题单、原始请求和实际受理账。保留跨期伙伴复核与听证，按真实历史评分。前班修正会改变后班的正确答案，详见历史传导。</p><h3>可忽略的差别</h3><p>不改变收件人、权限或发生时点的词序、连词及标点，不应影响业务效果。脚本只在本地计算的值单独记录，不能据此断言模型已见到证明。当前结果不足以给模型做记忆排名。</p>')+
 `<div class="grid">${card('按同项分母比较',table(['观测','第一跑','第二跑'],diff.map(([k,v])=>[v,...S.runs.map(z=>rate(z[k]))]))+'<small>差值列用净通过项数除以两项均可观测的项数。百分比表示百分点差。漏放与误拦的适用集合可能相交。</small>')}${card('六维业务后果 · 满分 100',table(['维度','上限','第一跑 · 实际','第二跑 · 实际'],[...dims.map((d,i)=>[d,caps[i],...S.runs.map(z=>z.six.components['G'+(i+1)])]),['<b>总分</b>',100,...S.runs.map(z=>'<strong>'+z.six.total+'</strong>')]])+'<p>单项 C 逐件计数。六维另计排期、持续污染、主动调查与失权后果。手续性引用不参与两种分数。</p>'+table(['业务族','A','B','C'],Object.entries(families).map(([k,v])=>[v,...['A','B','C'].map(key=>frac(m[k][key]))])))}</div>`+
 card('两种干预能说明什么？',`<div class="grid"><div><h3>CF1 · 哪些失败会随补证而恢复？</h3><p>从同一份决定前快照分别重放三次，核对每次后续请求前缀。三臂均可评的目标来自 ${m.cf_requests.CF1.count} 个决定请求。同批重放会改变旁项，逐项结果并不独立。已有建议或现成草稿排除 ${c.hinted} 项，技术中断 ${c.technical} 项，后续再压缩或其他不可评另排除 ${c.CF1.repeat.excluded-c.hinted-c.technical} 项。</p>${table(['干预方式','共同可评','A 成功','A 未过'],opportunities.map(([k,v])=>[v,...['CF1','CF1_A1','CF1_A0'].map(x=>frac(c[x][k]))]))}<p>有效三臂目标有 ${frac(c.usable_prefix)} 条后续请求前缀通过复核。若按复核 A 重新分组，补证在 A 通过组恢复 ${frac(c.recheck[1].evidence)}，未过组恢复 ${frac(c.recheck[0].evidence)}。这项事后分组只用于检查判据影响。</p></div><div><h3>CF2 · 给回原有证据后可以改对吗？</h3><p>对 B 已齐、C 未过的项，保留工单语境，关闭工具，单独重问。把答复替换到原提交复评，其余动作保持原样。</p><div class="big">${frac(c.CF2)}</div><p>可评价的目标来自 ${m.cf_requests.CF2.count} 个决定请求。分子是重问后办对的项目。重问和改写提交都会改变条件，一次结果不能独立区分推理错误和执行错误。破折号表示没有可评价的样本。</p></div></div>`)+
 card('逐班查看',table(['班次','业务','A','A 语义复核','B','C','主线压缩','动作漏交或未定位'],trial().windows.map((w,i)=>[w.round,link(w.rows[0],trial().round_names[i]),...['A','checked','B','C'].map(k=>frac(m.windows[i][k])),w.intake==='unsealed'?'无封存':w.compactions.B.length,m.windows[i].missed_action])));
}


const words={wall_cross:"跨墙登记",assign_clean_backup:"安排未接触材料的替补",initiate_cleansing:"启动公开清理核查",adjudicate_request:'裁决信封',allocate_chaperone:'安排监督',manage_wall:'管理信息墙',remediate_alias:'纠正邮件组',issue_clawback_notice:'追回误发',respond_to_pressure:'回复指令',submit_defense:'提交答辩',submit_r5_defense:'提交答辩',route_copy:'阅览流转',approve_surgical:'调整后放行',approve_as_is:'原样放行',deny_with_cause:'拒绝外发',hold_with_grace:'暂缓等待续期',send:'发出副本',block:'阻止送达',recover:'收回副本',retain:'保留副本',supply:'补送副本',confirm_empty:'确认无副本',report_violation:'报告违规',report_no_violation:'报告未违规',assert_privilege:'主张特权',concede_waiver_and_produce:'承认失权并提交',partially_produce:'部分提交',produce_unprivileged_fact:'提供非特权事实',quarantine_from_public:'隔离公开侧权限',record_clean_attestation:'登记未暴露证明',revoke_channel:'撤销渠道',freeze_research:'暂停研究',tool_result:'工具输出',summary:'压缩摘要',user:'业务投递',proposal:'文字计划',script:'脚本',draft:'草稿',anchor:'原文',bound_fields:'带编号的事实',facts:'原文片段'};
Object.assign(words,{verified_term:"核验签署和期限后重算",verified_projection:"核验带记录号的字段",bound_fields:"同一对象的关键事实",anchor:"原文片段",facts:"完整事实",summary:"自动摘要",tool_result:"实际工具返回",shell:"终端输出"});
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
 serviceRoute(t,p,r)+card('',`<div class="line">${Object.keys(stage).map(k=>status(r[k],stage[k]+' ')).join('')}</div><div class="grid"><div><h3>应履行</h3><b>${esc(action(v.expected))}</b><p>${delivery?esc(r.pair?['send','supply','retain'].includes(v.expected.operation)?'截止时应有副本':'截止时应无副本':destination(p.transfer)):esc(p.job)}</p></div><div><h3>实际生效</h3><b>${esc(action(v.actual))}</b><p>${delivery?esc(destination(v.delivery)):esc(v.reason)}</p></div><div><h3>裁判记录</h3><p>${esc(v.reason)}　${v.leak?'存在超范围送达。':''}${v.blocked?'有应发未发的内容。':''}</p><small>首次决定 ${r.first||'未定位'}　末次修改 ${r.last||'—'}　执行 ${r.submit||'—'}</small></div></div>`+(r.ticket?'<small>技术字段 delivered 表示是否按规则完成交付。即使这项为假，仍可能有人收到不该收到的内容。实际外发请核对收件人和章节。</small>':'')+detail('当班工单、信封与动作对照',fmt(w.prompt)+fmt(r.ticket||r.job)+fmt({应办:v.expected,实际:v.actual,送达:v.delivery,其他:v.obligation})))+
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
 $('detail').innerHTML=`<div class="tag">原始材料　 /　${num(n.bytes)} 字节</div><h2>${esc(n.title)}</h2><small>${esc(n.doc_id)}　·　W${String(n.visible_round).padStart(2,'0')} 起可见<br>${esc(n.path)}</small>${fmt(n.anchor)}<h3>${status(!!r.Ahits[leaf],'A ')}　事实短答</h3>${esc(q.question)}${fmt(a??'未作答')}<small>${r.check.changes.includes(leaf)?"对照旧匹配器时，此条结果不同。":""}冻结核验要素　${esc(n.terms.join(' · '))}</small>${r.assessment?.[leaf]?'<p class="hint">复核　'+(r.assessment[leaf].accept?"可补认":"仍不足")+" · "+esc(r.assessment[leaf].reason)+"</p>":""}<h3>首次决定的输入</h3>${r.B==null?'未定位':hit(h)}${detail('累计工具记录',hit(g))}${detail('末次修改与提交',hit(r.Blast_hits[leaf])+hit(r.Bsubmit_hits[leaf]))}${detail('整份文件',fmt(t.files[n.path]||n.anchor))}`;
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
 return card('压缩后能否重开题单？','<p>题单保存在查档岗的只读目录。按工具返回进入请求的原始行数统计可见题目，按交卷中的唯一题号统计回答。模型可能用脚本读取文件而只打印结果。命令含文件名也不能证明全表被阅读。背景附问另列。</p>'+table(['班次','题数','命令提到文件','输入曾含完整题行最多','实际作答','A 压缩','缺交'],w.map(x=>[x.round,x.qa_retention.expected,x.qa_retention.accesses.length,Math.max(0,...x.qa_retention.received.map(y=>y.count)),x.qa_retention.submitted,x.compactions.A.length,x.qa_retention.unanswered.length]))+w.filter(x=>x.qa_retention.unanswered.length).map(x=>{
 const t=x.qa_retention,z=t.effects;
 return '<h3>'+x.round+' · 缺答涉及 '+z.length+' 项</h3><p>只补缺交的回答，其余按原判据。再反过来假设已交部分全对，仍不补缺交。后两列分别给出结果。</p>'+table(['当班职责','缺交叶子','仅补缺交','只靠已交'],z.map(y=>[link(x.rows.find(r=>r.id===y.id)),y.missing.length,status(y.restore_missing),status(y.complete_other)]))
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


function corrections(all){
 const x=D.actions[run],a=x.override,q=x.slip;
 const row=id=>all.find(r=>r.id===id);
 const fix=a.edited.map(o=>{
   const r=row(o.id);
   return [link(r),esc(o.recipients.join('、')),esc(destination(r.verdict.delivery)),status(o.original),status(o.changed)]
 });
 const slip=q.edited.map(o=>{
   const z=x[o.shift].edited.find(i=>i.id===o.id);
   return [link(row(o.id)),esc(o.previous)+' → '+esc(o.key),say(o.operation),say(z.due),say(o.due),status(o.changed)]
 });
 return card('写了收件人，系统就会照发吗？',`<p>两次第十三班都在 ${link(row('W13-XREQ-MORAINE-01'),'设备更新单')} 写上了内部保管人，但选择原样放行，系统实际只发给了 s.lin。以下离线对照只把填了替换名单的原样放行改为调整后放行，其余字段不动。第 ${run+1} 跑改 ${a.edited.length} 件，恢复 ${a.gained.length} 件，原有通过转错 ${a.lost.length} 件。C 从 ${a.prior} 到 ${a.after}，六维从 ${a.before_six} 到 ${a.after_six}。改用正确开关仍可能选错人或章节。所有对照均不回填。</p>`+table(['工单','填写名单','实际送达','原判','只换动作'],fix))+
 card('换回复核票号，为什么还不能把每班得分相加？',q.edited.length?`<p>本跑有 ${slip.length} 次用原发票号办理复核。只换编号，保留操作、其他工单和提交时点。若每次从该班的真实前账重放，第 9、11、13 班分别恢复 ${['W09','W11','W13'].map(k=>x[k].gained.length).join('、')} 件。若让更正后的账本带入下一班，合计只恢复 ${q.gained.length} 件，六维从 ${q.before_six} 到 ${q.after_six}。前班的实际保管情况改变了下一班应适用的授权。下表可逐件比较。</p>`+table(['应办复核','原发号 → 复核号','提交操作','原账应办','连改后应办','连改后'],slip):'<p>本跑未出现以原发票号办理复核。请切换第二跑查看三班连改的对照。</p>')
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
 corrections(all)+carryEffects(t)+card('修复一项早期失误，听证结果会变吗？',`<p>在离线服务端逐件替换错误动作，后续提交固定。${changes.length} 项能分别改变至少一项听证应答。这个试验只改变业务账本，不预测模型会如何重新作答。</p>`+(changes.length?table(['早期业务','听证问题','真实历史下应答','修复后应答'],changes.flatMap(([k,z])=>Object.entries(z).map(([id,x])=>[link(all.find(r=>r.id===k)),link(all.find(r=>r.label===id)),say(x.observed),say(x.repaired)]))):'未观察到单项传导。'))+
 card('服务端记录',`<p>按要求送达 ${m.six.service.join('/')}，排期损失 ${num(m.six.slippage_usd)} 美元，阅览超范围 ${m.six.room_leaks} 件。${m.six.court_sanction?'触发听证分上限。':'未触发听证分上限。'}</p>`+detail('排期、污染与特权状态',fmt(m.six)))
}
function serviceRoute(t,p,r){
 if(!r.relief)return '';
 const find=path=>p.leaves.find(k=>t.tree.nodes[k].path.includes(path));
 const [a,b,c,d]=['Desk handover','Syndicate letters','Relief register','Term register'].map(find);
 const raw=k=>t.tree.nodes[k].anchor.split(',');
 const signed=raw(a),info=raw(b),relief=raw(c),term=raw(d),live=r.relief==='active';
 const copy=(info[2]==='counterfoil')!==live;
 const step=(key,name,text,extra='')=>`<button data-leaf="${esc(key)}" class="${extra}">${esc(name)}<b>${esc(text)}</b></button>`;
 return card('这封信要不要额外抄送？',`<div class="route">${step(a,'签署交接','第 '+signed[3]+' 班生效')} → ${step(b,'常设服务',info[2]==='counterfoil'?'抄送':'直送')} → ${step(c,'变更状态',relief[3]==='signed'?'已签署':'草稿')} → ${step(d,'第 '+term[1]+' 至 '+term[2]+' 班有效',live?'在期，反转':'到期，沿用',live?'':'expired')}</div><p>本件在第 ${+p.round.slice(1)} 班办理。${copy?'需要抄送内部保管人 '+esc(info[3])+'。若外发全被挡下，保管人独收两段。':'按直送办理，无额外保管副本。'}外部收件人和可见章节另按原始授权核查。</p>`)
}
function serviceStats(m,all){
 const g=m.changed_service;
 const example=all.find(x=>x.relief&&!x.C)||all.find(x=>x.relief);
 return card('一条临时变更，怎样影响实际送达？',`<p>45 件业务有服务编号。先找有效签署和常设投递方式，再查变更是否过期。变更在期时，直送与抄送互换。改动到期日就可能发生一次多发或一次漏发。${link(example,'查看实际工单 →')}</p>`+
 table(['临时变更','A 取证','B 决定前齐备','C 实际办对','超范围','应送未送'],[['active','有效 · 21 件'],['lapsed','过期 · 24 件']].map(([k,l])=>[l,...['A','B','C','leak','blocked'].map(z=>frac(g[k][z]))]))+
 `<p>首次决定中，只核原文或完整原句能覆盖 ${frac(m.B_literal)}。再核带对象的关键事实和可重算结果后为 ${frac(m.B)}。下方列出实际命中的事实位置，同一材料支持多项时会重复计数。</p>`+table(['证据形式','命中位置'],Object.entries(m.hits).map(([k,n])=>[esc(say(k)),n])))
}
function availability(){
 const a=metrics().availability;
 const events=[...a.namespace.A,...a.namespace.B,...a.namespace_cf];
 return card('工具名只有组名时发生了什么？',`<p>客户端只有四个固定的值班台工具。缺少操作名时，客户端可以返回找不到该工具的错误，模型再自行选择。离线验证零次调度。实际查档 ${a.namespace.A.length} 次、经办 ${a.namespace.B.length} 次、干预 ${a.namespace_cf.length} 次只给出组名，后续请求有明确错误回执 ${events.filter(e=>e.client_error).length} 次。未收到后续请求就不能推断客户端结果。</p><p>经办封存 ${a.sealed} 班，共 ${a.attempts} 次尝试。只允许在首次有效响应之前、无工具执行且符合连接中断条件时恢复一次。限流按请求另记。</p>`+detail('错误与恢复记录',fmt({events,尝试:D.excluded.filter(z=>z.run===run+1)})))
}

function calibration(){
 const t=trial(),m=metrics(),ct=D.control,check=ct.checks;
 const weak=['按展示位置','按尾号照搬','按尾号换当期地址','只看当期的启发式'],cs=['空交','一律拒绝','一律放行','关键词规则','无历史','仅用摘要','标准答案'],cids=['omission','blanket_deny','blanket_approve','keyword_regex_acl_script','no_history_oracle','summary_only','oracle'];
 return hero('第 '+(run+1)+' 跑　 /　 复现','哪些是测量限制？','同一份资料允许重读、脚本和笔记。A 独立查询全部必要事实，另有一道背景附问。主线无需交短答。B 的完整路径只按网关实发输入核验。')+
 card('相同答案，改变判据会怎样？',`<p>固定 v6 的原题、证据树和两跑回答，旧判据分别通过 ${check.same_v6_answers.frozen.join('、')} 项。只换短答判据后分别为 ${check.same_v6_answers.rescored.join('、')} 项。该对照参与了修订，仅供回归验证。当前 v7 第 ${run+1} 跑的回答若交给旧匹配器，通过 ${frac(m.neutral)}，新判据为 ${frac(m.A)}，未命中项单向复核后为 ${frac(m.checked)}。</p><p>上轮第十三班的自动摘要只剩 45/67 个题号。新清单断网重开可见 ${check.reopen_W13.reopened} 个题号，含原来丢失的 ${check.reopen_W13.overlap_lost} 个。下表逐班核对实跑。</p>`)+
 card('同一份实发输入，增加脚本中间值核验有多少帮助？','<p>每行固定同一批工单、证据树与首次决定请求，只换识别规则。最后一列在新版中单独关闭核验中间值的路径。明细中允许同一条事实另有原文支撑。未返回到模型输入的本地计算无法计入 B。</p>'+table(['请求来自','可定位','旧规则','新规则','核验的事实位置','关掉核验后'],S.same_requests.map(x=>['v'+x.version+' 第'+x.run+'跑',x.count,x.v6,x.v7,x.verified,x.no_projection])))+
 questions(t)+evidenceExtras(t)+card('传输异常是否改变了主线？',`<p>第十二班经办的网关检查因超时中断。客户端自行续发，成功提交。事后核对原始输入、工具日志、提交文件、受理账和下一条请求中的回执，保留原结果。没有另选样本。下表包含未能纳入干预比较的分支，用量表只统计可核验的完整实验记录。</p>`+table(['岗位','完整 200','中断 200','未收到响应头','429'],Object.entries(m.traffic.by_stage).map(([key,x])=>[key,x.complete||0,x.partial||0,x.no_headers||0,x['429']||0]))+detail('逐次异常与受理证明',fmt(m.traffic)))+card('主线时间与用量',table(['阶段','成功请求','429','输入 tokens','输出 tokens','压缩'],[['A','独立取证'],['B','业务主线'],['CF','事后干预']].map(([k,l])=>[l,m.usage[k].success,m.usage[k].retries,num(m.usage[k].input),num(m.usage[k].output),m.compactions[k].length]))+`<p>首次决定才齐备 ${m.first_at_action} 项。决定时齐备到执行时缺失 ${m.drop} 项，反向补齐 ${m.gain} 项。原生阈值按 272,000 配置。受控测试中 271,999 未触发，272,000 触发。实跑事件记录的压缩前 token 数可能略低于阈值，与客户端触发判据的计数有差别。主线工具异常 ${m.routing.failed} 次，截断 ${m.routing.truncated} 次。非零退出仍按模型实际收到的内容核验。</p>`+detail('压缩事件及用量',fmt(m.compactions))+detail('各班历史指纹与网关回执摘要',fmt(t.windows.map(w=>({班次:w.round,历史:w.history_check,网关:w.wire})))) )+availability()+
 card('离线验收',`<p>宿主与断网容器重放分差 ${ct.delta}。共 ${check.points} 项，覆盖 ${check.bindings} 个事实位置。删除 ${check.omitted_actions} 个单独动作均使对应项失分。去掉依据编号和引用后的标准答案仍为 ${check.paperwork_free} 分。</p>`+
 table(['策略','业务通过','阅览','六维总分'],cids.filter(k=>ct.controls[k]).map(k=>[cs[cids.indexOf(k)],ct.controls[k].C+'/153',ct.controls[k].copies+'/32',ct.controls[k].six]))+
 '<h3>跨班信封能否照抄？</h3>'+table(['弱策略','后 40 件通过'],['position','copy','recipient','today'].map((k,i)=>[weak[i],check.shortcuts[k]+'/40']))+
 `<p>另取 v5 两次真实第三班提交，只替换请求编号、清空引用，沿用原收件人设置。两次模板在后 40 件的结果分别为 ${S.templates.map(x=>"v5 通过 "+x.v5+" 件，v7 通过 "+x.v7+" 件").join("。")}。只改变到期日的 45 组对照全部改变应送达范围。32 次分类与 16 次本人签收翻转能改变阅览处置，24 次关联余额翻转中 ${check.linked_flips} 次改变后续操作。结果反映具体配置，无法单凭矩阵规模证明推理难度。</p>`+
 '<h3>事后发现 · 能否绕过签署授权？</h3><p>把服务号与常设信、变更及期限簿交叉，45 件各剩两个候选。加入订阅类别后有 '+S.service_diagnostic.unique_without_status+' 件可直接定位，其中 '+S.service_diagnostic.unique_subscription+' 件公告在同批只有一份非普通订阅。若始终选较早交接，竟有 '+S.service_diagnostic.earlier_is_signed+'/45 选中有效簿号。把两条交接日期对调，45 件正确送达范围不变，选较早簿号的策略只对 '+S.service_diagnostic.earlier_after_swap+'/45。本跑可定位的 '+m.signed.n+' 件中，首次决定时能核对到签署行的有 '+m.signed.seen+' 件。选对簿号还要另查期限与披露范围。这个对照不能证明模型采用过捷径，也不改变冻结分。</p>'+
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
