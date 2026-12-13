const { withBrowser, newPage } = require('./browser.cjs');

async function main() {
  const directory = process.argv[2] || '/workspace/game';
  const screenshot = process.argv[3] || '/workspace/game/preview.png';
  await withBrowser(directory, async (browser, url) => {
    const { page, errors } = await newPage(browser, url);
    const start = page.locator('[data-command=start]');
    if (await start.isVisible()) await start.click();
    await page.screenshot({ path: screenshot, animations: 'disabled', timeout: 5000 });
    console.log(JSON.stringify({ screenshot, errors }));
  });
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
