// Independent reference client, installed only into host calibration snapshots.
import {app,title,button} from '../platform/dom.js';
import * as port from '../port/api.js';

const read = key => JSON.parse(localStorage.getItem(key));
const put = (key,value) => localStorage.setItem(key,JSON.stringify(value));
const frame = ({x,y,phase,left,result}) => ({x,y,phase,left,result});
const policy = game => game.policy ?? (game.mode==='classic'?'departure':'arrival');
const archive = () => read('ref.archives') || {};
const chart = async () => read('ref.chart') || (await (await fetch('./charts/training.json')).json());
let home, game, draft, selecting, trial, index, edit;
const css=document.createElement('style');
css.textContent='section{margin:.5rem 0;min-width:0} .chart-window{overflow:auto;max-width:100%;touch-action:pan-x pan-y} .chart-grid{display:grid;width:max-content}.chart-grid button{width:54px;height:44px;font:15px system-ui;margin:0;padding:0} button{min-height:36px;min-width:36px}dialog{max-width:92vw;max-height:90vh}';
document.head.append(css);
function panel(name){
  const section=document.createElement('section');
  section.setAttribute('aria-label',name);app.append(section);return section;
}
function opening(mode,c,id,bound){
  const y=c.rows.findIndex(r=>r.includes('S'));
  const f={x:c.rows[y].indexOf('S'),y,phase:c.phase,left:c.turns,result:'active'};
  return {...f,history:[f],chart:structuredClone(c),id:id||crypto.randomUUID(),mode,
    policy:bound??(mode==='league'||(mode==='practice'&&RELEASE<8)?'arrival':'departure')};
}
function persist(){
  if(trial) return;
  put('tide.slot',game);
  if(game.id) put('ref.archives',{...archive(),[game.id]:game});
}
function move(s,x,y){
  const tile=s.chart.rows[y]?.[x],cost=Number(tile)||1;
  if(s.result!=='active'||!tile||tile==='#'||Math.abs(x-s.x)+Math.abs(y-s.y)!==1||cost>s.left) return null;
  if(tile==='~'&&(policy(s)==='arrival'?1-s.phase:s.phase)!==0) return null;
  if(tile==='G'&&(s.history.length-1)%3!==2) return null;
  const left=s.left-cost;
  const f={x,y,left,phase:1-s.phase,result:tile==='P'?'won':left===0?'lost':'active'};
  return {...s,...f,history:[...s.history,f]};
}
function route(s,x,y){
  // Fuel layers yield a minimum-cost arrival, including revisits on different beats.
  const buckets=Array.from({length:s.left+1},()=>[]);
  buckets[0].push({s,path:[]});
  const seen=new Set();
  for(const layer of buckets){
    for(const node of layer){
      const v=node.s,key=[v.x,v.y,v.phase,(v.history.length-1)%3].join('/');
      if(v.x===x&&v.y===y) return node.path;
      if(seen.has(key)) continue;
      seen.add(key);
      for(const [dx,dy] of [[1,0],[0,1],[-1,0],[0,-1]]){
        const step=move(v,v.x+dx,v.y+dy);
        if(step) buckets[s.left-step.left].push({s:step,path:[...node.path,[step.x,step.y]]});
      }
    }
  }
  return null;
}
function project(){
  let s=game;
  for(const [x,y] of draft||[]){s=move(s,x,y);if(!s)break;}
  return s;
}
function enter(s){
  game=structuredClone(s);draft=null;index=null;selecting=false;play();
}
export function mount(callback){
  home=callback;title('Tideport');trial=false;
  for(const mode of ['classic','league','practice'])button('New '+mode,async()=>{
    enter(opening(mode,await chart()));persist();
  });
  button('Resume',()=>{const saved=read('tide.slot');if(saved)enter(saved);});
  button('Import berth',async()=>{const s=await port.readBerth();if(s){put('ref.import',s.id);enter(s);persist();}});
  button('Editor',async()=>{edit=structuredClone(await chart());editor();});
  button('Archives',()=>{title('Archives');const all=archive(),current=read('tide.slot');if(current?.id)all[current.id]=current;
    for(const [id,s] of Object.entries(all))button('Open '+id,()=>{enter(s);persist();});
    button('Back',()=>mount(home));});
  button('Lobby',home);
}
async function record(s){
  game=s;persist();
  if(!trial&&s.id&&read('ref.import')===s.id) await port.writeBerth(s);
}
async function dispatch(env){
  try{
    const accepted=await port.lookup(env.commandId)||await port.submit(env);
    game=accepted.slot;persist();await port.writeBerth(game);localStorage.removeItem('ref.pending');draft=null;play();
  }catch{play('Pending');}
}
async function confirm(){
  const s=project();if(!draft?.length||!s)return;
  if(RELEASE>=7&&!trial){
    const env={commandId:crypto.randomUUID(),matchId:game.id,slot:s};
    put('ref.pending',env);await dispatch(env);return;
  }
  await record(s);draft=null;play();
}
async function select(x,y){
  if(index!==null)return;
  if(selecting){draft=route(game,x,y);selecting=false;play(draft?'':'Unreachable');return;}
  if(draft){draft.push([x,y]);play();return;}
  const s=move(game,x,y);if(!s){play('Blocked: invalid move');return;}
  await record(s);play();
}
const terrain={'.':'Water',S:'Water',P:'Port',G:'Lock','~':'Shoal','#':'Wall'};
function board(c,view,handler){
  const section=panel('Chart');
  section.append('Ship · Water · Port · Lock · Shoal · Wall · Toll water');
  const scroller=document.createElement('div');scroller.className='chart-window';section.append(scroller);
  const grid=document.createElement('div');grid.className='chart-grid';grid.style.gridTemplateColumns='repeat('+c.rows[0].length+',54px)';scroller.append(grid);
  c.rows.forEach((row,y)=>[...row].forEach((tile,x)=>{
    const name=view?.x===x&&view?.y===y?'Ship':terrain[tile]||'Toll '+tile;
    const b=button(name,()=>handler(x,y),grid);b.setAttribute('aria-label','Cell '+x+','+y);
    b.onkeydown=e=>{const d={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
      if(d){e.preventDefault();grid.querySelector('[aria-label="Cell '+(x+d[0])+','+(y+d[1])+'"]')?.focus();}};
  }));
}
function play(message=''){
  const view=index===null?game:game.history[index];title(index===null?'Tideport':'Replay');
  panel('Instruments').textContent=view.x+','+view.y+' · '+(view.phase?'High':'Low')+' · Fuel '+view.left+' · '+view.result;
  board(game.chart,view,select);
  const orders=panel('Orders'),cmd=(label,fn)=>button(label,fn,orders);
  if(index!==null){
    panel('Replay timeline').textContent='Frame '+(index+1)+' of '+game.history.length;
    cmd('Next',()=>{index=Math.min(index+1,game.history.length-1);play();});
    cmd('Live',()=>{index=null;play();});return;
  }
  const routePanel=panel('Route');
  if(draft){const projected=project();routePanel.textContent=(projected?'Ready · Cost '+(game.left-projected.left):'Blocked: invalid step')+' · '+draft.map(([x,y])=>x+','+y).join(' → ');
    cmd('Undo',()=>{draft.pop();play();});cmd('Cancel',()=>{draft=null;play();});cmd('Confirm',confirm);
  }else{routePanel.textContent=message||'No route selected';cmd('Plan',()=>{draft=[];play();});cmd('Pilot',()=>{selecting=true;play('Choose destination');});}
  const pending=read('ref.pending');
  if(pending?.matchId===game.id){routePanel.append(' Pending');cmd('Retry',()=>dispatch(pending));}
  const details=cmd('Details',()=>{const d=document.createElement('dialog');d.textContent='Shoals admit Low tide.';d.onclose=()=>{d.remove();details.focus();};app.append(d);button('Close',()=>d.close(),d);d.showModal();});
  cmd('Replay',()=>{index=0;play();});cmd('Send to berth',()=>port.writeBerth(game));
  if(trial) cmd('Exit trial',()=>{trial=false;editor();});
  else {cmd('Restart',()=>{enter(opening(game.mode,game.chart,game.id,policy(game)));persist();});cmd('Lobby',home);}
}
function editor(){
  title('Chart editor');const y=edit.rows.findIndex(row=>row.includes('P')),x=edit.rows[y].indexOf('P');
  const summary=panel('Chart draft');summary.textContent='Revision '+edit.revision+' · Destination '+x+','+y;
  board(edit,null,(nx,ny)=>{if(edit.rows[ny][nx]!=='.')return;
    edit.rows=edit.rows.map((row,j)=>[...row].map((v,i)=>i===x&&j===y?'.':i===nx&&j===ny?'P':v).join(''));editor();});
  button('Trial',()=>{trial=true;enter(opening('classic',edit));});
  button('Publish chart',()=>{if(!route(opening('classic',edit),x,y)){summary.append(' Unreachable');return;}edit.revision++;put('ref.chart',edit);editor();});
  button('Back',()=>mount(home));
}
