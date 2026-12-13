// Capture the real game with player controls. The debug API only seeds, steps and reads.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const [game, out, inspector] = process.argv.slice(2);
const { withBrowser, newPage } = require(path.resolve(inspector));
const hash = (bytes) => createHash('sha256').update(bytes).digest('hex');
const frames = [];
fs.mkdirSync(out, { recursive: true });

async function tour(browser, url, width, height, compact) {
  const { page: p, errors } = await newPage(browser, url, width, height);
  p.setDefaultTimeout(5000);
  const click = (s) => p.click(s);
  const tick = (ms) => p.evaluate((t) => window.__PVZ_DEBUG__.step(t), ms);
  const read = () => p.evaluate(() => window.__PVZ_DEBUG__.getState());
  const tile = (r, c) => '[data-row="' + r + '"][data-col="' + c + '"]';
  async function snap(name, origin, preview = false) {
    if (!preview) await p.mouse.move(1, 1);
    const state = await read();
    const png = await p.screenshot({ path: path.join(out, name + '.png') });
    const { stage, phase, ruleset, wave, elapsed, defeated } = state;
    frames.push({
      name,
      origin,
      width,
      height,
      stage,
      phase,
      ruleset,
      wave,
      elapsed,
      defeated,
      state_sha256: hash(JSON.stringify(state)),
      png_sha256: hash(png),
    });
    console.log(name, phase, wave, elapsed);
  }
  async function visit(i, ms) {
    await click('#journal');
    await click('[value=visits]');
    await p.locator('.act').nth(i).click();
    await tick(ms);
  }
  await p.evaluate(() => window.__PVZ_DEBUG__.setSeed(17217));
  if (compact) {
    await visit(2, 620);
    await snap('10-compact-pool', 'challenge');
  } else {
    await snap('01-day-lawn', 'menu');
    await click('[data-command=start]');
    await click('[data-plant=sunbloom]');
    await click(tile(0, 0));
    await click('[data-plant=seedcaster]');
    await click(tile(0, 1));
    await tick(8100);
    await p.keyboard.press('2');
    await p.hover(tile(1, 1));
    await snap('02-planting', 'normal', true);
    await p.keyboard.press('Escape');
    for (const [i, name] of [
      '03-orchard-gate',
      '04-lantern-vigil',
      '05-glasswater',
      '06-last-harvest',
    ].entries()) {
      if (i === 1) await click('[data-rules=season]');
      await visit(i, 620);
      await snap(name, 'challenge');
    }
    await click('#journal');
    await click('[value=crew]');
    await snap('07-field-guide', 'guide');
    await click('#close');
    await click('[data-stage=endless]');
    await click('[data-rules=classic]');
    await click('[data-command=start]');
    // Play from an empty board, buying the entire defence with earned sunlight.
    const actions = new Map([
      [0, ['sunbloom', 0]],
      [1, ['seedcaster', 0]],
      [4, ['seedcaster', 1]],
      [7, ['sunbloom', 1]],
      [14, ['sunbloom', 2]],
      [23, ['seedcaster', 2]],
      [28, ['sunbloom', 3]],
      [35, ['seedcaster', 3]],
      [38, ['sunbloom', 4]],
      [46, ['seedcaster', 4]],
      [54, ['twinpod', 0]],
      [62, ['twinpod', 1]],
      [90, ['burstpod', 2]],
      [97, ['burstpod', 3]],
      [104, ['burstpod', 4]],
    ]);
    let last = 0;
    for (const [time, [type, r]] of actions) {
      await tick(1000 * (time - last));
      last = time;
      const { sunDrops } = await read();
      for (let i = 0; i < sunDrops.length; i++) await p.locator('[data-sun-id]').last().click();
      if (type.endsWith('pod')) {
        await click(tile(r, 1));
        await click('[data-upgrade=' + type + ']');
      } else {
        await click('[data-plant=' + type + ']');
        await click(tile(r, type === 'sunbloom' ? 0 : 1));
      }
      assert(
        (await read()).plants.some((u) => u.type === type && u.row === r),
        'Could not grow ' + type,
      );
    }
    for (let i = 0; i < 7; i++) {
      await tick(8000);
      for (let n = (await read()).sunDrops.length; n > 0; n--)
        await p.locator('[data-sun-id]').last().click();
    }
    await tick(3060);
    await snap('08-final-wave', 'normal');
    await tick(40000);
    const end = await read();
    assert.equal(end.wave, 10);
    assert.equal(end.phase, 'won');
    assert(end.mowers.every(Boolean));
    await snap('09-victory', 'normal');
  }
  assert.deepEqual(errors, []);
  await p.context().close();
}
withBrowser(game, async (browser, url) => {
  await tour(browser, url, 1280, 800, false);
  await tour(browser, url, 820, 640, true);
  fs.writeFileSync(path.join(out, 'frames.json'), JSON.stringify(frames, null, 2) + '\n');
}).catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
