// Optional offline browser test. Run from a scratch directory with the two test dependencies.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync, mkdirSync, writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {join,resolve} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';

const require=createRequire(resolve('d08-browser.cjs'));
const {default:puppeteer}=await import(pathToFileURL(require.resolve('puppeteer-core')));
const output=resolve(process.argv[2]||'d08-browser');
const base=fileURLToPath(new URL('../',import.meta.url));
const expected=readFileSync(process.argv[3]||join(base,'exports/cat.glb'));
const hash=data=>createHash('sha256').update(data).digest('hex');
mkdirSync(output,{recursive:true});
const chromium=process.env.CHROME_BIN ? null : (await import(pathToFileURL(require.resolve('@sparticuz/chromium')))).default;
const browser=await puppeteer.launch({
  executablePath:process.env.CHROME_BIN || await chromium.executablePath(),
  args:chromium?.args||[],headless:true
});
const errors=[];
const frames={};
try {
  const page=await browser.newPage();
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',e=>{if(e.type()==='error') errors.push(e.text());});
  page.on('request',r=>{if(/^https?:/.test(r.url())) errors.push('Network request');});
  await page.setViewport({width:975,height:740});
  await page.goto(pathToFileURL(join(base,'pip.html')).href,{waitUntil:'load'});
  await page.waitForFunction(()=>document.querySelector('#message').hidden,{timeout:12000});
  const picture=name=>page.screenshot({path:join(output,'d08-'+name+'.png')});
  await picture('view');
  await page.click('#play');
  await page.waitForFunction(()=>Number(document.querySelector('input').value)>3,{timeout:6000});
  await page.click('#play');
  const canvas=await page.$('#preview');
  for (const frame of [1,14,29,40,70,97]) {
    await page.$eval('#scrub',(r,i)=>{r.value=i;r.dispatchEvent(new Event('input'));},frame);
    assert.equal(await page.$eval('#scrub',r=>Number(r.value)),frame);
    frames[frame]=hash(await canvas.screenshot({path:join(output,'d08-frame-'+frame+'.png')}));
  }
  assert.equal(frames[97],frames[1],'Animation did not return to rest');
  assert.equal(new Set(Object.values(frames)).size,5,'Expected four distinct moving poses and one rest pose');
  for(const angle of [0,155,13]){
    await page.click('[data-az="'+angle+'"]');
    assert.ok(await page.$eval('[data-az="'+angle+'"]',b=>b.getAttribute('aria-pressed')==='true'));
  }
  await page.click('[data-el="89.9"]');
  await picture('over');
  await page.click('#wire');
  assert.equal(await page.$eval('#wire',b=>b.getAttribute('aria-pressed')),'true');
  await page.mouse.move(451,335);
  await page.mouse.down();
  await page.mouse.move(536,206,{steps:4});
  await page.mouse.up();
  await page.mouse.wheel({deltaY:-116});
  await picture('wire');
  await page.click('#reset');
  await page.focus('canvas');
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('ArrowRight');
  await page.setViewport({width:375,height:730,isMobile:true,hasTouch:true});
  await page.waitForFunction(()=>document.querySelector('#message').hidden,{timeout:12000});
  await picture('narrow');
  const data=await page.evaluate(async()=>{
    const binary=await (await fetch(document.querySelector('#dl').href)).arrayBuffer();
    const digest=await crypto.subtle.digest('SHA-256',binary);
    return {download:Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join(''),
            mobileWidth:document.body.scrollWidth,resetFrame:Number(document.querySelector('#scrub').value)};
  });
  assert.equal(data.mobileWidth,375);
  assert.equal(data.resetFrame,1);
  assert.equal(hash(expected),data.download);
  assert.deepEqual(errors,[]);
  const report={browser:await browser.version(),desktopWidth:975,...data,canvas_sha256:frames,errors};
  writeFileSync(join(output,'browser.json'),JSON.stringify(report,null,2)+'\n');
  console.log(report.browser,'offline playback, loop closure, all presets and byte-identical GLB verified');
} finally {
  await browser.close();
}
