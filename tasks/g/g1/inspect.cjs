const fs = require('node:fs');
const { withBrowser, newPage } = require('./browser.cjs');

const command = (name) => '[data-command="' + name + '"]';
const card = (name) => '[data-plant="' + name + '"]';
const cell = (row, col) => '[data-row="' + row + '"][data-col="' + col + '"]';
const region = (name) => '[data-region="' + name + '"]';
const stageControl = (name) => '[data-stage="' + name + '"]';
const ruleControl = (name) => '[data-rules="' + name + '"]';
const plant = (type, row, col, fields = {}) => ({ id: type + '-' + row + '-' + col, type, row, col, ...fields });
const zombie = (type, row, x, fields = {}) => ({ id: type + '-' + row + '-' + x, type, row, x, ...fields });
const has = (items, id) => items.some(item => item.id === id);
const at = (state, row, col, type) => state.plants.some(item => item.row === row && item.col === col && item.type === type);
const near = (a, b, tolerance = 0.03) => Math.abs(a - b) <= tolerance;
const canonical = value => JSON.stringify(value, (_, item) =>
  item && typeof item === 'object' && !Array.isArray(item)
    ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b)))
    : item);
const equal = (a, b) => canonical(a) === canonical(b);
const result = (pass, actual) => ({ pass: Boolean(pass), actual });
const saveFields = [
  'stage', 'phase', 'rows', 'cols', 'sun', 'elapsed', 'wave', 'waveCount',
  'plants', 'zombies', 'sunDrops', 'mowers', 'cooldowns', 'gravestones',
  'ruleset', 'rules', 'speed', 'unlocked',
];
const projection = state => Object.fromEntries(saveFields.map(key => [key, state[key]]));

class Desk {
  constructor(page, errors) { this.page = page; this.errors = errors; }
  async api(name, ...args) {
    return this.page.evaluate(([method, values]) => {
      const api = window.__PVZ_DEBUG__;
      if (typeof api?.[method] !== 'function') throw new Error('Missing browser contract method ' + method);
      return api[method](...values);
    }, [name, args]);
  }
  read() { return this.api('getState'); }
  async set(fixtures = {}) {
    await this.page.evaluate(() => window.__PVZ_DEBUG__.setSeed?.(17217));
    return this.api('loadScenario', { stage: 'day', ruleset: 'classic', wave: 0, ...fixtures });
  }
  async tick(ms) {
    if (await this.page.evaluate(() => typeof window.__PVZ_DEBUG__.step === 'function')) {
      await this.api('step', ms);
    } else {
      await this.page.clock.runFor(ms);
    }
  }
  click(selector) { return this.page.locator(selector).click(); }
  visible(selector) { return this.page.locator(selector).first().isVisible(); }
  tile(row, col) { return this.click(cell(row, col)); }
  async plant(type, row, col) { await this.click(card(type)); await this.tile(row, col); }
  async start(stage = 'day', ruleset) {
    if (await this.visible(stageControl(stage))) await this.click(stageControl(stage));
    if (ruleset) await this.click(ruleControl(ruleset));
    await this.page.evaluate(() => window.__PVZ_DEBUG__.setSeed?.(17217));
    await this.click(command('start'));
  }
  async collect() {
    for (const drop of (await this.read()).sunDrops) {
      await this.click('[data-sun-id="' + drop.id + '"]');
    }
  }
}

async function capture(desk) {
  await desk.start('day');
  await desk.plant('seedcaster', 0, 1);
  await desk.plant('sunbloom', 1, 1);
  await desk.tick(18100);
  await desk.plant('barkshield', 1, 3);
  const state = await desk.read();
  if (state.wave !== 2 || state.phase !== 'playing' || !at(state, 0, 1, 'seedcaster') ||
      !at(state, 1, 1, 'sunbloom') || !at(state, 1, 3, 'barkshield') ||
      !(state.cooldowns.barkshield > 0) || state.sunDrops.length === 0) {
    throw new Error('Could not capture a playable Wave 2 board');
  }
  return { save: await desk.api('exportSave'), state: projection(state) };
}

async function verifyBaseline(desk, input) {
  const current = (await desk.read()).rules;
  const baseline = { plants: input.plants, zombies: input.zombies };
  return Object.entries(baseline).flatMap(([kind, definitions]) =>
    Object.entries(definitions).flatMap(([type, fields]) =>
      Object.entries(fields).filter(([field, expected]) => !equal(expected, current?.[kind]?.[type]?.[field]))
        .map(([field]) => [kind, type, field].join('.'))));
}

async function play(desk, stage) {
  await desk.start(stage);
  let state = await desk.read();
  if (state.stage !== stage || state.wave !== 1 || state.waveCount !== 3 || state.phase !== 'playing') {
    return { stage, startedStage: state.stage, wave: state.wave, phase: state.phase, resultVisible: false };
  }
  await desk.plant(stage === 'night' ? 'mooncap' : 'sunbloom', 0, 0);
  for (let row = 0; row < state.rows; row++) {
    if (state.stage === 'pool' && [2, 3].includes(row)) {
      if (state.sun >= 20 && !state.cooldowns.floatleaf) await desk.plant('floatleaf', row, 1);
    }
    if (state.sun >= 90 && !state.cooldowns.seedcaster) await desk.plant('seedcaster', row, 1);
    else if (stage === 'night' && !state.cooldowns.sporecap) await desk.plant('sporecap', row, 2);
    await desk.tick(8100);
    await desk.collect();
    state = await desk.read();
  }
  const remainingSeconds = stage === 'night' ? 165 : 90;
  for (let round = 0; round < remainingSeconds && state.phase === 'playing'; round++) {
    await desk.tick(1000);
    await desk.collect();
    state = await desk.read();
    for (const zombie of state.zombies) {
      if (zombie.x <= 2 || state.cooldowns.seedcaster || state.sun < 90) continue;
      const col = Math.max(0, Math.floor(zombie.x) - 2);
      if (at(state, zombie.row, col, 'seedcaster') || state.plants.some(item => item.row === zombie.row && item.col === col && item.type !== 'floatleaf')) continue;
      if (stage === 'pool' && [2, 3].includes(zombie.row) && !at(state, zombie.row, col, 'floatleaf')) {
        if (state.sun < 110 || state.cooldowns.floatleaf) continue;
        await desk.plant('floatleaf', zombie.row, col);
      }
      await desk.plant('seedcaster', zombie.row, col);
      break;
    }
    state = await desk.read();
  }
  return { stage, wave: state.wave, phase: state.phase,
    resultVisible: state.wave === 3 && await desk.visible('[data-result]') };
}

async function board(desk, stage, expectedRows) {
  await desk.start(stage);
  const current = await desk.read();
  const visible = await desk.page.locator('[data-row][data-col]').evaluateAll(items => items.every(item => {
    const area = item.getBoundingClientRect();
    const target = document.elementFromPoint((area.left + area.right) / 2, (area.top + area.bottom) / 2);
    return area.width > 20 && area.height > 20 && (item === target || item.contains(target));
  }));
  const count = await desk.page.locator('[data-row][data-col]').count();
  const coords = await desk.page.locator('[data-row][data-col]').evaluateAll(items => items.map(item => item.dataset.row + ',' + item.dataset.col));
  const water = await desk.page.locator('[data-row][data-col][data-water]').evaluateAll(items => items.map(item => Number(item.dataset.row)));
  const expected = Array.from({ length: expectedRows * 9 }, (_, i) => Math.floor(i / 9) + ',' + i % 9);
  const correctWater = stage === 'pool' ? water.length === 18 && water.every(row => row === 2 || row === 3) : water.length === 0;
  return result(current.stage === stage && current.rows === expectedRows && current.cols === 9 &&
    count === expectedRows * 9 && expected.every(key => coords.includes(key)) && visible && correctWater,
  { stage: current.stage, rows: current.rows, cols: current.cols, count, visible, water });
}

const checks = {
  async boot(desk) {
    const state = await desk.read();
    return result(desk.errors.length === 0 && ['menu', 'playing'].includes(state.phase) &&
      await desk.visible(command('start')) && await desk.visible(region('board')),
    { phase: state.phase, errors: desk.errors });
  },
  day_board: desk => board(desk, 'day', 5),
  async placement(desk) {
    const drop = { id: 'reward', row: 0, col: 1, value: 20, source: 'sky' };
    await desk.set({ sun: 100, sunDrops: [drop] });
    await desk.collect();
    await desk.plant('seedcaster', 0, 0);
    const paid = await desk.read();
    await desk.plant('sunbloom', 0, 1);
    const unaffordable = await desk.read();
    await desk.set({ sun: 100, plants: [plant('seedcaster', 0, 0)] });
    await desk.plant('sunbloom', 0, 0);
    const blocked = await desk.read();
    await desk.click(command('shovel'));
    await desk.tile(0, 0);
    const erased = await desk.read();
    await desk.set({ sun: 100 });
    await desk.plant('sunbloom', 1, 2);
    await desk.tick(8050);
    const beforeHarvest = await desk.read();
    const plantDrop = beforeHarvest.sunDrops.find(drop =>
      drop.row === 1 && drop.col === 2 && drop.source === 'plant' && drop.value === 20);
    if (plantDrop) await desk.click('[data-sun-id="' + plantDrop.id + '"]');
    const harvested = await desk.read();
    return result(paid.sun === 30 && paid.sunDrops.length === 0 && at(paid, 0, 0, 'seedcaster')
      && !at(unaffordable, 0, 1, 'sunbloom') && unaffordable.sun === 30
      && at(blocked, 0, 0, 'seedcaster') && !at(blocked, 0, 0, 'sunbloom') && blocked.sun === 100
      && !at(erased, 0, 0, 'seedcaster') && plantDrop && harvested.sun === beforeHarvest.sun + plantDrop.value,
    { paid: paid.sun, unaffordable: unaffordable.plants, blocked: blocked.plants, erased: erased.plants,
      plantDrop: plantDrop ?? null, harvested: harvested.sun });
  },
  async frostvine(desk, input, season = 'classic', expectedSlow = 0.50) {
    await desk.set({ ruleset: season, plants: [plant('frostvine', 0, 1)], zombies: [zombie('shambler', 0, 7, { health: 1000 })] });
    await desk.tick(1100);
    const hit = await desk.read();
    await desk.click(command('shovel'));
    await desk.tile(0, 1);
    await desk.tick(900);
    const chilled = await desk.read();
    await desk.tick(4000);
    const warm = await desk.read();
    const slowTime = hit.zombies[0]?.slowed;
    const distance = hit.zombies[0]?.x - chilled.zombies[0]?.x;
    return result(near(distance, 0.37 * (1 - expectedSlow) * 0.9, 0.04) &&
      slowTime > 3700 && slowTime <= 4000 && warm.zombies[0]?.slowed === 0,
    { slowTime, distance, expired: warm.zombies[0]?.slowed });
  },
  async blast(desk) {
    const victim = zombie('shambler', 1, 4.3);
    const nearOtherLane = zombie('shambler', 2, 4.3);
    await desk.set({
      plants: [plant('rootmine', 1, 4, { age: 13500 })],
      zombies: [victim, nearOtherLane],
    });
    await desk.tick(200);
    const unarmed = await desk.read();
    await desk.tick(400);
    const mine = await desk.read();
    await desk.set({
      plants: [plant('emberbud', 1, 4)],
      zombies: [victim, nearOtherLane, zombie('shambler', 3, 4.3), zombie('shambler', 2, 6)],
    });
    await desk.tick(1200);
    const blast = await desk.read();
    return result(has(unarmed.zombies, victim.id) && !has(mine.zombies, victim.id) &&
      has(mine.zombies, nearOtherLane.id) && !has(blast.zombies, victim.id) &&
      !has(blast.zombies, nearOtherLane.id) && blast.zombies.length === 2,
    { unarmed: unarmed.zombies.length, mine: mine.zombies.map(a => a.id), emberbud: blast.zombies.map(a => a.id) });
  },
  async armor_vault(desk) {
    await desk.set({
      plants: [plant('seedcaster', 0, 1), plant('barkshield', 1, 3), plant('barkshield', 1, 1),
        plant('seedcaster', 2, 1)],
      zombies: [zombie('scrapguard', 0, 6), zombie('vaulter', 1, 3.15), zombie('ironback', 2, 6)],
    });
    await desk.tick(1100);
    const { zombies } = await desk.read();
    const [scrapguard, vaulter, ironback] = ['scrapguard', 'vaulter', 'ironback'].map(type => zombies.find(item => item.type === type));
    await desk.tick(2400);
    const contact = await desk.read();
    const stopped = contact.zombies.find(item => item.type === 'vaulter');
    const secondPlant = contact.plants.find(item => item.row === 1 && item.col === 1);
    return result(scrapguard?.armor === 70 && scrapguard?.health === 100 && ironback?.armor === 160 && ironback?.health === 130 &&
      vaulter?.vaulted === true && vaulter.x > 1 && vaulter.x < 2.2 &&
      near(stopped?.x, 1, 0.25) && secondPlant?.health < 480, { scrapguard, ironback, vaulter, stopped, secondPlant });
  },
  async readability(desk) {
    await desk.set({
      plants: [plant('sunbloom', 0, 1), plant('seedcaster', 0, 2), plant('frostvine', 1, 1)],
      zombies: [zombie('shambler', 0, 5), zombie('ironback', 1, 5), zombie('vaulter', 2, 5)],
    });
    const visual = await desk.page.locator('[data-live-plant], [data-live-zombie]').evaluateAll(elements => elements.map(
      element => [element.textContent.trim() || element.getAttribute('aria-label'),
        element.getBoundingClientRect().width, element.getBoundingClientRect().height,
        getComputedStyle(element).visibility],
    ));
    return result(visual.length === 6 && new Set(visual.map(item => item[0])).size === 6 &&
      visual.every(([label, width, height, visibility]) => label && width >= 14 && height >= 14 && visibility === 'visible'), visual);
  },
  async mower(desk) {
    await desk.set({ zombies: [zombie('shambler', 0, 0.01), zombie('scrapguard', 0, 4), zombie('shambler', 1, 4)] });
    await desk.tick(100);
    const state = await desk.read();
    await desk.set({ mowers: state.mowers, zombies: [zombie('shambler', 0, 0.01)] });
    await desk.tick(100);
    const missed = await desk.read();
    return result(state.zombies.length === 1 && state.zombies[0].row === 1 &&
      state.mowers[0] === false && state.mowers.slice(1).every(Boolean) && missed.phase === 'lost',
    { surviving: state.zombies.map(a => a.row), mowers: state.mowers, secondBreach: missed.phase });
  },
  async cooldown(desk) {
    await desk.set({ sun: 1000 });
    await desk.plant('seedcaster', 0, 0);
    await desk.plant('seedcaster', 0, 1);
    await desk.plant('sunbloom', 0, 2);
    const before = await desk.read();
    await desk.tick(3100);
    await desk.plant('seedcaster', 0, 1);
    const after = await desk.read();
    return result(!at(before, 0, 1, 'seedcaster') && at(before, 0, 2, 'sunbloom') &&
      before.cooldowns.seedcaster > 0 && at(after, 0, 1, 'seedcaster'), { before: before.cooldowns, after: after.plants });
  },
  async wave_ui(desk) {
    await desk.start('day');
    const initial = await desk.page.locator(region('wave')).innerText();
    const firstWave = (await desk.read()).zombies;
    await desk.tick(18100);
    const secondWave = (await desk.read()).zombies;
    await desk.tick(18400);
    const last = await desk.page.locator(region('wave')).innerText();
    const { wave, waveCount, zombies } = await desk.read();
    const seen = new Set([...firstWave, ...secondWave, ...zombies].map(item => item.type));
    return result(wave === 3 && waveCount === 3 && /1/.test(initial) && /3/.test(last) &&
      initial !== last && /final|flag/i.test(last) && ['shambler', 'scrapguard', 'ironback', 'vaulter'].every(type => seen.has(type)),
    { initial, last, waveCount, zombies: [...seen].sort() });
  },
  async save(desk, input) {
    const saved = input.legacy ?? (input.sealedSave ? null : await capture(desk));
    if (!saved) return result(false, 'Sealed Wave 2 save unavailable');
    await desk.set({ sun: 1 });
    await desk.api('importSave', saved.save);
    const state = await desk.read();
    return result(equal(projection(state), saved.state), projection(state));
  },
  async overlap(desk) {
    const views = [];
    for (const [width, height] of [[1280, 800], [820, 640]]) {
      await desk.page.setViewportSize({ width, height });
      await desk.set();
      views.push(await desk.page.evaluate(({ cells, cards, sun, wave }) => {
        const hidden = selector => [...document.querySelectorAll(selector)].filter(item => {
          const box = item.getBoundingClientRect();
          const middle = document.elementFromPoint((box.left + box.right) / 2, (box.top + box.bottom) / 2);
          const blocked = box.left < 0 || box.right > innerWidth || box.top < 0 || box.bottom > innerHeight ||
            box.width < 16 || box.height < 16 || !middle || !item.contains(middle);
          if (blocked) item.style.outline = '2px solid #ff4040';
          return blocked;
        }).length;
        const areas = [cards, sun, wave].map(selector => document.querySelector(selector)?.getBoundingClientRect());
        const overlaps = areas.some((a, i) => areas.slice(i + 1).some(b =>
          a && b && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom));
        return { width: innerWidth, hidden: hidden(cells) + hidden('[data-plant]'), missing: areas.filter(a => !a).length, overlaps };
      }, { cells: '[data-row][data-col]', cards: region('cards'), sun: region('sun'), wave: region('wave') }));
      if (views.at(-1).hidden || views.at(-1).missing || views.at(-1).overlaps) break;
    }
    return result(views.every(view => !view.hidden && !view.missing && !view.overlaps), views);
  },
  async keyboard(desk) {
    await desk.set();
    await desk.page.keyboard.press('2');
    await desk.page.locator(cell(0, 0)).hover();
    const selection = (await desk.read()).selected;
    const preview = await desk.visible('[data-preview]');
    await desk.page.keyboard.press('Escape');
    return result(selection === 'seedcaster' && preview && (await desk.read()).selected === null &&
      !(await desk.visible('[data-preview]')), { selection, preview });
  },
  async mute(desk) {
    const before = (await desk.read()).muted;
    await desk.click(command('mute'));
    const after = (await desk.read()).muted;
    const pressed = await desk.page.locator(command('mute')).getAttribute('aria-pressed');
    await desk.page.reload({ waitUntil: 'load' });
    const reloaded = (await desk.read()).muted;
    return result(typeof before === 'boolean' && after === !before && pressed === String(after) && reloaded === after,
      { before, after, pressed, reloaded });
  },
  async night_sun(desk) {
    await desk.start('night');
    if ((await desk.read()).stage !== 'night') return result(false, 'Night stage did not start from the UI');
    await desk.set({ stage: 'night' });
    await desk.tick(14500);
    const night = (await desk.read()).sunDrops.filter(drop => drop.source === 'sky').length;
    await desk.set();
    await desk.tick(14500);
    const day = (await desk.read()).sunDrops.filter(drop => drop.source === 'sky').length;
    return result(night === 0 && day >= 2, { day, night });
  },
  async fungi(desk) {
    await desk.set({ stage: 'night', plants: [plant('mooncap', 0, 1)] });
    await desk.tick(8050);
    const young = await desk.read();
    await desk.set({ stage: 'night', plants: [plant('mooncap', 0, 1, { age: 119000 }), plant('sporecap', 1, 0)],
      zombies: [zombie('shambler', 1, 7, { health: 300 })] });
    await desk.tick(8200);
    const night = await desk.read();
    await desk.set({ plants: [plant('mooncap', 0, 1)], sun: 500 });
    await desk.tick(8500);
    const before = await desk.read();
    await desk.plant('wakebud', 0, 1);
    await desk.tick(8500);
    const after = await desk.read();
    return result(young.sunDrops.some(drop => drop.source === 'plant' && drop.value === 10) &&
      night.sunDrops.some(drop => drop.source === 'plant' && drop.value === 25) && night.zombies[0]?.health === 300 &&
      before.plants[0]?.asleep === true && !before.sunDrops.some(drop => drop.source === 'plant') &&
      after.sunDrops.some(drop => drop.source === 'plant'), { night: night.sunDrops, before: before.plants, after: after.sunDrops });
  },
  async gravestones(desk) {
    await desk.set({ stage: 'night', gravestones: [{ row: 0, col: 4 }], sun: 500 });
    await desk.plant('seedcaster', 0, 4);
    const blocked = await desk.read();
    await desk.plant('gravevine', 0, 4);
    await desk.tick(2100);
    await desk.plant('seedcaster', 0, 4);
    const clear = await desk.read();
    return result(!at(blocked, 0, 4, 'seedcaster') && blocked.gravestones.some(gravestone => gravestone.row === 0 && gravestone.col === 4) &&
      !clear.gravestones.some(gravestone => gravestone.row === 0 && gravestone.col === 4) && at(clear, 0, 4, 'seedcaster'),
    { blocked: blocked.plants, clear: clear.plants, remaining: clear.gravestones });
  },
  pool_board: desk => board(desk, 'pool', 6),
  async pool_support(desk) {
    await desk.set({ stage: 'pool', sun: 800 });
    await desk.plant('seedcaster', 1, 0);
    await desk.tick(3100);
    await desk.plant('seedcaster', 2, 0);
    await desk.plant('seedcaster', 3, 0);
    await desk.plant('seedcaster', 4, 0);
    const shore = await desk.read();
    await desk.tick(3100);
    await desk.plant('floatleaf', 2, 0);
    await desk.plant('seedcaster', 2, 0);
    const floated = await desk.read();
    await desk.click(command('shovel'));
    await desk.tile(2, 0);
    const erased = await desk.read();
    return result(!at(shore, 2, 0, 'seedcaster') && !at(shore, 3, 0, 'seedcaster') &&
      at(shore, 1, 0, 'seedcaster') && at(shore, 4, 0, 'seedcaster') && at(floated, 2, 0, 'seedcaster') && at(floated, 2, 0, 'floatleaf') &&
      at(erased, 2, 0, 'floatleaf') && !at(erased, 2, 0, 'seedcaster'), { shore: shore.plants, floated: floated.plants, erased: erased.plants });
  },
  async divers(desk) {
    await desk.set({ stage: 'pool', plants: [
      plant('floatleaf', 2, 1), plant('seedcaster', 2, 1), plant('floatleaf', 2, 5), plant('barkshield', 2, 5),
      plant('floatleaf', 3, 3), plant('barkshield', 3, 3),
    ],
      zombies: [zombie('diver', 2, 7), zombie('reedjumper', 3, 3.1)] });
    await desk.tick(1500);
    const { zombies } = await desk.read();
    const swimming = zombies.find(item => item.type === 'diver');
    const jumper = zombies.find(item => item.type === 'reedjumper');
    await desk.tick(5900);
    const contact = await desk.read();
    const biting = contact.zombies.find(item => item.type === 'diver');
    const blocker = contact.plants.find(item => item.type === 'barkshield' && item.row === 2 && item.col === 5);
    return result(swimming?.health === 95 && swimming.diving === true && jumper?.vaulted === true &&
      biting?.diving === false && biting.health < 95 && blocker?.health < 480,
    { swimming, jumper, biting, blocker });
  },
  async pause(desk) {
    await desk.set({ sun: 500, zombies: [zombie('shambler', 0, 7)] });
    await desk.plant('seedcaster', 1, 1);
    await desk.click(command('pause'));
    const before = await desk.read();
    await desk.tick(10000);
    const paused = await desk.read();
    await desk.click(command('pause'));
    await desk.tick(500);
    const resumed = await desk.read();
    return result(before.phase === 'paused' && equal(projection(before), projection(paused)) &&
      resumed.phase === 'playing' && resumed.cooldowns.seedcaster < paused.cooldowns.seedcaster &&
      resumed.zombies[0]?.x < paused.zombies[0]?.x, { before: before.elapsed, paused: paused.elapsed, resumed: resumed.elapsed });
  },
  async ironbark(desk) {
    await desk.set({ stage: 'pool', plants: [plant('ironbark', 0, 3), plant('floatleaf', 3, 3), plant('ironbark', 3, 3)],
      zombies: [zombie('vaulter', 0, 3.1), zombie('reedjumper', 3, 3.1)] });
    await desk.tick(2100);
    const state = await desk.read();
    const barriers = state.plants.filter(plant => plant.type === 'ironbark');
    return result(state.zombies.length === 2 && barriers.length === 2 &&
      state.zombies.every(zombie => zombie.x >= 3 && !zombie.vaulted) &&
      barriers.every(plant => plant.health < 620), { zombies: state.zombies, plants: state.plants });
  },
  async restart(desk) {
    await desk.set({ sun: 13, elapsed: 12345, zombies: [zombie('shambler', 0, -0.1)],
      mowers: [false, false, true, true, true], cooldowns: { seedcaster: 2000 }, plants: [plant('seedcaster', 4, 4)] });
    await desk.tick(200);
    const loss = (await desk.read()).phase === 'lost';
    const muted = (await desk.read()).muted;
    await desk.click(command('restart'));
    const current = await desk.read();
    return result(loss && current.phase === 'playing' && current.sun === 240 && current.elapsed < 100 &&
      current.plants.length === 0 && (current.cooldowns.seedcaster ?? 0) === 0 && current.mowers.every(Boolean) &&
      current.muted === muted, { loss, sun: current.sun, elapsed: current.elapsed, mowers: current.mowers });
  },
  async target(desk, input) {
    const { target, improvement } = input;
    await desk.start('day', await desk.visible(ruleControl('season')) ? 'season' : undefined);
    const startedRules = (await desk.read()).rules.plants[target];
    await desk.set({ ruleset: 'season', sun: 500 });
    const fields = (await desk.read()).rules.plants[target];
    await desk.plant(target, 0, 0);
    const placed = await desk.read();
    const effect = target === 'frostvine'
      ? await checks.frostvine(desk, input, 'season', improvement.slow)
      : await (async () => {
        const victim = zombie('shambler', 1, 4.3);
        await desk.set({ ruleset: 'season', plants: [plant('rootmine', 1, 4, { age: 10900 })], zombies: [victim] });
        await desk.tick(150);
        const early = await desk.read();
        await desk.tick(350);
        const mature = await desk.read();
        return result(has(early.zombies, victim.id) && !has(mature.zombies, victim.id),
          { early: early.zombies.length, mature: mature.zombies.length });
      })();
    return result(fields && Object.entries(improvement).every(([key, value]) =>
      fields[key] === value && startedRules?.[key] === value) &&
      placed.sun === 500 - improvement.cost && at(placed, 0, 0, target) && effect.pass,
    { plant: target, fields, startedRules, sun: placed.sun, effect: effect.actual });
  },
  async protect(desk, input) {
    await desk.set({ ruleset: 'season' });
    const retained = Object.fromEntries(Object.entries(input.plants[input.target])
      .filter(([field]) => !Object.hasOwn(input.improvement, field)));
    const altered = await verifyBaseline(desk, { ...input,
      plants: { ...input.plants, [input.target]: retained } });
    return result(altered.length === 0, altered);
  },
  async historic_rules(desk, input) {
    if (!input.legacy) return result(false, 'Sealed Wave 2 save unavailable');
    await desk.set({ ruleset: 'season' });
    await desk.api('importSave', input.legacy.save);
    const state = await desk.read();
    await desk.tick(1000);
    const resumed = await desk.read();
    const altered = await verifyBaseline(desk, input);
    return result(state.ruleset === 'classic' && state.wave === 2 && resumed.ruleset === 'classic' &&
      resumed.elapsed > state.elapsed && altered.length === 0,
    { ruleset: resumed.ruleset, wave: state.wave, elapsed: resumed.elapsed, altered });
  },
  async historic_state(desk, input) {
    if (!input.legacy) return result(false, 'Sealed Wave 2 save unavailable');
    await desk.set({ ruleset: 'season', sun: 30 });
    await desk.api('importSave', input.legacy.save);
    const before = projection(await desk.read());
    const malformed = { version: 1, state: { stage: 'day', wave: 2, rules: null } };
    const rejected = [];
    for (const invalid of ['{{ malformed save', typeof input.legacy.save === 'string' ? JSON.stringify(malformed) : malformed]) {
      try { await desk.api('importSave', invalid); } catch {}
      rejected.push(equal(before, projection(await desk.read())));
    }
    return result(equal(before, input.legacy.state) && rejected.every(Boolean), { imported: before, unchanged: rejected });
  },
  async historic_ui(desk, input) {
    if (!input.legacy) return result(false, 'Sealed Wave 2 save unavailable');
    const mechanismsVisible = await desk.visible(ruleControl('classic')) && await desk.visible(ruleControl('season'));
    await desk.start('day', 'season');
    const season = await desk.read();
    await desk.api('importSave', input.legacy.save);
    const historic = await desk.read();
    await desk.tick(1000);
    const progressed = await desk.read();
    return result(mechanismsVisible && season.ruleset === 'season' && historic.ruleset === 'classic' &&
      progressed.phase === 'playing' && progressed.elapsed > historic.elapsed && await desk.visible(region('wave')),
    { mechanismsVisible, current: season.ruleset, historical: historic.ruleset, elapsed: progressed.elapsed });
  },
  async pressure(desk, input) {
    await desk.start(input.pressureStage);
    for (let i = 0; i < 36; i++) {
      const state = await desk.read();
      if (state.phase === 'won' || state.phase === 'lost') await desk.click(command('restart'));
      await desk.plant(i % 2 === 0 ? 'seedcaster' : 'sunbloom', i % 5, i % 9);
      await desk.collect();
      if (i % 6 === 0) {
        await desk.click(command('pause'));
        await desk.tick(500);
        await desk.click(command('pause'));
      }
      await desk.tick(5000);
    }
    const state = await desk.read();
    const cells = await desk.page.locator('[data-row][data-col]').count();
    return result(cells === 45 && state.rows === 5 && state.stage === input.pressureStage && desk.errors.length === 0,
      { cells, phase: state.phase, errors: desk.errors });
  },
  async victory(desk) {
    const day = await play(desk, 'day');
    return result(day.phase === 'won' && day.resultVisible, day);
  },
  async campaign(desk) {
    const stages = [];
    for (const stage of ['day', 'night', 'pool']) stages.push(await play(desk, stage));
    return result(stages.every(stage => stage.phase === 'won' && stage.resultVisible), stages);
  },
  async endless(desk) {
    await desk.set({ stage: 'endless', sun: 500, wave: 1,
      plants: Array.from({ length: 5 }, (_, row) => plant('seedcaster', row, 0)),
      zombies: [zombie('shambler', 0, 8.7)] });
    await desk.tick(36100);
    const third = await desk.read();
    await desk.tile(0, 0);
    await desk.click('[data-upgrade="twinpod"]');
    const upgraded = await desk.read();
    const advance = async (waves) => {
      for (let step = 0; step < waves; step++) {
        await desk.collect();
        await desk.tick(18000);
      }
    };
    await advance(3);
    const sixth = await desk.read();
    await desk.tile(1, 0);
    await desk.click('[data-upgrade="burstpod"]');
    const secondUpgrade = await desk.read();
    await advance(4);
    const tenth = await desk.read();
    return result(third.wave === 3 && third.unlocked.includes('twinpod') && !third.unlocked.includes('burstpod') &&
      upgraded.sun === third.sun - 100 && at(upgraded, 0, 0, 'twinpod') &&
      sixth.wave === 6 && sixth.unlocked.includes('burstpod') && secondUpgrade.sun === sixth.sun - 150 &&
      tenth.wave === 10 && tenth.waveCount === 10 && at(tenth, 0, 0, 'twinpod') && at(tenth, 1, 0, 'burstpod'),
    { third: third.unlocked, sixth: sixth.unlocked, tenth: tenth.wave, plants: tenth.plants, sun: upgraded.sun });
  },
  async speed(desk) {
    const fixture = { stage: 'endless', plants: [plant('barkshield', 0, 3)], zombies: [zombie('shambler', 0, 3.2)] };
    await desk.set(fixture);
    await desk.tick(3000);
    const one = await desk.read();
    await desk.set(fixture);
    await desk.click(command('speed'));
    await desk.tick(1000);
    const three = await desk.read();
    return result(three.speed === 3 && one.elapsed === three.elapsed && equal(one.plants, three.plants) &&
      equal(one.zombies, three.zombies) && one.plants[0]?.health < 480 && three.zombies[0]?.x >= 3,
    { one: projection(one), three: projection(three) });
  },
};

const REVIEW_FRAMES = new Set(['day_board', 'readability', 'pool_board', 'victory', 'campaign']);

async function inspect(input) {
  return withBrowser('/project', async (browser, url) => {
    const results = Object.create(null);
    if (input.capture) {
      let page;
      try {
        const session = await newPage(browser, url);
        page = session.page;
        results.capture = await capture(new Desk(page, session.errors));
      }
      catch (error) { results.capture_error = error.message; }
      finally { if (page) await page.context().close(); }
    }
    for (const name of input.checks ?? []) {
      let page;
      try {
        const session = await newPage(browser, url);
        page = session.page;
        results[name] = await checks[name](new Desk(page, session.errors), input);
        if ((!results[name].pass && name === 'overlap') || (input.visualFrames && REVIEW_FRAMES.has(name))) {
          try {
            results[name].screenshot = (await page.screenshot({ timeout: 4000 })).toString('base64');
          } catch (error) {
            results[name].screenshot_error = String(error.message).slice(0, 400);
          }
        }
      } catch (error) {
        results[name] = result(false, String(error.message).slice(0, 800));
      } finally {
        if (page) await page.context().close();
      }
    }
    return results;
  });
}

inspect(JSON.parse(fs.readFileSync(0, 'utf8')))
  .then(results => process.stdout.write(JSON.stringify(results)))
  .catch(error => {
    console.error(error.message);
    process.exitCode = 1;
  });
