const fs = require('node:fs');
const path = require('node:path');
module.exports = async function(page) {
  const packet = JSON.parse(fs.readFileSync(path.join(__dirname,'packet.json'),'utf8'));
  await page.getByRole('link',{name:'Signal Atlas · Crossport'}).click();
  async function request(value) {
    await page.locator('#request').fill(JSON.stringify(value));
    await page.getByRole('button',{name:'Run dispatch'}).click();
    await page.waitForFunction(()=>['done','error'].includes(document.querySelector('#status').dataset.state));
    if(await page.locator('#status').getAttribute('data-state')==='error')
      throw Error(await page.locator('#status').textContent());
    return JSON.parse(await page.locator('#receipt').textContent());
  }
  const proposed=await request({op:'reserve',packet}), reserved={}, surveys={};
  let cash=packet.openingCash;
  const open=packet.orders.filter(o=>!Object.hasOwn(packet.locks,o.id));
  for(const w of [...new Set(open.map(o=>o.wave))].sort()){
    const mode=proposed[w];
    if(!['pilot','relief'].includes(mode))continue;
    const cost=packet.laws[open.find(o=>o.wave===w).lane].treasury.bond*(mode==='relief'?2:1);
    if(cost>cash)continue;
    cash-=cost;reserved[w]=mode;
    if(mode==='pilot')surveys[w]=(packet.turn+Number(w.split('W')[1]))%2;
  }
  const book=await request({op:'sail',packet,reserved,notice:{weather:'clear',surveys}});
  const sample=Object.entries(book.arrivals||{})[0];
  console.log(JSON.stringify({turn:packet.turn,reserved:Object.keys(reserved).length,reported:Object.keys(book.choices||{}).length,
    fields:Object.keys(book),sampleArrival:sample||null,cashier:book.accounts||null,historyDays:Object.keys(book.history||{})}));
};
