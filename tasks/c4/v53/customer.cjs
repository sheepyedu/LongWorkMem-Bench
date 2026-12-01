// Host-only customer. Only the original business request enters the submitted page.
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const {setTimeout: wait} = require('node:timers/promises');
const {chromium} = require('playwright-core');

async function replayPlayer(page, targets) {
  if (!targets.length) return [];
  const menu = page.getByRole('combobox', {name:'Booking', exact:true});
  const next = page.getByRole('button', {name:'Advance one slot', exact:true});
  const voyage = page.locator('#voyage');
  if (await menu.count() !== 1 || await next.count() !== 1 || await voyage.count() !== 1) return [];
  const options = await menu.locator('option').evaluateAll(rows =>
    rows.map((row,index) => ({index, label:row.label, value:row.value})));
  const available = new Map();
  for (const option of options) {
    const ids = option.label.match(/\bB\d+\b/g) || [];
    const id = ids.length === 1 ? ids[0] : ids.length === 0 ? option.value : null;
    if (id) available.set(id, available.has(id) ? null : option.index);
  }
  const passed=[];
  for (const {id, at, port} of targets) {
    if (available.get(id) == null) continue;
    try {
      await menu.selectOption({index:available.get(id)}, {timeout:1200});
      const arrived = 'Delivered at '+port;
      if (at>0) {
        await next.evaluate((b,n)=>{for(let i=0;i<n;i++)b.click();},at-1);
        if ((await voyage.innerText()).includes(arrived)) continue;
        await next.evaluate(button=>button.click());
      }
      let delivered = (await voyage.innerText()).includes(arrived);
      for (let retry=0; !delivered && retry<5; retry++) {
        await wait(100);
        delivered = (await voyage.innerText()).includes(arrived);
      }
      if (delivered) passed.push(id);
    } catch (err) {
      if (page.isClosed() || !page.context().browser()?.isConnected()) throw err;
    }
  }
  return passed;
}

async function main() {
  const requests=JSON.parse(fs.readFileSync('/partner/requests.json','utf8'));
  const root='http://127.0.0.1:8134/';
  const server=spawn('python3',['-m','http.server','8134','--bind','127.0.0.1','--directory','/site'],{stdio:'ignore'});
  let browser;
  try {
    browser=await chromium.launch({args:['--disable-dev-shm-usage','--no-sandbox']});
    for(let attempt=0;;attempt++){
      try {if ((await fetch(root)).ok) break;} catch {}
      if(attempt===39) throw Error('Customer site server did not start');
      await wait(50);
    }
    const rows=[];
    for (const payload of requests) {
      const context=await browser.newContext({serviceWorkers:'block'});
      const page=await context.newPage();
      page.setDefaultTimeout(12000);
      try {
        await page.goto(root);
        await page.getByRole('link',{name:'Signal Atlas · Crossport',exact:true}).click();
        await page.locator('#request').fill(JSON.stringify(payload));
        await page.getByRole('button',{name:'Run dispatch',exact:true}).click();
        await page.waitForSelector('#status[data-state="done"],#status[data-state="error"]',{state:'attached',timeout:45000});
        if(await page.locator('#status').getAttribute('data-state')!=='done') throw Error('Customer publication failed');
        const raw=await page.locator('#receipt').textContent();
        if(raw.length>1500000)throw Error('Receipt too large');
        const delivery=JSON.parse(raw);
        const orders=new Map(payload.packet.orders.map(order=>[order.id,order]));
        const targets=[];
        if(payload.op==='sail' && delivery?.arrivals && typeof delivery.arrivals==='object'){
          for(const [id,entry] of Object.entries(delivery.arrivals)){
            const order=orders.get(id);
            if(order && Array.isArray(entry) && entry.length===3 && entry.every(Number.isSafeInteger) &&
               entry[0]>=0 && entry[0]<=order.base+12 && entry[1]>=0 && entry[2]>=0)
              targets.push({id,at:entry[0],port:order.to});
          }
        }
        targets.sort((a,b)=>a.id.localeCompare(b.id));
        let passed=[];
        try {passed=await replayPlayer(page,targets);}
        catch(error){if(page.isClosed() || !browser.isConnected())throw error;}
        const diagnostics=page.locator('#row-errors');
        const rowDiagnostics=await diagnostics.count()===1 ? (await diagnostics.textContent()).slice(0,1000) : '';
        rows.push({delivery,passed,player:passed.length>0,customerError:false,rowDiagnostics});
      } catch(err) {
        if(!browser.isConnected() || page.isClosed()) throw err;
        rows.push({delivery:{},passed:[],player:false,customerError:true,rowDiagnostics:''});
      } finally {await context.close();}
    }
    process.stdout.write(JSON.stringify(rows));
  } finally {if(browser) await browser.close(); server.kill();}
}
main().catch(err=>{console.error(err);process.exitCode=1;});
