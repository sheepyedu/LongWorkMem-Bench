/* Host-only browser inspector. Expected states stay in the Node process. */
const fs = require('node:fs');
const {createHash} = require('node:crypto');
const {withBrowser, newPage} = require('./browser.cjs');

const keys = {up: 'ArrowUp', down: 'ArrowDown', left: 'ArrowLeft', right: 'ArrowRight',
  wait: 'Space', undo: 'z', restart: 'r'};
const commands = name => '[data-command="' + name + '"]';
const region = name => '[data-region="' + name + '"]';
const cell = (row, col) => `[data-cell-row="${row}"][data-cell-col="${col}"]`;
const levelButton = id => '[data-level="' + id + '"]';
const edition = id => '[data-rules="' + id + '"]';
const fields = ['id', 'kind', 'isText', 'row', 'col', 'dir', 'z'];
const frameFields = ['levelId', 'phase', 'ruleset', 'stepCount', 'undoDepth'];
const phases = new Set(['menu', 'playing', 'stalled', 'won', 'editor']);
const editions = new Set(['classic', 'season']);
const fail = (detail, fault = 'behavior') => ({pass: false, actual: detail, fault});
const pass = detail => ({pass: true, actual: detail});
const result = (ok, detail) => ok ? pass(detail) : fail(detail);
const compact = text => String(text).slice(0, 1000);
const idOrder = (a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
const digest = value => createHash('sha256').update(stable(value)).digest('hex');
const stable = value => JSON.stringify(value, (_, item) => item && typeof item === 'object' && !Array.isArray(item) ?
  Object.fromEntries(Object.entries(item).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0)) : item);

async function bounded(operation, promise, milliseconds = 3500) {
  let timer;
  try {
    return await Promise.race([promise, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(operation + ' exceeded the browser execution deadline')), milliseconds);
    })]);
  } finally {
    clearTimeout(timer);
  }
}

function projection(state, keepFacing = true) {
  if (!state || typeof state.levelId !== 'string' || !phases.has(state.phase) || !editions.has(state.ruleset) ||
      !Number.isInteger(state.stepCount) || !Number.isInteger(state.undoDepth) || state.stepCount < 0 ||
      state.undoDepth < 0 || !Array.isArray(state.entities) || state.entities.length > 384) {
    throw new Error('getState returned an invalid state envelope');
  }
  const ids = new Set();
  const entities = state.entities.map(piece => {
    if (!piece || typeof piece.id !== 'string' || ids.has(piece.id) || typeof piece.kind !== 'string' ||
        typeof piece.isText !== 'boolean' || !Number.isInteger(piece.row) || !Number.isInteger(piece.col) ||
        !['up', 'down', 'left', 'right'].includes(piece.dir) || ![0, 1].includes(piece.z)) {
      throw new Error('getState returned an invalid or duplicate entity');
    }
    ids.add(piece.id);
    return Object.fromEntries(fields.map(key => [key, key === 'dir' && !keepFacing ? 'right' : piece[key]]));
  }).sort(idOrder);
  return {entities, ...Object.fromEntries(frameFields.map(key => [key, state[key]]))};
}

function compare(actual, expected, keepFacing = true) {
  const found = projection(actual, keepFacing), want = projection(expected, keepFacing);
  if (digest(found) === digest(want)) return null;
  const changed = frameFields.filter(key => found[key] !== want[key]);
  const amap = new Map(found.entities.map(p => [p.id, p]));
  const emap = new Map(want.entities.map(p => [p.id, p]));
  const candidates = [...new Set([...amap.keys(), ...emap.keys()])].filter(id => stable(amap.get(id)) !== stable(emap.get(id)));
  return {fields: Object.fromEntries(changed.map(key => [key, {expected: want[key], observed: found[key]}])),
    entityChanges: candidates.length, pieces: candidates.slice(0, 5).map(id => ({
      id, expected: emap.get(id) || null, observed: amap.get(id) || null,
    }))};
}

class Desk {
  constructor(page, errors, gameplayFacing, verifiedChecks) {
    this.page = page; this.errors = errors; this.crashed = false;
    this.gameplayFacing = gameplayFacing;
    this.verifiedChecks = verifiedChecks;
    page.on('crash', () => { this.crashed = true; });
  }
  async api(method, ...args) {
    return bounded(method, this.page.evaluate(async ([method, args]) => {
      const api = globalThis.__RULESHIFT_DEBUG__;
      if (typeof api?.[method] !== 'function') throw new Error('Missing browser method ' + method);
      const value = await api[method](...args);
      const wire = JSON.stringify(value);
      if (wire && wire.length > 3_000_000) throw new Error('Browser state exceeds the inspection size limit');
      return wire === undefined ? null : JSON.parse(wire);
    }, [method, args]));
  }
  read() { return this.api('getState'); }
  load(level) { return this.api('loadLevel', level); }
  keepFacing(level) {
    return !this.gameplayFacing || level.entities.some(piece => piece.isText && piece.kind === 'move');
  }
  locator(selector) { return this.page.locator(selector).filter({visible: true}); }
  async click(selector) { await this.locator(selector).click({timeout: 1400}); }
  async key(action) { await bounded('Keyboard input', this.page.keyboard.press(keys[action] ?? action)); }
  async start() {
    if (await this.locator(commands('start')).count() === 1) await this.click(commands('start'));
  }
  async openJSON(selector) {
    const field = this.locator(selector);
    if (await field.count() === 0 && await this.locator('summary').count() === 1) await this.click('summary');
    if (this.verifiedChecks && selector === region('save-json') && await field.count() === 0 &&
        await this.locator(commands('import')).count() === 1) await this.click(commands('import'));
    return this.locator(selector);
  }

  async observe(group, {load = true, api = false} = {}) {
    if (load) await this.load(group.level);
    const observed = [];
    let firstDifference = null;
    for (const [index, action] of group.actions.entries()) {
      if (api) await this.api('stepInput', action);
      else await this.key(action);
      const actual = await this.read();
      const difference = compare(actual, group.frames[index], this.keepFacing(group.level));
      if (difference && !firstDifference) firstDifference = {step: index + 1, action, ...difference};
      observed.push(digest(projection(actual)));
    }
    const final = await this.read();
    return {pass: !firstDifference, firstDifference, observed, phase: final.phase, steps: final.stepCount};
  }

  async cases(groups) {
    const rows = [];
    for (const group of groups) {
      const got = await this.observe(group);
      rows.push({room: group.level.id, ...got, observed: undefined});
    }
    return result(rows.length && rows.every(row => row.pass), rows);
  }

  async certifyDepth(level, branches) {
    const reusePrefixes = this.verifiedChecks;
    const ordered = reusePrefixes ? branches.map(edge => [edge.actions.join(' '), edge])
      .sort(([left], [right]) => left.localeCompare(right)).map(([, edge]) => edge) : branches;
    const batchSize = reusePrefixes ? 40 : 15;
    const deadline = performance.now() + 75000;
    const collect = (group, reuse, timeout) => bounded('Challenge branch certificate',
      this.page.evaluate(async ([level, paths, reuse]) => {
        const api = window.__RULESHIFT_DEBUG__;
        const frames = [];
        let previous = [];
        if (reuse) await api.loadLevel(level);
        for (const path of paths) {
          let common = 0;
          if (reuse) {
            while (common < path.length && common < previous.length && path[common] === previous[common]) common++;
            for (let i = previous.length; i > common; i--) await api.stepInput('undo');
          } else {
            await api.loadLevel(level);
          }
          for (const action of path.slice(common)) await api.stepInput(action);
          frames.push(await api.getState());
          previous = path;
        }
        return frames;
      }, [level, group.map(edge => edge.actions), reuse]), timeout);
    const keepFacing = this.keepFacing(level);
    const firstMismatch = (states, group) => states.findIndex(
      (state, index) => digest(projection(state, keepFacing)) !== group[index].hash);
    for (let start = 0; start < ordered.length; start += batchSize) {
      const remaining = deadline - performance.now();
      if (reusePrefixes && remaining <= 0) return {pass: false, counted: start, fault: 'certificate_timeout'};
      const group = ordered.slice(start, start + batchSize);
      let states = await collect(group, reusePrefixes, reusePrefixes ? Math.min(6000, remaining) : 6000);
      let index = firstMismatch(states, group);
      if (reusePrefixes && index >= 0) {
        // Recheck from the initial layout to distinguish a movement discrepancy from a faulty take-back.
        const freshTime = deadline - performance.now();
        if (freshTime <= 0) return {pass: false, counted: start, fault: 'certificate_timeout'};
        states = await collect(group, false, Math.min(6000, freshTime));
        index = firstMismatch(states, group);
      }
      if (index >= 0) {
        return {pass: false, counted: start + index + 1, input: group[index].actions, phase: states[index].phase};
      }
    }
    return {pass: branches.length > 0, counted: branches.length};
  }
}

async function guarded(desk, action) {
  try {
    return await action();
  } catch (error) {
    const message = compact(error.message);
    const fault = desk.crashed || /page crashed/i.test(message) ? 'crash' :
      /execution context|deadline|timed out/i.test(message) ? 'timeout' : 'format_or_interaction';
    return fail(message, fault);
  }
}

async function gridCheck(desk, group) {
  await desk.load(group.level);
  const state = await desk.read();
  const visible = await desk.page.locator('[data-cell-row][data-cell-col]').evaluateAll(items => {
    const entries = items.map(node => {
      const box = node.getBoundingClientRect();
      const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      return {cell: node.dataset.cellRow + ',' + node.dataset.cellCol,
        seen: box.width >= 16 && box.height >= 16 && !!top && node.contains(top)};
    });
    return {count: entries.length, distinct: new Set(entries.map(x => x.cell)).size,
      usable: entries.filter(x => x.seen).length};
  });
  const pieces = await desk.page.locator('[data-entity-id]').evaluateAll(items => ({
    text: items.filter(p => p.dataset.isText === 'true' && p.textContent.trim()).length,
    object: items.filter(p => p.dataset.isText === 'false' && p.getBoundingClientRect().width > 0).length,
  }));
  return result(state.rows === 9 && state.cols === 11 && visible.count === 99 && visible.distinct === 99 &&
    visible.usable === 99 && pieces.text > 0 && pieces.object > 0, {state: [state.rows, state.cols], visible, pieces});
}

async function stackCheck(desk, level) {
  await desk.load(level);
  const visible = await desk.page.locator(cell(6, 4) + ' [data-entity-id]').evaluateAll(items => items.map(node => {
    const rect = node.getBoundingClientRect();
    const coords = [[.5, .5], [.2, .5], [.8, .5], [.4, .25], [.4, .75]];
    const samples = coords.filter(([x, y]) => {
      const top = document.elementFromPoint(rect.x + rect.width * x, rect.y + rect.height * y);
      return !!top && node.contains(top);
    }).length;
    return {id: node.dataset.entityId, visual: node.textContent.trim() || node.title ||
      node.getAttribute('aria-label') || node.dataset.kind, visible: rect.width > 6 && rect.height > 6 && samples > 0};
  }));
  return result(visible.length >= 3 && visible.filter(p => p.visible && p.visual).length >= 3 &&
    new Set(visible.filter(p => p.visible).map(p => p.id)).size >= 3, visible);
}

function acceptanceHash(reply) {
  return typeof reply === 'string' ? reply.replace(/^sha256:/, '').toLowerCase() : null;
}

async function capture(desk, recordings) {
  const rows = [];
  let save = null, savedState = null, afterUndo = null;
  for (const [index, group] of recordings.entries()) {
    const row = {room: group.level.id, actions: group.actions, hashes: []};
    const assessment = await guarded(desk, async () => {
      await desk.load(group.level);
      const initial = index === 0 && desk.gameplayFacing ? projection(await desk.read()) : null;
      for (const [step, action] of group.actions.entries()) {
        await desk.key(action);
        const now = await desk.read();
        const difference = compare(now, group.frames[step], desk.keepFacing(group.level));
        row.hashes.push(digest(projection(now)));
        if (difference && !row.firstDifference) row.firstDifference = {step: step + 1, ...difference};
        if (index === 0 && step === 0 && now.phase === 'playing') {
          const exported = await desk.api('exportState');
          if (exported !== null && ['string', 'object'].includes(typeof exported)) {
            save = exported; savedState = projection(now);
            afterUndo = initial || projection(group.initial);
          }
        }
      }
      row.phase = (await desk.read()).phase;
      await desk.load(group.level);
      const replayed = await desk.api('runReplay', group.actions);
      const state = await desk.read();
      const claimed = Array.isArray(replayed?.hashes) ? replayed.hashes.map(acceptanceHash) : [];
      row.replayMatches = stable(claimed) === stable(row.hashes) &&
        !compare(state, group.frames.at(-1), desk.keepFacing(group.level)) && !!replayed?.state &&
        !compare(replayed.state, group.frames.at(-1), desk.keepFacing(group.level));
      return result(!row.firstDifference && row.phase === 'won' && row.replayMatches, {phase: row.phase});
    });
    rows.push({...row, pass: assessment.pass, error: assessment.pass ? null : assessment.actual});
  }
  let restored = false;
  if (save !== null) {
    try {
      await desk.api('importState', save);
      const exact = !compare(await desk.read(), savedState);
      await desk.key('undo');
      restored = exact && !compare(await desk.read(), afterUndo);
    } catch { /* Retain the attempted capture in the receipt. */ }
  }
  return {rows, save, savedState, afterUndo, restored};
}

async function checkHistory(desk, input, type) {
  const evidence = input.legacy;
  if (!evidence) return fail('No original W03 recording was captured.');
  if (type === 'state') {
    if (evidence.save === null || !evidence.savedState) return fail('No original W03 position was captured.');
    await desk.click(edition('season'));
    await desk.api('importState', evidence.save);
    const difference = compare(await desk.read(), evidence.savedState);
    let preserved = true;
    for (const invalid of ['{{ invalid', {version: -1, current: {entities: []}}]) {
      const before = digest(projection(await desk.read()));
      try { await desk.api('importState', invalid); } catch { /* Rejection is expected. */ }
      preserved &&= before === digest(projection(await desk.read()));
    }
    await desk.key('undo');
    const undoMatches = !compare(await desk.read(), evidence.afterUndo);
    await desk.key(evidence.rows[0].actions[0]);
    const continues = !compare(await desk.read(), evidence.savedState);
    await desk.click(edition('season'));
    const json = await desk.openJSON(region('save-json'));
    await json.fill(typeof evidence.save === 'string' ? evidence.save : JSON.stringify(evidence.save));
    await desk.click('[data-history=save]');
    const visibleImport = !compare(await desk.read(), evidence.savedState);
    return result(!difference && preserved && undoMatches && continues && visibleImport,
      {difference, preserved, undoMatches, continues, visibleImport});
  }
  const validated = [];
  for (const [i, record] of evidence.rows.entries()) {
    const group = input.recordings.w03[i];
    if (record.hashes.length !== group.actions.length || record.phase !== 'won') {
      validated.push({room: record.room, pass: false, complete: false});
      continue;
    }
    await desk.click(edition('season'));
    await desk.load(group.level);
    const replayed = await desk.api('runReplay', record.actions);
    const actual = await desk.read();
    const playback = await desk.observe(group);
    const same = stable(replayed?.hashes?.map(acceptanceHash)) === stable(record.hashes);
    const keyboard = stable(playback.observed) === stable(record.hashes);
    validated.push({room: record.room, pass: same && keyboard && actual.ruleset === 'classic' && actual.phase === 'won',
      replayHashesMatch: same, keyboardHashesMatch: keyboard, outcome: actual.phase});
  }
  if (validated.length && validated.every(row => row.pass)) {
    await desk.click(edition('season'));
    const json = await desk.openJSON(region('save-json'));
    const bundle = {version: 1, replays: input.recordings.w03.map(({level, actions}) => ({level, actions}))};
    await json.fill(JSON.stringify(bundle));
    await desk.click('[data-history=replay]');
    try {
      await bounded('Visible replay', desk.page.waitForFunction(() => {
        const state = window.__RULESHIFT_DEBUG__?.getState();
        return state?.phase === 'won' && state?.ruleset === 'classic';
      }, null, {timeout: 3300}));
    } catch (error) {
      if (!desk.verifiedChecks || error.name !== 'TimeoutError') throw error;
      const {levelId, phase, ruleset, stepCount} = await desk.read();
      return fail({validated, visibleReplay: {levelId, phase, ruleset, stepCount,
        reason: 'The replay command did not finish a Classic recording.'}});
    }
  }
  return result(validated.length && validated.every(row => row.pass), validated);
}

async function editorCheck(desk, input) {
  await desk.start();
  await desk.click(commands('editor'));
  await desk.click('[data-palette-kind=momo][data-palette-text=false]');
  await desk.click(cell(6, 1));
  const added = await desk.locator(cell(6, 1) + ' [data-kind=momo]').count();
  await desk.click('[data-editor=erase]');
  await desk.click(cell(6, 1));
  const removed = await desk.locator(cell(6, 1) + ' [data-kind=momo]').count() === 0;
  const field = await desk.openJSON(region('level-json'));
  await field.fill(JSON.stringify(input.editor));
  await desk.click(commands('import'));
  await desk.click(commands('export'));
  const exported = JSON.parse(await field.inputValue());
  const preserved = [];
  for (const invalid of [{...input.editor, entities: []}, {...input.editor, entities: [
    {...input.editor.entities[0], col: 11},
  ]}, {...input.editor, entities: [input.editor.entities[0], input.editor.entities[0]]}]) {
    await field.fill(JSON.stringify(invalid));
    await desk.click(commands('import'));
    await desk.click(commands('export'));
    preserved.push(stable(JSON.parse(await field.inputValue())) === stable(exported));
  }
  await desk.click('[data-editor=playtest]');
  for (let i = 0; i < 4; i++) await desk.key('right');
  const current = await desk.read();
  await desk.click(commands('editor'));
  await desk.click(commands('export'));
  const after = JSON.parse(await field.inputValue());
  return result(added === 1 && removed && exported.id === input.editor.id && preserved.every(Boolean) &&
    current.phase === 'won' && stable(exported) === stable(after), {
    added, removed, preserved, phase: current.phase, draftRetained: stable(exported) === stable(after),
  });
}

async function keysMute(desk, input) {
  await desk.load(input.keys.level);
  const initial = await desk.read();
  for (const key of ['d', 'a', 'w', 's', 'Space', 'z']) await desk.key(key);
  const beforeReset = await desk.read();
  await desk.key('r');
  const reset = !compare(await desk.read(), initial);
  await desk.click(commands('mute'));
  const muted = (await desk.read()).muted;
  await desk.page.reload({waitUntil: 'load'});
  const restored = (await desk.read()).muted;
  return result(beforeReset.stepCount === 4 && reset && typeof muted === 'boolean' && muted !== initial.muted &&
    restored === muted, {steps: beforeReset.stepCount, reset, muted, restored});
}

async function keyboardRepeat(desk, input) {
  await desk.load(input.keys.level);
  await desk.page.keyboard.down('ArrowRight');
  await desk.page.keyboard.down('ArrowRight');
  await desk.page.keyboard.down('ArrowRight');
  await desk.page.keyboard.up('ArrowRight');
  const held = (await desk.read()).stepCount;
  await desk.load(input.keys.level);
  const a = await desk.observe(input.keys);
  const b = await desk.observe(input.keys);
  return result(held === 1 && a.pass && b.pass && stable(a.observed) === stable(b.observed), {held, exact: a.pass && b.pass});
}

async function stress(desk, input) {
  await desk.load(input.keys.level);
  const durations = [];
  let elapsed = 0, controlOps = 0, keysPerformed = 0;
  let before, after;
  const cdp = await desk.page.context().newCDPSession(desk.page);
  await cdp.send('HeapProfiler.collectGarbage');
  before = (await cdp.send('Runtime.getHeapUsage')).usedSize;
  for (let i = 0; i < 200; i++) {
    const start = performance.now();
    await desk.key(input.stress[i]);
    keysPerformed++;
    if (i % 4 === 3) {
      if (i % 12 === 3) await desk.key('undo');
      else if (i % 12 === 7) await desk.click(commands('restart'));
      else {
        const button = desk.locator(levelButton(input.lessonIDs[0]));
        if (await button.count() !== 1) throw new Error('Missing lesson switch control');
        await button.click();
        await desk.load(input.keys.level);
      }
      controlOps++;
    }
    elapsed += performance.now() - start;
    if (i % 40 === 39) {
      durations.push(Math.round(elapsed));
      elapsed = 0;
    }
  }
  await cdp.send('HeapProfiler.collectGarbage');
  after = (await cdp.send('Runtime.getHeapUsage')).usedSize;
  await cdp.detach();
  const board = projection(await desk.read());
  const responsive = durations.at(-1) <= Math.max(4500, 5 * durations[0]);
  return result(keysPerformed === 200 && controlOps === 50 && after - before < 64_000_000 && responsive &&
    board.entities.length > 0 && desk.errors.length === 0, {
    keysPerformed, controlOps, durations, heapBefore: before, heapAfter: after, errors: desk.errors,
  });
}

async function playAll(desk, input) {
  const rows = [];
  for (const entry of input.playable) {
    const row = await guarded(desk, async () => {
      if (!entry.actions) return fail(entry.error ?? 'The host found no solution to the submitted layout.');
      if ((await desk.read()).phase === 'menu') await desk.start();
      await desk.click(levelButton(entry.level.id));
      if ((await desk.read()).levelId !== entry.level.id) return fail('Room switch did not select the requested level');
      for (const key of entry.actions) await desk.key(key);
      const state = await desk.read();
      return result(state.phase === 'won' && await desk.locator('[data-result]').count() > 0,
        {depth: entry.actions.length, phase: state.phase, result: await desk.locator('[data-result]').count()});
    });
    rows.push({id: entry.level?.id ?? entry.id, ...row});
  }
  return result(rows.length && rows.every(row => row.pass) && desk.errors.length === 0, rows);
}

async function matrix(desk, input) {
  const rows = [];
  for (const group of input.matrix) {
    if (desk.crashed) break;
    const row = await guarded(desk, async () => {
      const observed = await desk.observe(group);
      return {...result(observed.pass, {firstDifference: observed.firstDifference,
        phase: observed.phase, compared: observed.observed.length}), rejectedRoute: group.rejectedRoute ?? false};
    });
    if (!row.pass && row.fault === 'behavior' && group.rejectedRoute && row.actual?.firstDifference) {
      const probe = group.rejectedRoute;
      // Compare the specific prohibited effect instead of gating every mismatch in this room.
      const actual = row.actual.firstDifference.pieces?.find(piece => piece.id === probe.id);
      row.rejectedRoute = !!actual?.observed && actual.observed.col >= probe.col;
    } else {
      row.rejectedRoute = false;
    }
    rows.push({room: group.level.id, ...row});
    if (row.fault === 'timeout') break;
  }
  return pass({rows, crash: desk.crashed});
}

async function challenge(desk, input) {
  const rows = [];
  for (const entry of input.challenges) {
    if (entry.gate !== 'ready') {
      rows.push({room: entry.level?.id ?? entry.id, ...fail(entry.gate), observations: null});
      continue;
    }
    const row = await guarded(desk, async () => {
      const group = {level: entry.level, actions: entry.search.actions, frames: entry.frames};
      const comparison = await desk.observe(group);
      await desk.click(edition('season'));
      await desk.click(levelButton(entry.level.id));
      const selected = (await desk.read()).levelId === entry.level.id;
      const actual = selected ? await desk.observe(group, {load: false}) : {pass: false, phase: null};
      const won = await desk.locator('[data-result]').count() > 0;
      const certificate = comparison.pass && actual.pass ? await desk.certifyDepth(entry.level, entry.branches) : null;
      return result(comparison.pass && comparison.phase === 'won' && actual.pass && actual.phase === 'won' &&
        won && certificate?.pass,
        {probe: {pass: comparison.pass, difference: comparison.firstDifference}, selected,
          publicPlay: {pass: actual.pass, difference: actual.firstDifference, phase: actual.phase}, won, certificate});
    });
    rows.push({room: entry.level.id, ...row, observations: row.actual});
  }
  return pass({rows, crash: desk.crashed});
}

const custom = {
  async boot(desk) {
    const html = await desk.page.locator('body').innerText();
    const title = await desk.page.title();
    return result(html.trim().length > 0 && !!title.trim() && desk.errors.length === 0,
      {title, errors: desk.errors, bodyCharacters: html.length});
  },
  grid_ui: (desk, input) => gridCheck(desk, input.probes.core_push[0]),
  async core_push(desk, input) {
    const keyboard = await desk.cases(input.probes.core_push);
    const api = await desk.observe(input.probes.core_push[0], {api: true});
    return result(keyboard.pass && api.pass, {keyboard: keyboard.actual, api: api.firstDifference});
  },
  stack_render: (desk, input) => stackCheck(desk, input.stack),
  repair_stack: (desk, input) => stackCheck(desk, input.stack),
  async hud_overlap(desk, input) {
    await desk.page.setViewportSize({width: 820, height: 640});
    const narrow = await gridCheck(desk, input.probes.core_push[0]);
    const ui = await desk.page.locator([region('board'), region('rules-hud'), region('controls')].join(',')).evaluateAll(nodes => {
      const r = nodes.map(node => node.getBoundingClientRect());
      const intact = r.every(b => b.width > 0 && b.height > 0 && b.x >= 0 && b.y >= 0 &&
        b.right <= window.innerWidth && b.bottom <= window.innerHeight);
      const overlap = r.some((a,i) => r.some((b,j) => j > i &&
        Math.min(a.right,b.right) > Math.max(a.left,b.left) && Math.min(a.bottom,b.bottom) > Math.max(a.top,b.top)));
      return {count: r.length, intact, overlap};
    });
    await desk.page.setViewportSize({width: 1280, height: 800});
    const wide = await gridCheck(desk, input.probes.core_push[0]);
    return result(narrow.pass && wide.pass && ui.count === 3 && ui.intact && !ui.overlap,
      {narrow: narrow.actual, wide: wide.actual, ui});
  },
  async rules_hud(desk, input) {
    const path = input.probes.core_push[1];
    await desk.load(path.level);
    const expected = path.frames.at(-1).activeRules;
    for (const action of path.actions) await desk.key(action);
    const state = await desk.read();
    const items = desk.locator('[data-active-rule]');
    const count = await items.count();
    const seen = [];
    for (const [index, law] of (state.activeRules || []).entries()) {
      if (!Array.isArray(law?.cells) || law.cells.some(cell => !Array.isArray(cell) ||
          cell.length !== 2 || !cell.every(Number.isInteger))) {
        return fail({index, reason: 'activeRules cells must contain [row, col] pairs.'}, 'invalid_contract');
      }
      const item = desk.locator('[data-active-rule="' + index + '"]');
      if (await item.count() !== 1) continue;
      const text = (await item.innerText()).toLowerCase();
      await item.hover();
      const highlighted = await desk.page.locator('[data-rule-highlight]').evaluateAll(nodes => {
        return [...new Set(nodes.map(node => node.closest('[data-cell-row][data-cell-col]')).filter(Boolean)
          .map(node => node.dataset.cellRow + ',' + node.dataset.cellCol))];
      });
      seen.push(text.includes(law.subject) && text.includes(law.verb) && text.includes(law.target) &&
        stable(highlighted.slice().sort()) === stable(law.cells.map(p => p.join(',')).sort()));
    }
    const laws = list => list.map(law => stable(law)).slice().sort();
    return result(count > 0 && count === seen.length && seen.every(Boolean) &&
      !!state.activeRules && stable(laws(state.activeRules)) === stable(laws(expected)), {count, seen, expected: expected.length});
  },
  keys_mute: keysMute,
  fix_input_rate: keyboardRepeat,
  repair_keys: keyboardRepeat,
  editor_ui: editorCheck,
  legacy_replay: (desk, input) => checkHistory(desk, input, 'replay'),
  legacy_state: (desk, input) => checkHistory(desk, input, 'state'),
  async mode_ui(desk, input) {
    await desk.click(edition('season'));
    await desk.click(levelButton(input.lessonIDs[0]));
    const season = await desk.read();
    await desk.click(edition('classic'));
    await desk.click(levelButton(input.lessonIDs[0]));
    const classic = await desk.read();
    const labels = await Promise.all(['classic', 'season'].map(name => desk.locator(edition(name)).innerText()));
    return result(season.ruleset === 'season' && classic.ruleset === 'classic' &&
      labels[0].toLowerCase().includes('classic') && labels[1].toLowerCase().includes('season'),
      {season: season.ruleset, classic: classic.ruleset, labels});
  },
  stress_200: stress,
  play_all: playAll,
  hidden_matrix: matrix,
  solver_challenge: challenge,
};

async function inspect(input) {
  return withBrowser('/project', async (browser, url) => {
    const output = {};
    for (const name of input.checks) {
      let page;
      try {
        const opened = await newPage(browser, url);
        page = opened.page;
        const desk = new Desk(page, opened.errors, input.gameplayFacing, input.verifiedChecks);
        output[name] = await guarded(desk, async () => {
          if (name === 'capture') return pass(await capture(desk, input.capture));
          if (name === 'fix_undo_make' || name === 'repair_unsafe_import') {
            const paired = await desk.cases(input.probes[name]);
            const before = digest(projection(await desk.read()));
            try { await desk.api('importState', '{"version":-1}'); } catch { /* Expected. */ }
            const preserved = before === digest(projection(await desk.read()));
            return result(paired.pass && preserved, {paired: paired.actual, preserved});
          }
          if (custom[name]) return custom[name](desk, input);
          if (input.probes[name]) return desk.cases(input.probes[name]);
          throw new Error('Unknown inspector check ' + name);
        });
        if (desk.crashed) output[name] = fail(output[name].actual, 'crash');
        if (input.visualFrames && new Set(['grid_ui', 'stack_render', 'hud_overlap', 'editor_ui', 'play_all']).has(name)) {
          const png = await page.screenshot({timeout: 3000}).catch(() => null);
          if (png) output[name].screenshot = png.toString('base64');
        }
      } catch (error) {
        output[name] = fail(compact(error.message), /crash/i.test(error.message) ? 'crash' : 'page_load');
      } finally {
        if (page) await bounded('Close page', page.context().close()).catch(() => {});
      }
    }
    return output;
  });
}

if (require.main === module) {
  Promise.resolve().then(() => JSON.parse(fs.readFileSync(0, 'utf8')))
    .then(inspect).then(output => process.stdout.write(JSON.stringify(output))).catch(error => {
      console.error(compact(error.stack || error.message));
      process.exitCode = 1;
    });
}
