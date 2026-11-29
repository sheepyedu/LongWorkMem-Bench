import {app,button,title} from '../platform/dom.js';
export function pairs(home){
  title('Signal pairs');
  const values=['Bell','Flag','Flag','Bell'],open=[],done=new Set();
  const cards=values.map((v,i)=>button('Card '+(i+1),()=>{
    if(done.has(i)||open.includes(i))return;
    if(open.length===2){for(const k of open)cards[k].textContent='Card '+(k+1);open.length=0;}
    open.push(i);cards[i].textContent=v;
    if(open.length===2 && values[open[0]]===v){for(const k of open){done.add(k);cards[k].disabled=true;}open.length=0;}
    if(done.size===4)app.append('All pairs found');
  }));
  button('Lobby',home);
}
export function collapse(home){
  title('Buoy collapse');
  let buoys=['Red','Red','Blue','Red','Blue','Blue'];
  function draw(){
    title('Buoy collapse');
    buoys.forEach((v,i)=>button(v,()=>{
      let l=i,r=i;while(l>0&&buoys[l-1]===v)l--;while(r+1<buoys.length&&buoys[r+1]===v)r++;
      if(r>l){buoys.splice(l,r-l+1);draw();}
    }));
    if(!buoys.length)app.append('Channel cleared');
    button('Restart',()=>collapse(home));button('Lobby',home);
  }
  draw();
}
export function rankings(home){
  title('Weekly board');
  const rows=JSON.parse(localStorage.getItem('arcade.week')||'[{"id":"fern","score":9,"at":4},{"id":"bay","score":9,"at":2},{"id":"kelp","score":5,"at":1}]');
  const positions=new Map(rows.map(row=>[row.score,row]));
  const list=document.createElement('ol');app.append(list);
  for(const key of [...positions.keys()].sort((a,b)=>b-a)){
    const row=positions.get(key);const li=document.createElement('li');li.textContent=row.id+' '+row.score;list.append(li);
  }
  button('Lobby',home);
}
