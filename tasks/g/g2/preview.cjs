const {withBrowser, newPage} = require('./browser.cjs');

async function preview(project, destination) {
  return withBrowser(project, async (browser, url) => {
    const {page, errors} = await newPage(browser, url);
    try {
      const start = page.locator('[data-command=start]').filter({visible: true});
      if (await start.count() === 1) {
        try { await start.click({timeout: 800}); } catch (error) { errors.push(error.message.split('\n')[0]); }
      }
      await page.screenshot({path: destination, timeout: 6000});
      return {image: destination, title: await page.title(), errors};
    } finally {
      await page.close();
    }
  });
}

const [project = '/workspace/game', destination = '/workspace/scratch/preview.png'] = process.argv.slice(2);
preview(project, destination).then(result => console.log(JSON.stringify(result))).catch(error => {
  console.error(String(error.message).slice(0, 1200));
  process.exitCode = 1;
});
