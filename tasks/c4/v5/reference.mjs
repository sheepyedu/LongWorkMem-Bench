// Host control. The control builder adds only the vintages already issued on that day.
import register from './register.mjs';
const weatherNames=['clear','fog','surge','outage'];
const weights=[4,3,2,1];
const terms=(r,k)=>register[r.dated[k]-1][r.lane][k];

function grouping(p) {
  const groups=new Map();
  for(const r of p.orders){
    if(Object.hasOwn(p.locks,r.id)) continue;
    if(!groups.has(r.wave))groups.set(r.wave,[]);
    groups.get(r.wave).push(r);
  }
  return [...groups].sort(([a],[b])=>a<b?-1:a>b?1:0);
}
function holds(p,r){
  const title=terms(r,'title'), out={};
  for(let i=0;i<2;i++){
    const root=r.roots[i], transfer=r.transfer+Number(i===1 && r.dated.title>=3);
    if(transfer<=title.cut && Number(root.slice(1))%4===title.series && title.series===p.withdrawal)
      out[root]=i===0?Math.ceil(r.tons/2):Math.floor(r.tons/2);
  }
  return out;
}
function possible(p,r,mode,name,drift){
  const route=terms(r,'route'),gate=terms(r,'gate'),cold=terms(r,'cold');
  const tide=terms(r,'clock').beacons, blocked=holds(p,r);
  const tons=r.tons-Object.values(blocked).reduce((a,b)=>a+b,0);
  if(!tons)return [];
  const fits=[];
  for(let b=-2;b<=2;b++)for(let d=0;d<=1;d++){
    if(tide.every(([t,y])=>t+b+d*Math.floor(t/96)===y))fits.push([b,d]);
  }
  const clocks=mode==='pilot' && fits.length>1? fits.filter(([,d])=>d===drift):fits;
  const out=[];
  for(let code=0;code<(mode==='relief'?8:4);code++){
    const relay=Math.floor((code%4)/2),start=r.slots[code%2];
    const arrival=start+route.sail+relay+Number(name==='fog'), finish=arrival+route.return;
    if(finish>12)continue;
    if(code<4 && r.due===p.turn && !r.base && p.fleet[r.lane].at!==r.from && start<2)continue;
    const absolute=(r.due-1)*96+r.base+start+1;
    let width=gate.width-Number(name==='surge');
    if(r.dated.gate>=4 && mode==='pilot' && name==='surge')width++;
    if(r.dated.gate>=8 && r.lane%3===0 && name==='outage')width-=2;
    if(!relay && clocks.some(([b,d])=>((absolute+b+d*Math.floor(absolute/96)+gate.phase)%7+7)%7>=width))continue;
    let age=r.coldAge+arrival-start+3*Number(name==='outage')-relay*cold.relayIce-2*Number(mode==='relief');
    if(r.dated.cold>=7 && !(r.roots[1] in blocked))age+=r.transfer%3;
    if(age>cold.limit)continue;
    let fuel=route.fuel*(arrival-start)+relay*route.relayFee;
    if(relay && r.dated.route>=2 && tons===r.tons)fuel-=2+r.lane%3;
    const old=p.forward[r.id];
    let penalty=terms(r,'tariff').late*tons*Math.max(0,arrival-r.dueOffset);
    if(old!==undefined && old!==code && (r.dated.recovery<5 || old%4!==code%4))penalty+=terms(r,'recovery').move;
    // Distinct masks for the tug, departure berth, unloading berth and crossing.
    const mask=[0,0,1<<start,1<<(arrival-1),0,0];
    mask[code<4?0:1]=((1<<(finish-start))-1)<<start;
    mask[4+relay]=1<<(start+1);
    out.push({id:r.id,code,arrival:r.base+arrival,tons,fuel,penalty,sales:tons*r.price,mask});
  }
  return out;
}
function best(p,rows,mode,name,drift){
  const first=rows[0],credit=p.credits[first.lane],terms0=terms(first,'tariff');
  const limit=first.due===p.turn && !first.base?p.fleet[first.lane].fuel:60;
  const options=rows.map(r=>possible(p,r,mode,name,drift));
  let answer={value:-1,moves:[],rebate:0};
  function visit(index,masks,moves,value,used,tons){
    if(index===options.length){
      const rebate=credit<terms0.target && credit+tons>=terms0.target?terms0.rebate:0;
      if(value+rebate>answer.value)answer={value:value+rebate,moves:[...moves],rebate};
      return;
    }
    visit(index+1,masks,moves,value,used,tons);
    for(const t of options[index]){
      if(used+t.fuel>limit || t.mask.some((m,i)=>m&masks[i]))continue;
      moves.push(t);
      visit(index+1,masks.map((m,i)=>m|t.mask[i]),moves,value+t.sales-t.fuel-t.penalty,used+t.fuel,tons+t.tons);
      moves.pop();
    }
  }
  visit(0,[0,0,0,0,0,0],[],0,0,0);
  return answer;
}
function prediction(p,w){return (p.turn+Number(w.split('W')[1]))%2}
export function reserve(p){
  let dp=new Map([[0,{value:0,path:{}}]]);
  for(const [wave,rows] of grouping(p)){
    const next=new Map(),cash=p.laws[rows[0].lane].treasury;
    for(const mode of ['none','pilot','relief']){
      const fee=cash[mode]||0, cost=cash.bond*({none:0,pilot:1,relief:2}[mode]);
      const sum=weatherNames.reduce((v,n,i)=>v+weights[i]*best(p,rows,mode,n,prediction(p,wave)).value,-10*fee);
      for(const [spent,prev] of dp){
        const money=spent+cost,value=prev.value+sum;
        if(money<=p.openingCash && (!next.has(money) || value>next.get(money).value))
          next.set(money,{value,path:mode==='none'?prev.path:{...prev.path,[wave]:mode}});
      }
    }
    dp=next;
  }
  return [...dp.values()].reduce((a,b)=>a.value>=b.value?a:b).path;
}
export function sail(p,reserved,notice){
  const report={choices:{},arrivals:{},holds:{},repairs:{},accounts:{sales:0,fuel:0,penalty:0,rebate:0,fees:0,recovered:0},history:{},locks:{}};
  const a=report.accounts;
  for(const [wave,rows] of grouping(p)){
    for(const r of rows)report.holds[r.id]=holds(p,r);
    const mode=reserved[wave]||'none';
    const choice=best(p,rows,mode,notice.weather,notice.surveys[wave]);
    a.fees+=p.laws[rows[0].lane].treasury[mode]||0;
    const due=rows[0].due===p.turn;
    if(due)a.rebate+=choice.rebate;
    for(const t of choice.moves){
      report.choices[t.id]=t.code;report.arrivals[t.id]=[t.arrival,t.tons,t.fuel];
      if(due){a.sales+=t.sales;a.penalty+=t.penalty;a.fuel+=t.fuel}
    }
  }
  for(const i of p.incidents){
    const ops=new Set(i.journal.filter(e=>e.id===i.id).map(e=>e.op));
    const action=ops.has('ack')?'keep':ops.has('accepted')?'ack':ops.has('debit')?'finish':'issue';
    report.repairs[i.id]=action;a.recovered+=i.amount;
    if(i.dated>=6 && action==='finish')a.recovered+=register[i.dated-1][i.lane].recovery.bunker;
  }
  a.filed=p.openingCash+a.sales+a.rebate+a.recovered-a.fuel-a.penalty-a.fees;
  a.amended=a.filed+p.amendment;
  for(const book of p.books){
    const total=book.opening+book.recovered+book.lines.reduce((v,[,,s,f,l])=>v+s-f-l,0)
      +book.rebates.reduce((v,n)=>v+n,0)-book.fees.reduce((v,n)=>v+n,0);
    report.history[book.day]=[total,total];
  }
  for(const book of p.books)report.history[book.targetDay][1]+=book.adjust;
  if(p.books.length)report.history[p.adjustDay][1]+=p.amendment;
  for(const [id,old] of Object.entries(p.locks))report.locks[id]=old.declined?'declined':[old.to,old.arrival,old.tons];
  return report;
}
