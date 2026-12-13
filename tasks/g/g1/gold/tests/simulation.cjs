const assert = require('node:assert/strict');
const { test } = require('node:test');
global.window = global;
require('../game/rules.js');
require('../game/garden.js');
const record = require('../evidence/save_w03.json');
const make = () => createGarden(GARDEN);
const level = (data) => {
  const g = make();
  g.scenario({ wave: 0, ...data });
  return g;
};
const buy = (g, t, r, c) => {
  g.select(t);
  return g.place(r, c);
};

test('fixed ticks survive arbitrary time partitions and remainder restore', () => {
  const a = make(),
    b = make();
  for (const g of [a, b]) {
    g.seed(11);
    g.start('pool');
    buy(g, 'seedcaster', 0, 0);
  }
  a.advance(23731);
  b.advance(17);
  const checkpoint = b.save();
  b.advance(100);
  b.restore(JSON.stringify(checkpoint));
  for (let i = 0; i < 1824; i++) b.advance(13);
  b.advance(2);
  assert.deepEqual(b.save(), a.save());
});
test('the same seed and start recreate the same board and entity IDs', () => {
  const g = make();
  const play = () => {
    g.seed(25);
    g.start('endless');
    g.advance(19530);
    return g.save();
  };
  assert.deepEqual(play(), play());
});
test('speed scales the whole simulation, including contacts and attack intervals', () => {
  const replay = (x) => {
    const g = level({
      plants: [{ type: 'ironbark', row: 0, col: 4 }],
      zombies: [{ type: 'vaulter', row: 0, x: 5.3 }],
    });
    if (x === 3) g.toggleSpeed();
    g.advance(9000 / x);
    if (x === 3) g.toggleSpeed();
    return g.save();
  };
  assert.deepEqual(replay(3), replay(1));
});
test('invalid imports are atomic, including arrays disguised as identifiers', () => {
  const g = make();
  g.start('pool', 'season');
  g.advance(333);
  const before = g.save();
  for (const corrupt of [
    (d) => d.version++,
    (d) => (d.serial = 1),
    (d) => (d.residue = 10),
    (d) => (d.state.selected = ['sunbloom']),
    (d) => (d.state.sun = -1),
    (d) => d.state.mowers.pop(),
    (d) => (d.state.rules.plants.frostvine.slow = 1),
    (d) => (d.state.plants[0].type = ['seedcaster']),
    (d) => d.state.sunDrops.push(d.state.sunDrops[0]),
    (d) => (d.state.plants[1].row = 0),
    (d) => d.state.unlocked.push('twinpod'),
    (d) => (d.state.zombies[0].x = NaN),
    (d) => (d.state.cooldowns.seedcaster = -10),
  ]) {
    const d = structuredClone(record);
    corrupt(d);
    assert.throws(() => g.restore(d));
    assert.deepEqual(g.save(), before);
  }
});
test('a live W03 board continues tick for tick in the complete edition', () => {
  const cfg = {
    ...GARDEN,
    initial: 'classic',
    target: null,
    plants: record.state.rules.plants,
    zombies: record.state.rules.zombies,
  };
  const old = createGarden(cfg),
    current = make();
  old.start('day');
  buy(old, 'seedcaster', 0, 1);
  buy(old, 'sunbloom', 1, 1);
  old.advance(18100);
  buy(old, 'barkshield', 1, 3);
  assert.deepEqual(old.save(), record);
  current.start('night', 'season');
  current.restore(record);
  let ticks = 0;
  while (old.state.phase === 'playing' && ticks < 10000) {
    for (const g of [old, current]) {
      if (ticks % 500 === 0) {
        for (const d of g.state.sunDrops.slice()) g.collect(d.id);
        if (g.state.sun >= 90 && !g.state.cooldowns.seedcaster) {
          const row = [1, 2, 3, 4].find(
            (r) => !g.state.plants.some((p) => p.type === 'seedcaster' && p.row === r)
          );
          if (row != null) buy(g, 'seedcaster', row, 0);
        }
      }
      g.advance(10);
    }
    assert.deepEqual(old.save(), current.save());
    ticks++;
  }
  assert.equal(current.state.phase, 'won');
});
test('harvest matures in darkness and sky yields stay suppressed', () => {
  const g = level({ stage: 'night', plants: [{ type: 'mooncap', row: 0, col: 0 }] });
  g.advance(120000);
  assert.equal(g.state.sunDrops.length, 15);
  assert.deepEqual(
    g.state.sunDrops.map((d) => d.value),
    [...Array(14).fill(10), 25]
  );
});
test('a water tile releases its passenger before its leaf', () => {
  const g = level({ stage: 'pool' });
  assert(!buy(g, 'seedcaster', 2, 2));
  assert.equal(g.state.sun, 240);
  assert(buy(g, 'floatleaf', 2, 2));
  assert(buy(g, 'seedcaster', 2, 2));
  assert(buy(g, 'shovel', 2, 2));
  assert.deepEqual(
    g.state.plants.map((p) => p.type),
    ['floatleaf']
  );
  assert(buy(g, 'shovel', 2, 2));
  assert.equal(g.state.plants.length, 0);
  assert.equal(g.state.sun, 130);
});
test('a mower clears one lane once, and the next breach loses', () => {
  const g = level({
    zombies: [
      { type: 'shambler', row: 0, x: 0.001 },
      { type: 'ironback', row: 0, x: 4 },
      { type: 'shambler', row: 1, x: 2 },
    ],
  });
  g.advance(10);
  assert.equal(g.state.zombies.length, 1);
  assert.equal(g.state.zombies[0].row, 1);
  assert.deepEqual(g.state.mowers, [false, true, true, true, true]);
  const b = level({ mowers: g.state.mowers, zombies: [{ type: 'shambler', row: 0, x: 0 }] });
  b.advance(10);
  assert.equal(b.state.phase, 'lost');
});
test('an armed charge does not detonate before the fuse or damage an adjacent lane', () => {
  const g = level({
    plants: [{ type: 'rootmine', age: 13980, row: 0, col: 3 }],
    zombies: [0, 1].map((row) => ({ type: 'shambler', row, x: 3.2 })),
  });
  g.advance(10);
  assert.equal(g.state.zombies.length, 2);
  g.advance(10);
  assert.deepEqual(
    g.state.zombies.map((z) => z.row),
    [1]
  );
});
test('upgrades require a live selection, sufficient sun and the issued wave', () => {
  const g = level({
    stage: 'endless',
    wave: 2,
    elapsed: 35990,
    plants: [{ type: 'seedcaster', row: 0, col: 0 }],
  });
  g.place(0, 0);
  assert(!g.upgrade('twinpod'));
  g.advance(10);
  assert(!g.upgrade('burstpod'));
  assert(g.upgrade('twinpod'));
  assert.equal(g.state.sun, 140);
  const b = make();
  b.restore(g.save());
  assert.deepEqual(g.save(), b.save());
});
test('paused time cannot consume cooldowns or pending fractions', () => {
  const g = level({});
  buy(g, 'sunbloom', 0, 0);
  g.advance(19);
  g.pause();
  const s = g.save();
  g.advance(20000);
  assert.deepEqual(g.save(), s);
  g.pause();
  g.advance(1);
  assert.equal(g.state.cooldowns.sunbloom, 3980);
});
test('explicit scenario IDs cannot shadow subsequently spawned units', () => {
  const g = level({ plants: [{ type: 'barkshield', id: 'p70', row: 0, col: 0 }] });
  assert(buy(g, 'sunbloom', 1, 0));
  assert.equal(g.state.plants[0].id, 'p70');
  assert(Number(g.state.plants[1].id.slice(1)) > 70);
  const b = make();
  b.restore(g.save());
  assert.deepEqual(b.save(), g.save());
});
