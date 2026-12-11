(() => {
  'use strict';
  const {Engine, nouns, words, validate, hash, clone} = window.RuleShift;
  const config = window.RULESHIFT_CONFIG;
  const game = new Engine();
  const levels = new Map(config.levels.map(level => [level.id, validate(level)]));
  const custom = new Set();
  const $ = id => document.getElementById(id);
  const message = text => { $('feedback').textContent = text; };
  let muted = localStorage.getItem('ruleshift-muted') === '1';
  let mode = 'classic', menu = true, editing = false, draft, selected, audio;
  let editorId = 0;

  function button(parent, label, attributes, action) {
    const node = document.createElement('button');
    node.type = 'button';
    node.textContent = label;
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    if (action) node.addEventListener('click', action);
    parent.append(node);
    return node;
  }

  function sound(action) {
    if (muted || !window.AudioContext) return;
    try {
      audio ??= new AudioContext();
      const tone = audio.createOscillator(), gain = audio.createGain();
      tone.frequency.value = action === 'undo' ? 340 : 260;
      gain.gain.setValueAtTime(0.025, audio.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.08);
      tone.connect(gain).connect(audio.destination);
      tone.start(); tone.stop(audio.currentTime + 0.09);
    } catch { /* Sound is optional when the browser suspends audio. */ }
  }

  function state() {
    return {...game.get(), phase: editing ? 'editor' : menu ? 'menu' : game.current.phase,
      muted, levels: [...levels.keys()].filter(id => !custom.has(id)), customLevels: [...custom]};
  }

  function play(action, audible) {
    if (editing || menu) return state();
    game.input(action);
    if (audible) sound(action);
    render();
    return state();
  }

  function load(raw) {
    game.load(raw);
    editing = false; menu = false; mode = game.level.ruleset;
    render();
    return state();
  }

  function start(id = levels.keys().next().value) {
    const level = levels.get(id);
    if (level) load({...level, ruleset: mode});
  }

  function toggleEditor() {
    if (editing) {
      if (draft?.entities.length) startDraft();
      return;
    }
    draft ??= {id: 'custom-workshop', ruleset: mode, grid: Array(9).fill('.'.repeat(11)), entities: []};
    editing = true; menu = false; selected ??= {kind: 'momo', isText: false};
    message('Place a piece or choose a word from the palette.');
    render();
  }

  function startDraft() {
    try {
      const level = validate(draft);
      levels.set(level.id, level);
      custom.add(level.id);
      load(level);
    } catch (error) { message(error.message); }
  }

  function editCell(row, col) {
    if (draft.grid[row][col] === '#') return;
    if (selected === 'erase') {
      const last = draft.entities.findLastIndex(p => p.row === row && p.col === col);
      if (last >= 0) draft.entities.splice(last, 1);
    } else if (selected) {
      while (draft.entities.some(p => p.id === 'edit-' + editorId)) editorId++;
      draft.entities.push({id: 'edit-' + editorId++, ...selected, row, col, dir: 'right'});
    }
    render();
  }

  function drawBoard(current) {
    const board = $('board');
    board.replaceChildren();
    const source = editing ? draft : game.level;
    for (let row = 0; row < 9; row++) {
      for (let col = 0; col < 11; col++) {
        const cell = document.createElement('div');
        cell.className = 'cell' + (source.grid[row][col] === '#' ? ' block' : '');
        cell.setAttribute('role', 'gridcell');
        cell.setAttribute('aria-label', 'Row ' + (row + 1) + ', column ' + (col + 1));
        cell.dataset.cellRow = row; cell.dataset.cellCol = col;
        const occupants = (editing ? draft.entities : current.entities).filter(p => p.row === row && p.col === col);
        for (const piece of occupants) {
          const chip = document.createElement('span');
          chip.className = 'piece';
          chip.dataset.entityId = piece.id; chip.dataset.kind = piece.kind;
          chip.dataset.isText = piece.isText; chip.dataset.z = piece.z || 0;
          chip.textContent = piece.isText ? piece.kind : piece.kind[0].toUpperCase() + piece.kind.slice(1);
          chip.title = (piece.isText ? 'Word: ' : 'Piece: ') + piece.kind;
          cell.append(chip);
        }
        if (editing) cell.addEventListener('click', () => editCell(row, col));
        board.append(cell);
      }
    }
  }

  function highlight(law) {
    const board = $('board');
    for (const cell of board.querySelectorAll('[data-rule-highlight]')) delete cell.dataset.ruleHighlight;
    if (!law) return;
    for (const [row, col] of law.cells) {
      board.querySelector('[data-cell-row="' + row + '"][data-cell-col="' + col + '"]').dataset.ruleHighlight = '';
    }
  }

  function side(current) {
    $('side-title').textContent = editing ? 'Room pieces' : 'Active rules';
    $('palette').hidden = !editing; $('rules').hidden = editing;
    $('rules').replaceChildren(); $('palette').replaceChildren();
    if (editing) {
      for (const isText of [false, true]) {
        for (const kind of isText ? words : nouns) {
          const attrs = {'data-palette-kind': kind, 'data-palette-text': String(isText),
            'aria-pressed': String(selected?.kind === kind && selected?.isText === isText)};
          button($('palette'), isText ? kind.toUpperCase() : kind, attrs,
            () => { selected = {kind, isText}; side(current); });
        }
      }
      button($('palette'), 'Erase', {'data-editor': 'erase', 'aria-pressed': String(selected === 'erase')},
        () => { selected = 'erase'; side(current); });
      button($('palette'), 'Playtest', {'data-editor': 'playtest'}, startDraft);
      return;
    }
    current.activeRules.forEach((law, index) => {
      const title = [law.subject, law.cond && 'on ' + law.cond.join(' and '), law.verb,
        law.negated && 'not', law.target].filter(Boolean).join(' ').toUpperCase();
      const marker = button($('rules'), title, {'data-active-rule': index}, () => highlight(law));
      marker.addEventListener('mouseenter', () => highlight(law));
      marker.addEventListener('mouseleave', () => highlight(null));
      marker.addEventListener('focus', () => highlight(law));
      marker.addEventListener('blur', () => highlight(null));
    });
  }

  function toolbar(current) {
    const bar = $('toolbar');
    bar.replaceChildren();
    if (menu || current.phase === 'won' || current.phase === 'stalled') {
      button(bar, 'Start', {'data-command': 'start'}, () => start());
    }
    button(bar, 'Undo', {'data-command': 'undo'}, () => play('undo', true));
    button(bar, 'Restart', {'data-command': 'restart'}, () => menu ? start() : play('restart', true));
    button(bar, 'Wait', {'data-command': 'wait'}, () => play('wait', true));
    button(bar, muted ? 'Sound off' : 'Sound on', {'data-command': 'mute', 'aria-pressed': String(muted)}, () => {
      muted = !muted;
      localStorage.setItem('ruleshift-muted', muted ? '1' : '0');
      render();
    });
    if (config.editor) button(bar, editing ? 'Play room' : 'Room editor', {'data-command': 'editor'}, toggleEditor);
    for (const ruleset of config.modes ? ['classic', 'season'] : ['classic']) {
      const label = ruleset === 'classic' ? 'Classic' : 'Season';
      button(bar, label, {'data-rules': ruleset, 'aria-pressed': String(mode === ruleset)}, () => {
        mode = ruleset;
        if (!editing) load({...game.level, ruleset}); else draft.ruleset = ruleset;
        render();
      });
    }
    $('levels').replaceChildren();
    for (const [id, level] of levels) {
      button($('levels'), level.meta?.title || id, {'data-level': id, 'data-current': String(id === current.levelId)},
        () => start(id));
    }
  }

  function restore(raw) {
    game.restore(raw);
    mode = game.level.ruleset; menu = false; editing = false;
    render();
    return state();
  }

  async function replay(actions) {
    if (!Array.isArray(actions) || actions.some(action => ![
      'up', 'down', 'left', 'right', 'wait', 'undo', 'restart',
    ].includes(action))) throw new Error('Invalid input recording');
    const hashes = [];
    for (const action of actions) hashes.push(await hash(play(action)));
    return {hashes, state: state()};
  }

  async function importRecording() {
    const data = JSON.parse($('payload').value);
    if (data.version !== 1 || !Array.isArray(data.replays) || !data.replays.length) throw new Error('Invalid recording');
    const local = data.replays.map(row => {
      if (!Array.isArray(row.actions) || row.actions.some(action => ![
        'up', 'down', 'left', 'right', 'wait', 'undo', 'restart',
      ].includes(action))) throw new Error('Invalid recorded action');
      return {level: validate(row.level), actions: row.actions};
    });
    for (const row of local) {
      levels.set(row.level.id, row.level);
      custom.add(row.level.id);
      load(row.level);
      await replay(row.actions);
    }
  }

  function transfer() {
    const json = $('payload');
    json.setAttribute('data-region', editing ? 'level-json' : 'save-json');
    $('field-label').textContent = editing ? 'Room layout (JSON)' : 'Saved position or recording (JSON)';
    const controls = $('transfer-actions');
    controls.replaceChildren();
    button(controls, 'Export JSON', {'data-command': 'export'}, () => {
      json.value = JSON.stringify(editing ? draft : game.save(), null, 2);
      message('Exported to the JSON field.');
    });
    button(controls, 'Import JSON', {'data-command': 'import', 'data-history': 'save'}, () => {
      try {
        if (editing) { draft = validate(json.value); render(); } else restore(json.value);
        message('Imported.');
      } catch (error) { message(error.message); }
    });
    if (!editing && config.modes) button(controls, 'Play recording', {'data-history': 'replay'}, async () => {
      try { await importRecording(); message('Recording played.'); }
      catch (error) { message(error.message); }
    });
  }

  function render() {
    const current = state();
    $('where').textContent = editing ? 'Room editor' : (game.level.meta?.title || current.levelId);
    $('edition').textContent = (mode === 'classic' ? 'Classic' : 'Season') + ' · ' + current.stepCount + ' steps';
    toolbar(current);
    drawBoard(current);
    side(current);
    transfer();
    $('outcome').hidden = !['won', 'stalled'].includes(current.phase);
    $('outcome').textContent = current.phase === 'won' ? 'Room solved' : 'Stalled · undo to try another path';
  }

  const keys = new Map(Object.entries({
    arrowup: 'up', w: 'up', arrowdown: 'down', s: 'down', arrowleft: 'left', a: 'left',
    arrowright: 'right', d: 'right', ' ': 'wait', z: 'undo', r: 'restart',
  }));
  window.addEventListener('keydown', event => {
    if (event.repeat || ['INPUT', 'TEXTAREA', 'SELECT'].includes(event.target.tagName)) return;
    const action = keys.get(event.key.toLowerCase());
    if (action) { event.preventDefault(); play(action, true); }
  });
  game.load(levels.values().next().value);
  render();
  window.__RULESHIFT_DEBUG__ = {getState: state, loadLevel: load, stepInput: play, runReplay: replay,
    exportState: () => game.save(), importState: restore};
})();
