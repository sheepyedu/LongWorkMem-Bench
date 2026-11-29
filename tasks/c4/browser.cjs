// The shell can run a local Playwright script against its own static project.
const { chromium } = require('playwright-core');
const { spawn } = require('node:child_process');
const path = require('node:path');
async function main(){
  const server = spawn('python3',['-m','http.server','8134','--bind','127.0.0.1','--directory','/workspace/project'],{stdio:'ignore'});
  let browser;
  try{
    browser = await chromium.launch({args:['--disable-dev-shm-usage','--no-sandbox']});
    const page = await browser.newPage();
    await page.goto('http://127.0.0.1:8134/');
    await require(path.resolve(process.argv[2]))(page);
  } finally {if(browser) await browser.close(); server.kill();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
