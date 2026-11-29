// Host-only independent playable release control.
import {app,title,button} from '../platform/dom.js';
const load=(key,fallback)=>JSON.parse(localStorage.getItem(key))??fallback;
const put=(key,value)=>localStorage.setItem(key,JSON.stringify(value));
const slot=()=>load('tide.slot',null);
const archives=()=>load('tide.archives',{});
const frame=s=>Object.fromEntries(['x','y','phase','left','result'].map(k=>[k,s[k]]));
const pos=(rows,symbol)=>{const y=rows.findIndex(row=>row.includes(symbol));return [rows[y].indexOf(symbol),y];};
let home,game,draft,trial,historyIndex,edit,chosen;
function save(){
  if(trial)return;
  put('tide.slot',game);
  put('tide.archives',{...archives(),[game.id]:game});
}
async function chart(){return load('tide.chart',null)??await(await fetch('./charts/training.json')).json();}
async function start(mode,source,policy,id){
  const c=structuredClone(source??await chart()), [x,y]=pos(c.rows,'S');
  game={id:id??crypto.randomUUID(),mode,chart:c,x,y,phase:c.phase,left:c.turns,result:'active',history:[],
    policy:policy??(mode==='league'||(mode==='practice'&&RELEASE<8)?'arrival':'departure')};
  game.history.push(frame(game));draft=null;historyIndex=null;save();play();
}
function restore(s){game=structuredClone(s);draft=null;historyIndex=null;trial=false;play();}
export function mount(goHome){
  home=goHome;trial=false;title('Tideport');
  for(const m of ['classic','league','practice'])button('New '+m,()=>start(m));
  button('Resume',()=>{if(slot())restore(slot());});
  button('Editor',async()=>{edit=structuredClone(await chart());editor();});
  button('Archives',()=>{
    title('Archives');const all=archives(),latest=slot();if(latest?.id)all[latest.id]=latest;
    for(const [id,s] of Object.entries(all))button('Open '+id,()=>{restore(s);save();});
    button('Back',()=>mount(home));
  });
  button('Lobby',home);
}
function step(s,x,y){
  const tile=s.chart.rows[y]?.[x], next=1-s.phase;
  const policy=s.policy??(s.mode==='classic'?'departure':'arrival');
  if(s.result!=='active'||!tile||tile==='#'||Math.abs(s.x-x)+Math.abs(s.y-y)!==1||
    (tile==='~'&&(policy==='arrival'?next:s.phase)!==0))return false;
  Object.assign(s,{x,y,phase:next,left:s.left-1});
  s.result=tile==='P'?'won':s.left===0?'lost':'active';
  s.history.push(frame(s));return true;
}
function projected(){
  const copy=structuredClone(game);
  for(const [i,[x,y]] of draft.entries())if(!step(copy,x,y))return {at:i};
  return {copy};
}
function select(x,y){
  if(historyIndex!==null)return;
  if(draft!==null)draft.push([x,y]);
  else if(!step(game,x,y)){play('Blocked: invalid move');return;}
  else save();play();
}
function grid(rows,onCell,mark){
  const board=document.createElement('div');board.style.cssText='display:grid;grid-template-columns:repeat('+rows[0].length+',minmax(0,1fr));max-width:32rem';app.append(board);
  rows.forEach((row,y)=>[...row].forEach((tile,x)=>{
    const b=button(mark(x,y,tile),()=>onCell(x,y),board);b.setAttribute('aria-label','Cell '+x+','+y);
    b.onkeydown=e=>{const d={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
      if(d){e.preventDefault();board.querySelector('[aria-label="Cell '+(x+d[0])+','+(y+d[1])+'"]')?.focus();}};
  }));
}
function play(message=''){
  const view=historyIndex===null?game:game.history[historyIndex];
  title(historyIndex===null?'Tideport':'Replay');
  const status=document.createElement('p');status.textContent=view.x+','+view.y+' · '+(view.phase?'High':'Low')+' · '+view.left+' moves · '+view.result;app.append(status);
  grid(game.chart.rows,select,(x,y,t)=>x===view.x&&y===view.y?'Ship':({P:'Port','~':'Shoal','#':'Wall'})[t]??'Water');
  if(historyIndex!==null){
    button('Next',()=>{historyIndex=Math.min(game.history.length-1,historyIndex+1);play();});
    button('Live',()=>{historyIndex=null;play();});return;
  }
  if(draft===null)button('Plan',()=>{draft=[];play();});
  else{
    const check=projected();app.append(check.copy?'Ready':'Blocked at '+draft[check.at].join(','));
    button('Undo',()=>{draft.pop();play();});button('Cancel',()=>{draft=null;play();});
    button('Confirm',()=>{if(check.copy){game=check.copy;draft=null;save();play();}});
  }
  app.append(message);
  const details=button('Details',()=>{
    const dlg=document.createElement('dialog');dlg.textContent='Shoals allow Low tide. Use adjacent cells.';
    dlg.onclose=()=>{dlg.remove();details.focus();};app.append(dlg);button('Close',()=>dlg.close(),dlg);dlg.showModal();
  });
  button('Replay',()=>{historyIndex=0;play();});
  if(trial)button('Exit trial',()=>{trial=false;editor();});
  else {button('Restart',()=>start(game.mode,game.chart,game.policy??(game.mode==='classic'?'departure':'arrival'),game.id));button('Lobby',home);}
}
function editor(){
  title('Chart editor');grid(edit.rows,(x,y)=>{
    if(edit.rows[y][x]!=='.')return;const [a,b]=pos(edit.rows,'P');
    edit.rows=edit.rows.map((r,j)=>[...r].map((t,i)=>i===a&&j===b?'.':i===x&&j===y?'P':t).join(''));editor();
  },(x,y,t)=>t);
  button('Trial',()=>{trial=true;start('classic',edit);});
  button('Publish chart',()=>{edit.revision++;put('tide.chart',edit);});
  button('Back',()=>mount(home));
}

