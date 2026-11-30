// Scoring 3.3. Each outcome opens a new browser context with its own partner data.
const assert = require("node:assert/strict");

async function preceding(p, marker, {bar, click}) {
  const target = bar(p, marker);
  await click(p, "Previous edition");
  try {
    await target.waitFor({timeout: 2500});
  } catch (error) {
    if (error.name !== "TimeoutError") throw error;
    // Some desks enter the newest publication before stepping to its predecessor.
    await click(p, "Previous edition");
    await target.waitFor();
  }
}

async function visibleChange(p, list, pattern) {
  await p.waitForFunction(({region, label}) => {
    const items = [...region.querySelectorAll('li,[role="listitem"]')];
    return items.some(el => el.getClientRects().length && new RegExp(label,"i").test(el.innerText));
  }, {region: await list.elementHandle(), label: pattern.source});
}

async function production(h) {
  const {turn, test, open, rows, feed, bar, btn, region, click, selection, setMove, published, book} = h;
  if (turn === 3) {
    for (const binding of ["focus", "inspection"]) {
      await test("tied-" + binding, async p => {
        const ids = ["M8", "b6", "m1"];
        const events = [1, 2, 0].map(i => ({...rows[0], id: ids[i], end: 23 - i}));
        await open(p, {data: {...feed, events}});
        for (const [from, key, to] of [[0,"Right",1],[1,"Right",2],[2,"Right",2],[2,"Left",1],[0,"Left",0]]) {
          await bar(p, ids[from]).click();
          await p.keyboard.press("Arrow" + key);
          if (binding === "focus") {
            const target = await bar(p, ids[to]).elementHandle();
            await p.waitForFunction(el => el === document.activeElement, target);
          } else {
            await region(p,"Voyage inspector").filter({hasText: ids[to]}).waitFor();
          }
        }
      });
    }
  }
  if (turn === 4) {
    for (const feature of ["filter", "optimization", "reset"]) {
      await test("fleet-" + feature, async p => {
        const events = rows.map((r,i) => ({...r, carrier: i < 2 ? "*" : "Outer fleet"}));
        await open(p,{data:{...feed, events}});
        const index = region(p,"Carrier index");
        await btn(index, feature === "reset" ? "Outer fleet" : "*").click();
        if (feature === "filter") {
          for (const r of events) await bar(p,r.id).waitFor({state:r.carrier === "*" ? "visible" : "hidden"});
        } else if (feature === "reset") {
          await bar(p,"E7").waitFor({state:"hidden"});
          await click(p,"All carriers");
          for (const r of events) await bar(p,r.id).waitFor();
        } else await selection(p,["E7","F2"],13);
      });
    }
  }
  if (turn === 6) {
    for (const feature of ["times", "extensions", "immutable"]) {
      await test("partner-" + feature, async p => {
        const partner = rows.map(r => ({...r, track:"customs-" + r.id, permits:{seals:[r.id,7]}}));
        const original = {edition:1, rows:partner};
        await open(p,{editions:[original]});
        await setMove(p,"F2",27,41);
        await click(p,"Publish board");
        const next = await published(p,2);
        if (feature === "immutable") return assert.deepEqual((await book(p))[0],original);
        assert.deepEqual(next.rows.map(r => r.id).sort(), partner.map(r => r.id).sort());
        for (const row of partner) {
          const saved = next.rows.find(r => r.id === row.id);
          if (feature === "times") assert.deepEqual([saved.start,saved.end],row.id === "F2" ? [27,41] : [row.start,row.end]);
          else for (const k of Object.keys(row).filter(k => !["start","end"].includes(k))) assert.deepEqual(saved[k],row[k]);
        }
      });
    }
  }
  if (turn === 9) {
    for (const feature of ["nested", "equivalence", "return"]) {
      await test("history-" + feature, async p => {
        const before = rows.map(r => ({...r, transit:{zone:4, seals:[7,1]}}));
        const after = before.map(r => ({...r,transit:{seals:[7,r.id === "J9" ? 6 : 1],zone:4}}));
        after.push({...rows[1],id:"Reserve"});
        const editions = [before,after,before].map((data,i)=>({edition:i+1,rows:data}));
        await open(p,{editions});
        await preceding(p,"Reserve",h);
        const panel = region(p,"Change register");
        const list = panel.getByRole("listitem");
        const waitLabel = pattern => h.visibleLabels ? visibleChange(p,panel,pattern) :
          list.filter({hasText:pattern}).waitFor();
        if (feature === "nested") await waitLabel(/\bChanged[\s:：]+J9\b/i);
        if (feature === "equivalence") {
          await waitLabel(/\bAdded[\s:：]+Reserve\b/i);
          for (const id of ["E7","F2","R4","K6"]) {
            const pattern = new RegExp("\\b" + id + "\\b");
            if (h.visibleLabels) assert.ok(!(await list.allInnerTexts()).some(line => pattern.test(line)));
            else assert.equal(await list.filter({hasText:pattern}).count(),0);
          }
        }
        if (feature === "return") {
          await click(p,"Live board");
          await bar(p,"Reserve").waitFor({state:"hidden"});
          assert.deepEqual(await book(p),editions);
        }
      });
    }
  }
}
module.exports = {production, preceding};
