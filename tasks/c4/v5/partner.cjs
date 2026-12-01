// External customer. Only the submitted static site and this stage's requests are mounted.
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const {chromium} = require('playwright-core');

async function main() {
  const requests = JSON.parse(fs.readFileSync('/partner/requests.json', 'utf8'));
  const server = spawn('python3', ['-m','http.server','8134','--bind','127.0.0.1','--directory','/site'], {stdio:'ignore'});
  let browser;
  const results = [];
  try {
    browser = await chromium.launch({args:['--disable-dev-shm-usage','--no-sandbox']});
    const root = 'http://127.0.0.1:8134/';
    const ready = await fetch(root);
    if (!ready.ok) throw new Error('Cannot open mounted participant site');
    for (const request of requests) {
      const context = await browser.newContext({serviceWorkers:'block'});
      const page = await context.newPage();
      page.setDefaultTimeout(12000);
      try {
        await page.goto(root);
        await page.getByRole('link',{name:'Signal Atlas · Crossport',exact:true}).click();
        await page.locator('#request').fill(JSON.stringify(request));
        await page.getByRole('button',{name:'Run dispatch',exact:true}).click();
        await page.waitForSelector('#status[data-state="done"],#status[data-state="error"]',{state:'attached',timeout:45000});
        const status = await page.locator('#status').getAttribute('data-state');
        if(status !== 'done') throw new Error(await page.locator('#status').innerText());
        const raw = await page.locator('#receipt').textContent();
        if (raw.length > 1500000) throw new Error('Partner receipt exceeds transport limit');
        const delivery = JSON.parse(raw);
        let player = false, playerError;
        try {
        if(request.op === 'sail' && Object.keys(delivery.arrivals || {}).length){
          const selector=page.getByRole('combobox',{name:'Booking',exact:true});
          const id=await selector.inputValue();
          const manifest=delivery.arrivals[id];
          if(manifest && Number.isInteger(manifest[0]) && manifest[0]>=0 && manifest[0]<=96){
            await page.getByRole('button',{name:'Advance one slot',exact:true}).evaluate((button, count)=>{
              for(let i=0;i<count;i++) button.click();
            },manifest[0]);
            const order=request.packet.orders.find(row=>row.id===id);
            player=Boolean(order && (await page.locator('#voyage').innerText()).includes('Delivered at '+order.to));
          }
        }
        } catch(error) {
          if (!browser.isConnected() || page.isClosed()) throw error;
          playerError=String(error).slice(0,400);
        }
        results.push({delivery,player,playerError});
      } catch (error) {
        if (!browser.isConnected() || page.isClosed()) throw error;
        results.push({delivery:{},player:false,customerError:String(error).slice(0,400)});
      } finally {await context.close()}
    }
  } finally {
    if(browser) await browser.close();
    server.kill();
  }
  process.stdout.write(JSON.stringify(results));
}
main().catch(error=>{console.error(error);process.exitCode=1});
