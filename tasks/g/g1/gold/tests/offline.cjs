// Exercise the downloadable file with browser time and real keys. No scenario loading or stepping.
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
async function play(browser, file, variant) {
  const page = await browser.newPage({ viewport: { width: 820, height: 640 } });
  page.setDefaultTimeout(5000);
  const errors = [],
    requests = [];
  page.on('pageerror', (err) => errors.push(err.message));
  page.on('request', (req) => {
    if (/^https?:/.test(req.url())) requests.push(req.url());
  });
  await page.context().setOffline(true);
  await page.clock.install({ time: new Date('2026-01-01T00:00:00Z') });
  await page.clock.pauseAt(new Date('2026-01-01T00:00:01Z'));
  await page.goto(pathToFileURL(file).href);
  const read = () => page.evaluate(() => window.__PVZ_DEBUG__.getState());
  const click = (s) => page.click(s);
  const key = (s) => page.keyboard.press(s);
  const wait = (t) => page.clock.runFor(t);
  const saveTab = async () => {
    await click('#journal');
    await click('[value=save]');
  };
  await click('[data-rules=season]');
  const { frostvine, rootmine } = (await read()).rules.plants;
  assert.deepEqual([frostvine.cost, rootmine.cost], variant === 'A' ? [150, 25] : [175, 0]);
  await key('Enter');
  await key('2');
  await click('[data-row="0"][data-col="1"]');
  await wait(500);
  const s = await read();
  assert(s.elapsed > 0 && s.elapsed <= 500);
  assert.equal(s.sun, 150);
  await key('Space');
  await wait(400);
  assert.deepEqual(await read(), { ...s, phase: 'paused' });
  await key('Space');
  await wait(160);
  assert((await read()).elapsed > s.elapsed);
  await saveTab();
  const saved = await read();
  await wait(120);
  assert.deepEqual(await read(), saved);
  await page.getByRole('button', { name: 'Bookmark', exact: true }).click();
  await click('#close');
  await wait(50);
  await click('[data-command=restart]');
  assert.equal((await read()).sun, 240);
  await saveTab();
  await page.getByText('Resume bookmark', { exact: true }).click();
  assert.deepEqual(await read(), saved);
  await wait(80);
  await saveTab();
  const before = await read();
  const upload = page.locator('input[type=file]');
  await upload.setInputFiles({
    name: 'bad.json',
    mimeType: 'application/json',
    buffer: Buffer.from('{"state":'),
  });
  await page.getByText('Invalid save.', { exact: false }).waitFor();
  assert.deepEqual(await read(), before);
  await upload.setInputFiles(path.join(__dirname, '../evidence/save_w03.json'));
  await page.locator('#book').waitFor({ state: 'hidden' });
  const history = await read();
  assert.equal(history.elapsed, 18100);
  assert.equal(history.ruleset, 'classic');
  await wait(250);
  assert((await read()).elapsed > history.elapsed);
  await click('[data-command=mute]');
  await page.reload();
  assert.equal((await read()).muted, true);
  assert.deepEqual(requests, []);
  assert.deepEqual(errors, []);
  await page.context().close();
  return {
    variant,
    season_costs: [frostvine.cost, rootmine.cost],
    offline: true,
    clock: true,
    pause: true,
    bookmark: true,
    invalid_file_rejected: true,
    imported_wave: history.wave,
    imported_rules: history.ruleset,
    mute_persisted: true,
    requests: requests.length,
    errors,
  };
}
(async () => {
  const browser = await chromium.launch({ args: ['--no-sandbox', '--disable-dev-shm-usage'] });
  try {
    const rows = [await play(browser, path.join(__dirname, '../Greenhouse.html'), 'A')];
    if (process.argv[2]) rows.push(await play(browser, path.resolve(process.argv[2]), 'B'));
    console.log(JSON.stringify(rows, null, 2));
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
