/* RuleShift's editable reference game engine. */
(() => {
  'use strict';
  const nouns = 'momo stone wall banner pool ember gate key'.split(' ');
  const properties = 'you push stop win defeat sink float hot melt open shut tele swap move'.split(' ');
  const words = [...nouns, ...properties, ...'is has make and on not text'.split(' ')];
  const moves = {up: [-1, 0], down: [1, 0], left: [0, -1], right: [0, 1]};
  const reverse = {up: 'down', down: 'up', left: 'right', right: 'left'};
  const classic = {heat_cross: false, hazards_first: false, conditional_not: false, gate_chain: true, stack_swap: false};
  const options = window.RULESHIFT_CONFIG || {};
  const clone = value => JSON.parse(JSON.stringify(value));
  const compare = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  const byId = (a, b) => compare(a.id, b.id);
  const cellKey = (r, c) => r + ':' + c;
  const subjectOf = piece => piece.isText ? 'text' : piece.kind;
  const verbs = ['is', 'has', 'make'];
  const subjects = [...nouns, 'text'];
  const maxPieces = 192;
  const validId = value => typeof value === 'string' && /^[A-Za-z0-9_-]{1,64}$/.test(value);

  function validPiece(piece, grid) {
    return piece && validId(piece.id) && typeof piece.isText === 'boolean' &&
      (piece.isText ? words : nouns).includes(piece.kind) &&
      Number.isInteger(piece.row) && Number.isInteger(piece.col) &&
      grid[piece.row]?.[piece.col] === '.' && Object.hasOwn(moves, piece.dir ?? 'right');
  }

  function validate(raw) {
    const level = typeof raw === 'string' ? JSON.parse(raw) : clone(raw);
    if (!level || !validId(level.id) || !Array.isArray(level.grid) || level.grid.length !== 9 ||
        level.grid.some(row => typeof row !== 'string' || !/^[.#]{11}$/.test(row)) ||
        !Array.isArray(level.entities) || !level.entities.length || level.entities.length > maxPieces ||
        level.entities.some(piece => !validPiece(piece, level.grid)) ||
        new Set(level.entities.map(piece => piece.id)).size !== level.entities.length ||
        !['season', 'classic'].includes(level.ruleset ?? 'classic')) {
      throw new Error('Invalid room layout or pieces');
    }
    level.ruleset ??= 'classic';
    level.entities = level.entities.map(({id, kind, isText, row, col, dir = 'right'}) => ({
      id, kind, isText, row, col, dir,
    })).sort(byId);
    return level;
  }

  const lineCells = [
    ...Array.from({length: 9}, (_, r) => Array.from({length: 11}, (_, c) => [r, c])),
    ...Array.from({length: 11}, (_, c) => Array.from({length: 9}, (_, r) => [r, c])),
  ];
  let lastWords = '', lastRules = [];
  function parse(entities) {
    const letters = entities.filter(p => p.isText).map(p => [p.row, p.col, p.kind]);
    const fingerprint = letters.map(JSON.stringify).sort().join('|');
    if (fingerprint === lastWords) return lastRules;
    const tiles = new Map();
    for (const [row, col, kind] of letters) {
      const key = cellKey(row, col);
      if (!tiles.has(key)) tiles.set(key, new Set());
      tiles.get(key).add(kind);
    }
    const result = new Map();
    for (const cells of lineCells) {
      const strip = cells.map(([row, col]) => tiles.get(cellKey(row, col)) || new Set());
      const phrases = [];
      const tokens = (i, accepted) => [...(strip[i] || [])].filter(word => accepted.includes(word));
      function* terms(i, accepted) {
        for (const word of tokens(i, accepted)) yield [word, i + 1];
        if (strip[i]?.has('not')) {
          for (const word of tokens(i + 1, accepted)) yield ['not ' + word, i + 2];
        }
      }
      function* list(i, accepted) {
        for (const [word, j] of terms(i, accepted)) {
          yield [[word], j];
          if (strip[j]?.has('and')) {
            for (const [tail, stop] of list(j + 1, accepted)) yield [[word, ...tail], stop];
          }
        }
      }
      function finish(start, members, cond, i) {
        for (const verb of tokens(i, verbs)) {
          for (const [targets, end] of list(i + 1, verb === 'is' ? [...nouns, ...properties] : nouns)) {
            phrases.push({start, end, members, cond, verb, targets});
          }
        }
      }
      for (let start = 0; start < strip.length; start++) {
        for (const [members, i] of list(start, subjects)) {
          finish(start, members, null, i);
          if (strip[i]?.has('on')) {
            for (const [cond, j] of list(i + 1, subjects)) finish(start, members, cond, j);
          }
        }
      }
      for (const {start, end, members, cond, verb, targets} of phrases) {
        if (phrases.some(p => p.start <= start && p.end >= end && (p.start !== start || p.end !== end))) continue;
        for (const subject of members) {
          for (const rawTarget of targets) {
            const negated = rawTarget.startsWith('not ');
            const law = {subject, cond, verb, target: negated ? rawTarget.slice(4) : rawTarget,
              negated, cells: cells.slice(start, end)};
            result.set(JSON.stringify(law), law);
          }
        }
      }
    }
    lastWords = fingerprint;
    lastRules = [...result.values()];
    return lastRules;
  }

  function ruleView(entities) {
    const laws = parse(entities);
    const at = new Map();
    const targets = new Map();
    const selected = new Map();
    for (const p of entities) {
      const key = cellKey(p.row, p.col);
      if (!at.has(key)) at.set(key, []);
      at.get(key).push(p);
    }
    for (const piece of entities) {
      const subject = subjectOf(piece);
      const neighbors = at.get(cellKey(piece.row, piece.col)).filter(p => p.id !== piece.id).map(subjectOf);
      const on = term => term.startsWith('not ') ? !neighbors.includes(term.slice(4)) : neighbors.includes(term);
      const applicable = laws.filter(law => {
        const match = law.subject.startsWith('not ') ? subject !== 'text' && subject !== law.subject.slice(4) :
          law.subject === subject;
        return match && (!law.cond || law.cond.every(on));
      });
      const accepted = Object.fromEntries(verbs.map(verb => [verb, new Set()]));
      const denied = Object.fromEntries(verbs.map(verb => [verb, new Set()]));
      if (piece.isText) accepted.is.add('push');
      for (const law of applicable) (law.negated ? denied : accepted)[law.verb].add(law.target);
      for (const verb of verbs) {
        for (const word of denied[verb]) accepted[verb].delete(word);
      }
      targets.set(piece.id, accepted);
      selected.set(piece.id, applicable);
    }
    const has = (p, word) => targets.get(p.id).is.has(word);
    return {laws, at, targets, selected, has, layer: p => Number(has(p, 'float'))};
  }

  function moveOne(board, grid, view, id, dir, policy, moved) {
    const [dr, dc] = moves[dir];
    const tentative = new Map(board);
    const touched = new Set();
    function walk(piece, depth) {
      const row = piece.row + dr, col = piece.col + dc;
      if (grid[row]?.[col] !== '.') return false;
      const occupants = [...tentative.values()].filter(p => p.row === row && p.col === col).sort(byId);
      const displaced = [];
      for (const other of occupants) {
        if (view.has(piece, 'open') && view.has(other, 'shut') && (depth < 2 || policy.gate_chain)) continue;
        const push = view.has(other, 'push');
        if (view.has(other, 'stop') && !push) return false;
        if (view.has(piece, 'swap') && view.layer(piece) === view.layer(other)) displaced.push(other);
        else if (push && !walk(other, depth + 1)) return false;
      }
      tentative.set(piece.id, {...piece, row, col, dir});
      touched.add(piece.id);
      for (const other of displaced) {
        tentative.set(other.id, {...other, row: piece.row, col: piece.col});
        touched.add(other.id);
      }
      return true;
    }
    if (!walk(board.get(id), 0)) return;
    for (const id of touched) {
      board.set(id, tentative.get(id));
      moved.add(id);
    }
    return true;
  }

  function applyMotion(board, grid, action, policy) {
    const original = [...board.values()];
    const view = ruleView(original);
    if (moves[action]) {
      const [dr, dc] = moves[action];
      const players = original.filter(p => view.has(p, 'you')).sort((a, b) =>
        (b.row - a.row) * dr + (b.col - a.col) * dc || byId(a, b));
      const moved = new Set();
      for (const piece of players) {
        if (!moved.has(piece.id)) moveOne(board, grid, view, piece.id, action, policy, moved);
      }
    }
    const moved = new Set();
    for (const piece of original.filter(p => view.has(p, 'move')).sort(byId)) {
      if (moved.has(piece.id)) continue;
      const live = board.get(piece.id);
      if (!moveOne(board, grid, view, live.id, live.dir, policy, moved)) {
        board.set(live.id, {...live, dir: reverse[live.dir]});
        moved.add(live.id);
      }
    }
  }

  function teleport(board, policy) {
    const pieces = [...board.values()];
    const view = ruleView(pieces);
    const pads = pieces.filter(p => !p.isText && view.has(p, 'tele'));
    pads.sort((a, b) => a.row - b.row || a.col - b.col || byId(a, b));
    const moved = new Set();
    const kinds = new Set(pads.map(p => p.kind));
    for (const kind of kinds) {
      const ring = pads.filter(p => p.kind === kind);
      if (ring.length < 2) continue;
      for (let i = 0; i < ring.length; i++) {
        const from = ring[i], to = ring[(i + 1) % ring.length];
        const riders = view.at.get(cellKey(from.row, from.col)).slice().sort(byId);
        for (const rider of riders) {
          if (moved.has(rider.id) || view.has(rider, 'tele') || view.layer(rider) !== view.layer(from)) continue;
          if (rider.isText && policy.stack_swap && view.has(to, 'swap')) {
            const other = view.at.get(cellKey(to.row, to.col)).slice().sort(byId)
              .find(p => p.isText && !moved.has(p.id));
            if (other) {
              board.set(other.id, {...other, row: from.row, col: from.col});
              moved.add(other.id);
            }
          }
          board.set(rider.id, {...rider, row: to.row, col: to.col});
          moved.add(rider.id);
        }
      }
    }
  }

  function produce(board, policy, create, eligible = null) {
    const pieces = [...board.values()].sort(byId);
    const view = ruleView(pieces);
    const sources = pieces.filter(p => !eligible || eligible.has(p.id));
    for (const piece of sources.filter(p => !p.isText)) {
      const laws = view.selected.get(piece.id).filter(law => law.verb === 'is' && nouns.includes(law.target));
      const identities = laws.filter(law => law.target === piece.kind && !law.negated);
      const disputed = policy.conditional_not && identities.every(law => !law.cond) &&
        laws.some(law => law.cond && (law.negated || law.subject.startsWith('not ')));
      if (identities.length && !disputed) continue;
      const destinations = [...view.targets.get(piece.id).is].filter(word => nouns.includes(word) && word !== piece.kind).sort();
      if (!destinations.length) continue;
      board.set(piece.id, {...piece, kind: destinations[0]});
      for (const kind of destinations.slice(1)) create(piece, kind);
    }
    for (const piece of sources) {
      for (const kind of [...view.targets.get(piece.id).make].sort()) {
        if (![...board.values()].some(p => !p.isText && p.kind === kind && p.row === piece.row && p.col === piece.col)) {
          create(piece, kind);
        }
      }
    }
  }

  function consume(board, policy, create) {
    const {at, targets, layer, has} = ruleView([...board.values()]);
    const victims = new Set();
    for (const group of at.values()) {
      for (const a of group) {
        for (const b of group) {
          if (a.id === b.id) continue;
          const shared = layer(a) === layer(b);
          if (shared && has(a, 'sink')) { victims.add(a.id); victims.add(b.id); }
          if (shared && has(a, 'defeat') && has(b, 'you')) victims.add(b.id);
          if ((shared || policy.heat_cross) && has(a, 'hot') && has(b, 'melt')) victims.add(b.id);
          if (shared && has(a, 'open') && has(b, 'shut')) { victims.add(a.id); victims.add(b.id); }
        }
      }
    }
    const dead = [...victims].sort().map(id => board.get(id));
    for (const piece of dead) board.delete(piece.id);
    for (const piece of dead) {
      for (const kind of [...targets.get(piece.id).has].sort()) create(piece, kind);
    }
  }

  function canonical(value) {
    if (Array.isArray(value)) return value.map(canonical);
    if (value && typeof value === 'object') {
      return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
    }
    return value;
  }

  async function hash(state) {
    const {levelId, phase, ruleset, stepCount, undoDepth} = state;
    const value = {levelId, phase, ruleset, stepCount, undoDepth, entities: state.entities.slice().sort(byId)};
    const bytes = new TextEncoder().encode(JSON.stringify(canonical(value)));
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
      byte => byte.toString(16).padStart(2, '0')).join('');
  }

  class Engine {
    load(raw) {
      const level = validate(raw);
      this.level = level;
      this.current = {pieces: clone(level.entities), phase: 'playing', next: 0};
      this.history = [];
    }

    get() {
      const {pieces, phase} = this.current, {id, ruleset} = this.level;
      const view = ruleView(pieces);
      return {levelId: id, phase, ruleset, rows: 9, cols: 11, stepCount: this.history.length,
        undoDepth: this.history.length, entities: pieces.slice().sort(byId).map(p => ({...p, z: view.layer(p)})),
        activeRules: clone(view.laws)};
    }

    input(action) {
      if (action === 'restart') { this.load(this.level); return; }
      if (action === 'undo') {
        const previous = this.history.pop();
        if (previous) this.current = previous;
        return;
      }
      if (action !== 'wait' && !Object.hasOwn(moves, action)) throw new Error('Unknown input');
      if (this.current.phase !== 'playing') return;
      const policy = this.level.ruleset === 'classic' ? classic : {...classic, ...options.season};
      const board = new Map(this.current.pieces.map(p => [p.id, p]));
      let next = this.current.next;
      const create = (p, kind) => {
        if (board.size >= maxPieces) return;
        while (board.has('spawn-' + next)) next++;
        const id = 'spawn-' + next++;
        board.set(id, {...p, kind, id, isText: false});
      };
      applyMotion(board, this.level.grid, action, policy);
      teleport(board, policy);
      if (policy.hazards_first) {
        const eligible = new Set(board.keys());
        consume(board, policy, create);
        produce(board, policy, create, eligible);
      }
      else { produce(board, policy, create); consume(board, policy, create); }
      const pieces = [...board.values()].sort(byId);
      const view = ruleView(pieces);
      const players = pieces.filter(p => view.has(p, 'you'));
      const won = players.some(p => view.at.get(cellKey(p.row, p.col)).some(other =>
        view.has(other, 'win') && view.layer(p) === view.layer(other)));
      this.history.push(this.current);
      this.current = {pieces, next, phase: won ? 'won' : players.length ? 'playing' : 'stalled'};
    }

    save() {
      return clone({version: 1, level: this.level, current: this.current, history: this.history});
    }

    restore(raw) {
      const data = typeof raw === 'string' ? JSON.parse(raw) : clone(raw);
      if (!data || data.version !== 1 || !Array.isArray(data.history)) {
        throw new Error('Unsupported saved match');
      }
      const level = validate(data.level);
      const clean = board => {
        if (!board || !Array.isArray(board.pieces) || board.pieces.length > maxPieces ||
            !['playing', 'won', 'stalled'].includes(board.phase) ||
            !Number.isSafeInteger(board.next) || board.next < 0 ||
            board.pieces.some(piece => !validPiece(piece, level.grid)) ||
            new Set(board.pieces.map(piece => piece.id)).size !== board.pieces.length) {
          throw new Error('Damaged saved match');
        }
        return {phase: board.phase, next: board.next,
          pieces: board.pieces.map(({id, kind, isText, row, col, dir = 'right'}) => ({id, kind, isText, row, col, dir}))};
      };
      const current = clean(data.current);
      const history = data.history.map(clean);
      this.level = level;
      this.current = current;
      this.history = history;
    }
  }

  window.RuleShift = {Engine, nouns, words, validate, hash, clone, moves};
})();
