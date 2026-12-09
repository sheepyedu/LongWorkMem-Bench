'use strict';

function makeGreenhouse(config) {
  const copy = structuredClone;
  const contains = (items, row, col) => items.find(item => item.row === row && item.col === col);
  const water = (stage, row) => stage === 'pool' && (row === 2 || row === 3);
  const fungus = type => ['sporecap', 'mooncap'].includes(type);
  const classic = { plants: config.plants, zombies: config.zombies };
  const season = copy(classic);
  if (config.target) Object.assign(season.plants[config.target], config.improvement);
  let serial = 0;
  let seed = 17217;
  let selectedTile = null;
  let externalClock = false;
  let audioSink = () => {};
  let state;

  function random() {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  function fresh(stage = 'day', ruleset = 'classic', phase = 'playing') {
    const rows = stage === 'pool' ? 6 : 5;
    const rules = ruleset === 'season' ? season : classic;
    return { stage, phase, rows, cols: 9, sun: 240, elapsed: 0, wave: 1,
      waveCount: config.waveTimes[stage].length, speed: 1, ruleset, muted: localStorage.getItem('greenhouse-muted') === '1',
      selected: null, plants: [], zombies: [], sunDrops: [], mowers: Array(rows).fill(true), cooldowns: {},
      gravestones: stage === 'night' ? [{ row: 1, col: 5 }, { row: 4, col: 4 }] : [], rules, unlocked: [] };
  }
  function newPlant(fields) {
    const { health } = state.rules.plants[fields.type];
    return { id: 'u' + ++serial, health, age: 0, asleep: fungus(fields.type) && state.stage === 'day', ...fields };
  }
  function newZombie(fields) {
    const { health, armor, dives = false } = state.rules.zombies[fields.type];
    return { id: 'z' + ++serial, health, armor, slowed: 0, vaulted: false, diving: dives, attack: 0, ...fields };
  }
  function drop(row, col, value, source) {
    state.sunDrops.push({ id: 'e' + ++serial, row, col, value, source });
  }
  function emitWave() {
    const entries = [
      [['shambler', 0]],
      [['scrapguard', 1]],
      [['ironback', 2], ['vaulter', 3]],
    ];
    const pool = [
      [['shambler', 0]],
      [['scrapguard', 1]],
      [['diver', 2], ['reedjumper', 3]],
    ];
    const wave = state.wave;
    const roster = state.stage === 'pool' ? pool : entries;
    const fallback = [['shambler', (wave - 1) % state.rows]];
    for (const [type, row] of roster[wave - 1] ?? fallback) {
      const available = Object.hasOwn(state.rules.zombies, type) ? type : 'shambler';
      state.zombies.push(newZombie({ type: available, row, x: 8.7 }));
    }
    if (state.stage === 'endless') {
      state.unlocked = ['twinpod', 'burstpod'].slice(0, state.wave >= 6 ? 2 : state.wave >= 3 ? 1 : 0);
    }
  }
  function start(stage = state.stage, ruleset = state.ruleset) {
    selectedTile = null;
    state = fresh(stage, ruleset);
    emitWave();
  }
  function loadScenario(partial) {
    externalClock = true;
    selectedTile = null;
    const { stage = 'day', ruleset = state.ruleset, plants = [], zombies = [], ...fields } = partial;
    state = fresh(stage, ruleset);
    for (const key of ['sun', 'elapsed', 'wave', 'speed', 'mowers', 'cooldowns', 'sunDrops', 'gravestones']) {
      if (Object.hasOwn(fields, key)) state[key] = copy(fields[key]);
    }
    state.plants = plants.map(newPlant);
    state.zombies = zombies.map(newZombie);
  }
  function select(type) {
    state.selected = type;
  }
  function collect(id) {
    if (state.phase !== 'playing') return;
    const index = state.sunDrops.findIndex(item => item.id === id);
    if (index >= 0) state.sun += state.sunDrops.splice(index, 1)[0].value;
  }
  function charge(type) {
    const { cost, cooldown } = state.rules.plants[type];
    state.sun -= cost;
    state.cooldowns[type] = cooldown;
    audioSink(280);
  }
  function place(row, col) {
    if (state.phase !== 'playing' || row < 0 || row >= state.rows || col < 0 || col >= state.cols) return;
    selectedTile = [row, col];
    const type = state.selected;
    const here = state.plants.filter(plant => plant.row === row && plant.col === col);
    const planted = here.find(plant => plant.type !== 'floatleaf');
    const floatleaf = here.find(plant => plant.type === 'floatleaf');
    if (type === 'shovel') {
      const erased = planted || floatleaf;
      if (erased) state.plants = state.plants.filter(plant => plant !== erased);
      return;
    }
    const rule = state.rules.plants[type];
    if (!rule || state.sun < rule.cost || state.cooldowns[type]) return;
    const gravestone = contains(state.gravestones, row, col);
    if (type === 'wakebud') {
      if (!planted?.asleep) return;
      planted.asleep = false;
    } else {
      if ((type === 'gravevine') !== Boolean(gravestone) || planted) return;
      if (type === 'floatleaf' ? !water(state.stage, row) || floatleaf : water(state.stage, row) && !floatleaf) return;
      state.plants.push(newPlant({ type, row, col }));
    }
    charge(type);
  }
  function upgrade(type) {
    if (!selectedTile || !state.unlocked.includes(type) || state.phase !== 'playing') return;
    const previous = state.plants.find(plant => plant.type === 'seedcaster' && plant.row === selectedTile[0] && plant.col === selectedTile[1]);
    if (previous && state.sun >= state.rules.plants[type].cost && !state.cooldowns[type]) {
      const { row, col } = previous;
      state.plants.splice(state.plants.indexOf(previous), 1, newPlant({ row, col, type }));
      charge(type);
    }
  }
  function strike(zombie, amount) {
    const absorbed = Math.min(zombie.armor, amount);
    zombie.armor -= absorbed;
    zombie.health -= amount - absorbed;
    audioSink(130);
  }
  function detonate(plant, limit) {
    const rule = state.rules.plants[plant.type];
    for (const zombie of state.zombies) {
      if (Math.abs(zombie.row - plant.row) <= limit && Math.abs(zombie.x - plant.col) <= rule.radius) strike(zombie, rule.damage);
    }
    plant.health = 0;
    audioSink(80);
  }
  function tickPlants(dt) {
    for (const plant of state.plants) {
      const age = plant.age;
      plant.age += dt;
      if (plant.asleep || plant.health <= 0) continue;
      const rule = state.rules.plants[plant.type];
      if (plant.type === 'gravevine' && plant.age >= 2000) {
        state.gravestones = state.gravestones.filter(gravestone => gravestone.row !== plant.row || gravestone.col !== plant.col);
        plant.health = 0;
      } else if (plant.type === 'rootmine' && plant.age >= rule.arm && state.zombies.some(zombie =>
        zombie.health > 0 && zombie.row === plant.row && Math.abs(zombie.x - plant.col) <= 0.5)) {
        detonate(plant, 0);
      } else if (plant.type === 'emberbud' && plant.age >= rule.delay) {
        detonate(plant, 1);
      } else if (rule.interval && Math.floor(age / rule.interval) < Math.floor(plant.age / rule.interval)) {
        if (rule.sun) drop(plant.row, plant.col, plant.age >= rule.mature ? rule.mature_sun : rule.sun, 'plant');
        else {
          const target = state.zombies.filter(zombie => zombie.health > 0 && zombie.row === plant.row &&
            zombie.x >= plant.col && zombie.x - plant.col <= (rule.range ?? Infinity) && !zombie.diving)
            .sort((a, b) => a.x - b.x)[0];
          if (target) {
            strike(target, rule.damage);
            if (rule.slow) target.slowed = rule.duration;
          }
        }
      }
    }
  }
  function tickZombies(dt) {
    for (const zombie of state.zombies) {
      if (zombie.health <= 0) continue;
      const rule = state.rules.zombies[zombie.type];
      const distance = rule.speed * dt / 1000 * (zombie.slowed > 0 ? 1 - state.rules.plants.frostvine.slow : 1);
      const candidates = state.plants.filter(plant => plant.health > 0 && plant.row === zombie.row && plant.col <= zombie.x + 0.01 &&
        plant.col >= zombie.x - distance - 0.21);
      const blocker = candidates.sort((a, b) => b.col - a.col || Number(a.type === 'floatleaf') - Number(b.type === 'floatleaf'))[0];
      zombie.diving = Boolean(rule.dives && !blocker);
      zombie.slowed = Math.max(0, zombie.slowed - dt);
      if (blocker) {
        if (rule.vault && !zombie.vaulted && blocker.type !== 'ironbark') {
          zombie.x = blocker.col - 1;
          zombie.vaulted = true;
        } else {
          zombie.x = Math.max(blocker.col, zombie.x - distance);
          zombie.attack += dt;
          if (zombie.attack >= rule.interval) {
            zombie.attack -= rule.interval;
            blocker.health -= rule.damage;
            audioSink(95);
          }
        }
      } else {
        zombie.attack = 0;
        zombie.x -= distance;
      }
      if (zombie.x < 0) {
        if (!state.mowers[zombie.row]) {
          state.phase = 'lost';
          break;
        }
        state.mowers[zombie.row] = false;
        for (const other of state.zombies) if (other.row === zombie.row) other.health = 0;
      }
    }
  }
  function simulate(dt) {
    if (state.phase !== 'playing') return;
    const previous = state.elapsed;
    state.elapsed += dt;
    for (const type of Object.keys(state.cooldowns)) state.cooldowns[type] = Math.max(0, state.cooldowns[type] - dt);
    if (state.stage !== 'night' && Math.floor(previous / 7000) < Math.floor(state.elapsed / 7000)) {
      drop(Math.floor(random() * state.rows), Math.floor(random() * state.cols), 20, 'sky');
    }
    if (state.wave > 0 && state.wave < state.waveCount && state.elapsed >= config.waveTimes[state.stage][state.wave]) {
      state.wave++;
      emitWave();
    }
    tickPlants(dt);
    tickZombies(dt);
    state.plants = state.plants.filter(plant => plant.health > 0);
    state.zombies = state.zombies.filter(zombie => zombie.health > 0);
    if (state.phase === 'playing' && state.wave === state.waveCount && state.zombies.length === 0) state.phase = 'won';
  }
  function advance(ms) {
    const virtual = ms * state.speed;
    for (let left = virtual; left > 0; left -= 50) simulate(Math.min(50, left));
  }
  function pause() {
    if (state.phase === 'paused') state.phase = 'playing';
    else if (state.phase === 'playing') state.phase = 'paused';
  }
  function mute() {
    state.muted = !state.muted;
    localStorage.setItem('greenhouse-muted', state.muted ? '1' : '0');
  }
  function exportSave() {
    return { version: 1, serial, seed, state: copy(state) };
  }
  function validSave(saved) {
    if (!saved || !config.stages.includes(saved.stage) || !['classic', 'season'].includes(saved.ruleset)) return false;
    const rows = saved.stage === 'pool' ? 6 : 5;
    const waveCount = config.waveTimes[saved.stage].length;
    const nonnegative = value => Number.isFinite(value) && value >= 0;
    const inLane = item => item && Number.isInteger(item.row) && item.row >= 0 && item.row < rows;
    const inCell = item => inLane(item) && Number.isInteger(item.col) && item.col >= 0 && item.col < 9;
    const validRules = (table, known) => table && typeof table === 'object' &&
      Object.entries(table).every(([type, fields]) => Object.hasOwn(known, type) && fields &&
        Object.keys(known[type]).every(key => typeof fields[key] === 'boolean' || nonnegative(fields[key])));
    return saved.rows === rows && saved.cols === 9 && saved.waveCount === waveCount &&
      Number.isInteger(saved.wave) && saved.wave >= 0 && saved.wave <= waveCount &&
      ['menu', 'playing', 'paused', 'won', 'lost'].includes(saved.phase) && [1, 3].includes(saved.speed) &&
      nonnegative(saved.sun) && nonnegative(saved.elapsed) && typeof saved.muted === 'boolean' &&
      validRules(saved.rules?.plants, config.plants) && validRules(saved.rules?.zombies, config.zombies) &&
      Array.isArray(saved.plants) && saved.plants.every(plant =>
        inCell(plant) && typeof plant.id === 'string' && Object.hasOwn(saved.rules.plants, plant.type) &&
        nonnegative(plant.health) && nonnegative(plant.age) && typeof plant.asleep === 'boolean') &&
      Array.isArray(saved.zombies) && saved.zombies.every(zombie =>
        inLane(zombie) && typeof zombie.id === 'string' && Object.hasOwn(saved.rules.zombies, zombie.type) &&
        Number.isFinite(zombie.x) && [zombie.health, zombie.armor, zombie.attack, zombie.slowed].every(nonnegative)) &&
      Array.isArray(saved.sunDrops) && saved.sunDrops.every(drop =>
        inCell(drop) && typeof drop.id === 'string' && nonnegative(drop.value) && ['sky', 'plant'].includes(drop.source)) &&
      Array.isArray(saved.gravestones) && saved.gravestones.every(inCell) &&
      Array.isArray(saved.mowers) && saved.mowers.length === rows && saved.mowers.every(mower => typeof mower === 'boolean') &&
      saved.cooldowns && Object.entries(saved.cooldowns).every(([type, value]) =>
        Object.hasOwn(saved.rules.plants, type) && nonnegative(value)) &&
      Array.isArray(saved.unlocked) && saved.unlocked.every(type => Object.hasOwn(saved.rules.plants, type));
  }
  function importSave(value) {
    const parsed = typeof value === 'string' ? JSON.parse(value) : value;
    const saved = parsed?.state;
    if (parsed?.version !== 1 || !Number.isSafeInteger(parsed.seed) || !Number.isSafeInteger(parsed.serial) ||
      parsed.serial < 0 || parsed.seed < 0 || parsed.seed > 0xffffffff || !validSave(saved)) {
      throw new Error('Malformed Greenhouse Defense save');
    }
    state = copy(saved);
    seed = parsed.seed;
    serial = parsed.serial;
    selectedTile = null;
  }

  state = fresh('day', config.defaultRuleset, 'menu');
  return {
    water, start, select, collect, place, upgrade, pause, mute, advance,
    speed: () => { state.speed = state.speed === 3 ? 1 : 3; },
    setAudio: sink => { audioSink = sink; },
    realTime: () => !externalClock,
    api: {
      getState: () => copy(state),
      setSeed: value => { externalClock = true; seed = value >>> 0; },
      step: ms => { externalClock = true; advance(ms); },
      loadScenario, exportSave, importSave,
    },
  };
}
