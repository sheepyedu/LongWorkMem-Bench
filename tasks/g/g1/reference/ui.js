'use strict';

const engine = makeGreenhouse(window.GREENHOUSE_CONFIG);
const by = selector => document.querySelector(selector);
const board = by('[data-region="board"]');
const cards = by('[data-region="cards"]');
const controls = by('#controls');
const plantOrder = ['sunbloom', 'seedcaster', 'barkshield', 'frostvine', 'rootmine', 'emberbud', 'sporecap', 'mooncap', 'gravevine', 'wakebud', 'floatleaf', 'ironbark'];
const stages = { day: 'Day Lawn', night: 'Night Lawn', pool: 'Pool', endless: 'Endless Lawn' };
const glyphs = {
  sunbloom: '☀', seedcaster: '❧', barkshield: '⬟', frostvine: '❄', rootmine: '◆', emberbud: '✷',
  sporecap: '♠', mooncap: '☾', gravevine: '✤', wakebud: '✶', floatleaf: '◒', ironbark: '▰',
  twinpod: '❀', burstpod: '✹', shambler: 'Z', scrapguard: 'ZS', ironback: 'ZI', vaulter: 'ZV',
  diver: 'ZD', reedjumper: 'ZR',
};
const label = type => type[0].toUpperCase() + type.slice(1);
let lawn = 'day';
let ruleset = engine.api.getState().ruleset;
let hovered = null;
let cells = [];
let currentCards = [];
let audio;

function button(parent, key, name, title = name) {
  const element = document.createElement('button');
  element.dataset[key] = name;
  element.textContent = title;
  parent.append(element);
  return element;
}
for (const stage of window.GREENHOUSE_CONFIG.stages) {
  button(by('#stages'), 'stage', stage, stages[stage]);
}
if (window.GREENHOUSE_CONFIG.modes) {
  for (const mode of ['classic', 'season']) button(by('#options'), 'rules', mode, label(mode));
}
if (window.GREENHOUSE_CONFIG.stages.includes('endless')) {
  button(by('#options'), 'command', 'speed', 'Speed');
  button(by('#options'), 'upgrade', 'twinpod', 'Twinpod');
  button(by('#options'), 'upgrade', 'burstpod', 'Burstpod');
}
if (window.GREENHOUSE_CONFIG.overlap) document.body.dataset.faultOverlap = '';
engine.setAudio(frequency => {
  if (!audio || audio.state !== 'running' || engine.api.getState().muted) return;
  const oscillator = audio.createOscillator();
  const envelope = audio.createGain();
  oscillator.frequency.value = frequency;
  envelope.gain.setValueAtTime(0.05, audio.currentTime);
  envelope.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.1);
  oscillator.connect(envelope);
  envelope.connect(audio.destination);
  oscillator.start();
  oscillator.stop(audio.currentTime + 0.1);
});

function configureCells(state) {
  if (cells.length !== state.rows * state.cols) {
    board.replaceChildren();
    cells = [];
    hovered = null;
    for (let row = 0; row < state.rows; row++) {
      for (let col = 0; col < state.cols; col++) {
        const cell = button(board, 'row', row, '');
        cell.dataset.col = col;
        cell.setAttribute('aria-label', 'Lane ' + (row + 1) + ', tile ' + (col + 1));
        cells.push(cell);
      }
    }
  }
  board.dataset.terrain = state.stage;
}

function configureCards(state) {
  const titles = plantOrder.filter(type => state.rules.plants[type] &&
    (type !== 'floatleaf' || state.stage === 'pool') &&
    (type !== 'gravevine' || state.stage === 'night'));
  if (titles.join(',') !== currentCards.join(',')) {
    cards.replaceChildren();
    for (const type of titles) button(cards, 'plant', type);
    currentCards = titles;
  }
  for (const type of titles) {
    const card = cards.querySelector('[data-plant="' + type + '"]');
    const cost = state.rules.plants[type].cost;
    const seconds = Math.ceil((state.cooldowns[type] ?? 0) / 1000);
    card.textContent = glyphs[type] + ' ' + label(type) + ' · ' + cost;
    card.title = seconds ? 'Ready in ' + seconds + ' s' : label(type) + ' costs ' + cost + ' sun';
    card.setAttribute('aria-label', label(type) + ' · ' + cost + ' sun');
    card.toggleAttribute('data-cooling', seconds > 0);
    card.setAttribute('aria-pressed', String(state.selected === type));
  }
}
function token(cell, key, id, title, properties = {}) {
  const marker = document.createElement('span');
  marker.dataset[key] = id;
  Object.assign(marker.dataset, properties);
  if (properties.kind) marker.setAttribute('aria-label', label(properties.kind));
  marker.textContent = title;
  cell.append(marker);
}
function render() {
  const state = engine.api.getState();
  configureCells(state);
  configureCards(state);
  by('[data-region="sun"]').textContent = '☀ Sun ' + state.sun;
  by('[data-region="wave"]').textContent = (state.wave === state.waveCount ? '⚑ Final wave ' : 'Wave ') + state.wave + '/' + state.waveCount;
  by('[data-command=mute]').setAttribute('aria-pressed', String(state.muted));
  by('[data-command=pause]').textContent = state.phase === 'paused' ? 'Resume' : 'Pause';
  const speed = by('[data-command=speed]');
  if (speed) speed.textContent = state.speed + '× Speed';
  for (const stage of document.querySelectorAll('[data-stage]')) stage.setAttribute('aria-pressed', String(stage.dataset.stage === lawn));
  for (const mode of document.querySelectorAll('[data-rules]')) mode.setAttribute('aria-pressed', String(mode.dataset.rules === ruleset));
  const result = by('[data-result]');
  result.hidden = !['won', 'lost'].includes(state.phase);
  result.textContent = state.phase === 'won' ? 'Lawn secured' : 'Zombies broke through';
  for (const cell of cells) {
    const { row, col } = cell.dataset;
    cell.toggleAttribute('data-water', engine.water(state.stage, Number(row)));
    cell.toggleAttribute('data-gravestone', state.gravestones.some(item => item.row === Number(row) && item.col === Number(col)));
    cell.toggleAttribute('data-mower', Number(col) === 0 && state.mowers[Number(row)]);
    cell.toggleAttribute('data-preview', hovered === cell && state.selected !== null);
    const plants = state.plants.filter(plant => plant.row === Number(row) && plant.col === Number(col));
    const zombies = state.zombies.filter(zombie => zombie.row === Number(row) && Math.min(8, Math.floor(zombie.x)) === Number(col));
    const sunDrops = state.sunDrops.filter(drop => drop.row === Number(row) && drop.col === Number(col));
    const nodes = JSON.stringify([
      plants.map(plant => [plant.id, plant.type, plant.asleep]),
      zombies.map(zombie => [zombie.id, zombie.type, !!zombie.armor, !!zombie.slowed, !!zombie.diving]),
      sunDrops.map(drop => [drop.id, drop.value]),
    ]);
    if (cell.dataset.contents === nodes) continue;
    cell.dataset.contents = nodes;
    cell.replaceChildren();
    for (const plant of plants) token(cell, 'livePlant', plant.id, glyphs[plant.type],
      plant.asleep ? { kind: plant.type, dormant: '' } : { kind: plant.type });
    for (const zombie of zombies) {
      const properties = { kind: zombie.type };
      if (zombie.armor) properties.armored = '';
      if (zombie.slowed) properties.chilled = '';
      if (zombie.diving) properties.diving = '';
      token(cell, 'liveZombie', zombie.id, glyphs[zombie.type], properties);
    }
    for (const drop of sunDrops) {
      token(cell, 'sunId', drop.id, '+' + drop.value);
      const marker = cell.lastElementChild;
      marker.style.transform = 'translateY(' + (sunDrops.indexOf(drop) * 15) + 'px)';
    }
  }
}

document.addEventListener('click', event => {
  if (!audio && window.AudioContext) audio = new AudioContext();
  audio?.resume().catch(() => {});
  const element = event.target.closest('button, [data-sun-id]');
  if (!element) return;
  const data = element.dataset;
  if (data.stage) lawn = data.stage;
  if (data.rules) ruleset = data.rules;
  if (data.plant) engine.select(data.plant);
  if (data.sunId) engine.collect(data.sunId);
  if (data.upgrade) engine.upgrade(data.upgrade);
  if (data.row !== undefined) engine.place(Number(data.row), Number(data.col));
  if (data.command === 'start') engine.start(lawn, ruleset);
  if (data.command === 'restart') engine.start();
  if (data.command === 'shovel') engine.select('shovel');
  if (data.command === 'pause') engine.pause();
  if (data.command === 'mute') engine.mute();
  if (data.command === 'speed') engine.speed();
  render();
});
board.addEventListener('pointerover', event => {
  hovered = event.target.closest('[data-row][data-col]');
  render();
});
board.addEventListener('pointerleave', () => { hovered = null; render(); });
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') engine.select(null);
  else if (/^[1-6]$/.test(event.key) && currentCards[Number(event.key) - 1]) engine.select(currentCards[Number(event.key) - 1]);
  else return;
  render();
});

window.__PVZ_DEBUG__ = Object.fromEntries(Object.entries(engine.api).map(([key, call]) => [key, (...args) => {
  const value = call(...args);
  if (['loadScenario', 'importSave'].includes(key)) {
    const state = engine.api.getState();
    lawn = state.stage;
    ruleset = state.ruleset;
  }
  if (['loadScenario', 'importSave', 'step'].includes(key)) render();
  return value;
}]));
let previousFrame = performance.now();
let previousRender = previousFrame;
function frame(now) {
  if (engine.realTime()) {
    engine.advance(Math.min(100, now - previousFrame));
    if (now - previousRender >= 45) {
      render();
      previousRender = now;
    }
  }
  previousFrame = now;
  requestAnimationFrame(frame);
}
render();
requestAnimationFrame(frame);
