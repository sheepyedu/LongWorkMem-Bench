// Host-only fixtures. Every outcome starts with a fresh browser context.
const assert = require("node:assert/strict");
const phone = {width:360,height:740,mobile:true};
const row = (id,start,end,cargo,carrier="Rook") => ({
  id,start,end,cargo,carrier,rev:2,berth:"Pier",signal:"clear",
  customs:{zone:null,seals:[2,9],nested:{a:3,b:5}},
});
const data = {horizon:53,berths:["Pier"],events:[
  row("A2",2,10,4), row("a2",15,25,7), row("Brine",26,35,3,"Pilot"),
  row("Outer Passage Dispatch",40,53,10)
]};
const longId = data.events.at(-1).id;
const longBoard = { ...data,horizon:79,events:[...data.events,row("Late",67,79,8)] };

module.exports = async function watch(h) {
  const {turn,test,open,bar,btn,click,region,setMove,book,published,capture,retained,has,pigment,visiblePanel} = h;
  const send = (p,events) => p.evaluate(events => window.dispatchEvent(new CustomEvent("atlas:update",{detail:{events}})),events);
  async function focus(p,id) {
    const target=bar(p,id);
    await p.waitForFunction(el => el && document.activeElement===el, await target.elementHandle());
    await region(p,"Voyage inspector").filter({hasText:id}).waitFor();
  }
  async function cursor(p, span, m, load) {
    const plot=p.getByRole("img",{name:"Cargo profile",exact:true});
    await plot.scrollIntoViewIfNeeded();
    const box=await plot.boundingBox();
    const x=box.x+box.width*(m+.5)/span, y=box.y+box.height*.5;
    assert.ok(await plot.evaluate((el,[x,y])=>el.contains(document.elementFromPoint(x,y)),[x,y]),"profile pointer target");
    await p.mouse.click(x,y);
    const panel=await visiblePanel(p,"Load profile");
    await has(panel,"Minute "+m);
    await has(panel,"Total "+load);
    return plot;
  }
  async function sibling(p) {
    const q=await p.context().newPage();
    q.setDefaultTimeout(4500);
    await q.goto("http://127.0.0.1:8134/");
    await open(q,{data});
    return q;
  }
  async function desk(p) {
    await open(p,{data});
    await bar(p,"a2").click();
    await click(p,"Zoom in");
    await bar(p,"a2").focus();
    await p.keyboard.press("ArrowRight");
    await p.keyboard.press("ArrowRight");
    await focus(p,longId);
    await p.keyboard.press("Enter");
    const dialog=p.getByRole("dialog",{name:"Voyage desk",exact:true});
    await dialog.waitFor();
    const text=await dialog.innerText();
    assert.ok(text.includes(longId) && /\b40\b/.test(text) && /\b53\b/.test(text),"voyage identity and interval");
    assert.ok(await dialog.evaluate(el=>el.clientWidth >= el.scrollWidth-1 && el.getBoundingClientRect().right <= innerWidth+1),"handset dialog fit");
    return dialog;
  }
  if(turn===2) {
    await test("watch-domain",async p=>{
      await open(p,{data:longBoard});
      const plot=await cursor(p,79,77,8);
      await plot.press("ArrowRight"); await plot.press("ArrowRight");
      await has(await visiblePanel(p,"Load profile"),"Minute 78");
    },phone);
    await test("watch-ink",async p=>{
      await open(p,{data:longBoard});
      await pigment(p,p.getByRole("img",{name:"Cargo profile"}),[57,188,168],
        [[73.5/79,.35,.75,true],[62.5/79,.35,.75,false]]);
    });
  }
  if(turn===3) {
    await test("watch-revision-focus",async p=>{
      await open(p,{data}); await bar(p,"a2").click();
      await send(p,[row("B9",15,20,5),{...data.events[1],start:18,rev:4}]);
      await bar(p,"B9").waitFor(); await focus(p,"a2");
      await has(region(p,"Voyage inspector"),"18");
      await p.keyboard.press("ArrowLeft"); await focus(p,"B9");
    },phone);
    await test("watch-cancel-focus",async p=>{
      await open(p,{data}); await bar(p,"a2").click();
      await send(p,[{id:"a2",rev:7,cancelled:true}]);
      await bar(p,"a2").waitFor({state:"hidden"}); await focus(p,"Brine");
      await bar(p,longId).click(); await send(p,[{id:longId,rev:9,cancelled:true}]);
      await bar(p,longId).waitFor({state:"hidden"}); await focus(p,"Brine");
    });
  }
  if(turn===4) await test("watch-filter-refresh",async p=>{
    await open(p,{data}); await click(p,"Rook"); await bar(p,"a2").click();
    await click(p,"Zoom in"); const width=(await bar(p,longId).boundingBox()).width;
    await cursor(p,53,20,7); await bar(p,"a2").focus();
    await send(p,[{id:"a2",rev:4,cancelled:true},{...data.events[0],end:24,rev:5}]);
    await bar(p,"a2").waitFor({state:"hidden"}); await focus(p,longId);
    await bar(p,"Brine").waitFor({state:"hidden"});
    assert.ok(Math.abs((await bar(p,longId).boundingBox()).width-width)<2);
    const panel=await visiblePanel(p,"Load profile");
    await has(panel,"Minute 20"); await has(panel,"Total 4");
    await click(p,"Optimize"); await has(await visiblePanel(p,"Manifest"),"Load 14");
  },phone);
  if(turn===5) await test("watch-seal", async p=>{
    await open(p,{data}); await click(p,"Publish board"); const e=await published(p,1);
    const entries=await book(p); capture("watch",entries);
    assert.equal(e.horizon,53); assert.deepEqual([...e.rows].sort(byId),[...data.events].sort(byId));
  });
  if(turn===6) {
    await test("watch-keyboard-edit",async p=>{
      const dialog=await desk(p);
      await dialog.getByLabel("Start minute").fill("38");
      await dialog.getByLabel("End minute").fill("49");
      const apply=btn(dialog,"Apply move"); await apply.click(); await dialog.waitFor({state:"hidden"});
      await focus(p,longId); await click(p,"Publish board");
      const e=await published(p,1);
      assert.deepEqual([...e.rows].sort(byId),data.events.map(r=>r.id===longId?{...r,start:38,end:49}:r).sort(byId));
    },phone);
    await test("watch-keyboard-cancel",async p=>{
      const dialog=await desk(p); await dialog.getByLabel("Start minute").fill("33");
      await p.keyboard.press("Escape"); await dialog.waitFor({state:"hidden"});
      await focus(p,longId); await has(region(p,"Voyage inspector"),"40");
      assert.equal(await bar(p,longId).evaluate(el=>{
        const b=el.getBoundingClientRect(); return el.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2));
      }),true,"restored voyage hit target");
    },phone);
    await test("watch-partner-edit",async p=>{
      const editions=retained("watch"); await open(p,{data:longBoard,editions});
      await setMove(p,"A2",3,11); await click(p,"Publish board");
      const e=await published(p,2);
      assert.deepEqual((await book(p))[0],editions[0]);
      assert.deepEqual([...e.rows].sort(byId),data.events.map(r=>r.id==="A2"?{...r,start:3,end:11}:r).sort(byId));
    });
  }
  if(turn===7) {
    await test("watch-three-publishers",async p=>{
      await open(p,{data}); const b=await sibling(p),c=await sibling(p);
      await setMove(p,"A2",3,12); await setMove(b,"A2",4,13); await setMove(b,"a2",16,27);
      await setMove(c,"Brine",30,37); await click(p,"Publish board"); await published(p,1);
      await click(c,"Rebase"); await click(c,"Publish board"); await published(c,2);
      await click(b,"Publish board"); await region(b,"Board status").filter({hasText:/Conflict/i}).waitFor();
      await click(b,"Rebase"); await region(b,"Board status").filter({hasText:/Collision/i}).waitFor();
      await click(b,"Use latest"); await click(b,"Publish board");
      const e=await published(b,3); const starts=Object.fromEntries(e.rows.map(r=>[r.id,r.start]));
      assert.deepEqual(starts,{"A2":3,"a2":16,"Brine":30,[longId]:40});
      const ids=(await book(b)).map(e=>e.requestId); assert.ok(ids.every(id=>typeof id==="string"&&id.length)); assert.equal(new Set(ids).size,3);
    });
    await test("watch-ack-recovery",async p=>{
      await open(p,{data}); await p.evaluate(async()=> (await import("/publication.js")).interruptNext());
      await click(p,"Publish board"); await published(p,1);
      await region(p,"Board status").filter({hasText:/Pending/i}).waitFor();
      const q=await sibling(p); await setMove(q,"A2",3,11); await click(q,"Publish board"); await published(q,2);
      const before=await book(q);
      await p.goto("http://127.0.0.1:8134/"); await open(p,{data});
      await region(p,"Board status").filter({hasText:/Pending/i}).waitFor();
      await click(p,"Retry publication");
      await region(p,"Board status").filter({hasText:/Pending/i}).waitFor({state:"hidden"});
      assert.deepEqual(await book(p),before); assert.ok(before[0].requestId && before[0].requestId!==before[1].requestId);
    });
  }
  if(turn===8) {
    await test("watch-old-domain",async p=>{
      await open(p,{data:longBoard,editions:retained("watch")}); await cursor(p,53,51,10);
    });
    await test("watch-fresh-domain",async p=>{
      await open(p,{data}); await cursor(p,53,52,10);
      await p.route(url=>url.pathname==="/atlas-feed.json",r=>r.fulfill({json:longBoard}));
      await click(p,"New board"); await bar(p,"Late").waitFor();
      await has(await visiblePanel(p,"Load profile"),"Minute 0"); await cursor(p,79,75,8);
      await click(p,"Publish board"); const e=await published(p,1); assert.equal(e.horizon,79); assert.equal(e.gap,1);
    });
  }
  if(turn===9) {
    const editions=()=> {
      const old=retained("watch")[0];
      const later=structuredClone(old); later.edition=2; later.horizon=79; later.gap=1;
      for(const r of later.rows){
        if(r.id==="A2") r.customs.seals.reverse();
        if(r.id==="a2") delete r.customs.zone;
        if(r.id==="Brine") r.customs.nested.a=9;
        if(r.id===longId) r.customs={nested:{b:5,a:3},seals:[2,9],zone:null};
      }
      later.rows.push(longBoard.events.at(-1));
      return [old,later];
    };
    await test("watch-json-history",async p=>{
      const history=editions(); await open(p,{data:longBoard,editions:[...history,{...history[0],edition:3}]});
      await require("../v3/production.cjs").preceding(p,"Late",{bar,click});
      const list=region(p,"Change register").getByRole("listitem");
      // Preserve opaque ID case in distinct rows.
      const raw=(await list.allInnerTexts()).map(s=>s.trim().replace(/[\s:：]+/g," ").replace(/^\S+/,k=>k.toLowerCase())).sort();
      assert.deepEqual(raw,["changed A2","changed a2","changed Brine","added Late"].sort());
    });
    await test("watch-live-domain",async p=>{
      const history=editions(); await open(p,{data:longBoard,editions:history});
      await setMove(p,"Late",65,78); await cursor(p,79,74,8);
      await click(p,"Previous edition");
      try { await bar(p,"Late").waitFor({state:"hidden",timeout:2200}); }
      catch (error) { if(error.name!=="TimeoutError") throw error; await click(p,"Previous edition"); }
      await bar(p,"Late").waitFor({state:"hidden"}); await cursor(p,53,51,10);
      await click(p,"Live board"); await has(await visiblePanel(p,"Load profile"),"Minute 74");
      await has(region(p,"Voyage inspector"),"Late"); await click(p,"Undo move");
      await click(p,"Publish board"); const e=await published(p,3);
      assert.equal(e.horizon,79); assert.deepEqual([...e.rows].sort(byId),[...history[1].rows].sort(byId));
      assert.deepEqual((await book(p)).slice(0,2),history);
    },phone);
  }
};
function byId(a,b){return a.id<b.id?-1:a.id>b.id?1:0;}
