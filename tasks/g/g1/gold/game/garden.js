// One simulation for the desk, local play and the field guide's challenge layouts.
(function (root) {
  'use strict';
  const clone = structuredClone;
  const isCap = (t) => t === 'mooncap' || t === 'sporecap';
  const finite = (n, min = 0, max = Number.MAX_SAFE_INTEGER) =>
    Number.isFinite(n) && n >= min && n <= max;
  const int = (n, min, max) => Number.isSafeInteger(n) && finite(n, min, max);
  const water = (stage, row) => stage === 'pool' && (row === 2 || row === 3);
  const object = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
  const same = (a, b) =>
    a === b ||
    (object(a) &&
      object(b) &&
      Object.keys(a).length === Object.keys(b).length &&
      Object.keys(a).every((k) => Object.hasOwn(b, k) && same(a[k], b[k])));
  const requireThat = (ok) => {
    if (!ok) throw new Error('Invalid garden record');
  };

  function create(config, sound = () => {}, muted = false) {
    const classic = { plants: config.plants, zombies: config.zombies };
    const season = clone(classic);
    if (config.target) Object.assign(season.plants[config.target], config.amendment);
    const book = (rules) => (rules === 'classic' ? classic : season);
    let s,
      seed = 17217,
      serial = 0,
      residue = 0,
      events = [],
      focus = null;
    function rng() {
      seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    function emit(kind, row, col, extra = {}) {
      events.push({ kind, row, col, time: s.elapsed, ...extra });
      if (!s.muted) sound(kind);
    }
    function plant(p) {
      const spec = s.rules.plants[p.type];
      return {
        id: 'p' + ++serial,
        health: spec.health,
        age: 0,
        asleep: isCap(p.type) && s.stage !== 'night',
        ...p,
      };
    }
    function enemy(z) {
      const spec = s.rules.zombies[z.type];
      return {
        id: 'z' + ++serial,
        health: spec.health,
        armor: spec.armor,
        attack: 0,
        diving: !!spec.dives,
        slowed: 0,
        vaulted: false,
        ...z,
      };
    }
    function reset(stage, ruleset) {
      requireThat(config.stages.includes(stage) && ['classic', 'season'].includes(ruleset));
      const rows = stage === 'pool' ? 6 : 5;
      serial = 0;
      residue = 0;
      focus = null;
      events = [];
      s = {
        stage,
        ruleset,
        phase: 'playing',
        rows,
        cols: 9,
        elapsed: 0,
        wave: 1,
        waveCount: config.times[stage].length,
        speed: 1,
        sun: 240,
        selected: null,
        muted: s?.muted ?? muted,
        plants: [],
        zombies: [],
        sunDrops: [],
        cooldowns: {},
        mowers: Array(rows).fill(true),
        rules: book(ruleset),
        unlocked: [],
        defeated: 0,
        gravestones:
          stage === 'night'
            ? [
                { row: 0, col: 5 },
                { row: 2, col: 6 },
                { row: 4, col: 4 },
              ]
            : [],
      };
    }
    function unlock() {
      if (s.stage === 'endless')
        s.unlocked = ['twinpod', 'burstpod'].slice(0, s.wave >= 6 ? 2 : s.wave >= 3 ? 1 : 0);
    }
    function wave() {
      const { stage, wave: w } = s;
      unlock();
      const send = (type, row, x = 8.72) => {
        if (!Object.hasOwn(s.rules.zombies, type)) type = 'shambler';
        s.zombies.push(enemy({ type, row, x }));
      };
      if (w === 1) {
        send('shambler', 0);
        if (stage !== 'night') send('shambler', 1, 9.6);
      } else if (w === 2) {
        send('scrapguard', 1);
        send('shambler', 0, 9.1);
        if (stage !== 'night') send('shambler', stage === 'pool' ? 4 : 2, 9.8);
      } else if (w === 3) {
        send('ironback', stage === 'pool' ? 4 : 2);
        send('vaulter', stage === 'pool' ? 5 : 3);
        send('scrapguard', 0, 9.4);
        send('shambler', 1, 9.8);
        if (stage === 'pool') {
          send('diver', 2);
          send('reedjumper', 3, 9.4);
        } else send('shambler', 4);
      } else {
        for (let i = 0; i < Math.min(5, w - 1); i++) {
          const row = (i + w) % 5;
          send(['shambler', 'scrapguard', 'vaulter', 'ironback'][(i + w) % 4], row, 8.65 + rng() * 0.7);
          if (w > 7 && i < w - 7) send('scrapguard', row, 10.4 + rng());
        }
      }
      if (w > 1) emit('wave', 0, 0);
    }
    function start(stage = s.stage, ruleset = s.ruleset) {
      reset(stage, ruleset);
      wave();
    }
    function scenario(data) {
      const d = clone(data);
      reset(d.stage ?? 'day', d.ruleset ?? s.ruleset);
      for (const key of [
        'sun',
        'elapsed',
        'wave',
        'speed',
        'mowers',
        'cooldowns',
        'sunDrops',
        'gravestones',
      ])
        if (Object.hasOwn(d, key)) s[key] = d[key];
      for (const units of [d.plants || [], d.zombies || [], s.sunDrops]) {
        for (const item of units) {
          const id = /^[pzs]([0-9]+)$/.exec(item.id);
          if (id && int(Number(id[1]), 0, Number.MAX_SAFE_INTEGER - 1000000))
            serial = Math.max(serial, Number(id[1]));
        }
      }
      s.plants = (d.plants || []).map(plant);
      s.zombies = (d.zombies || []).map(enemy);
      unlock();
    }
    function eligible(type, r, c) {
      if (s.phase !== 'playing' || !int(r, 0, s.rows - 1) || !int(c, 0, 8)) return false;
      const stack = s.plants.filter((p) => p.row === r && p.col === c);
      const top = stack.find((p) => p.type !== 'floatleaf');
      if (type === 'shovel') return !!stack.length;
      const spec = s.rules.plants[type];
      if (!spec || s.sun < spec.cost || s.cooldowns[type] || ['twinpod', 'burstpod'].includes(type))
        return false;
      if (type === 'wakebud') return !!top?.asleep;
      if (top) return false;
      if (type === 'floatleaf') return water(s.stage, r) && !stack.length;
      if (water(s.stage, r) && !stack.length) return false;
      const grave = s.gravestones.some((g) => g.row === r && g.col === c);
      return (type === 'gravevine') === grave;
    }
    function pay(t, r, c) {
      const card = s.rules.plants[t];
      s.sun -= card.cost;
      s.cooldowns[t] = card.cooldown;
      emit('plant', r, c);
      s.selected = null;
    }
    function place(row, col) {
      if (s.phase !== 'playing') return false;
      const type = s.selected;
      const stack = s.plants.filter((p) => p.row === row && p.col === col);
      const top = stack.find((p) => p.type !== 'floatleaf') || stack[0];
      focus = top?.id ?? null;
      if (!eligible(type, row, col)) return false;
      if (type === 'shovel') {
        s.plants = s.plants.filter((p) => p !== top);
        s.selected = null;
        focus = null;
        emit('dig', row, col);
        return true;
      }
      if (type === 'wakebud') top.asleep = false;
      else {
        const p = plant({ type, row, col });
        s.plants.push(p);
        focus = p.id;
      }
      pay(type, row, col);
      return true;
    }
    function upgrade(type) {
      const i = s.plants.findIndex((p) => p.id === focus && p.type === 'seedcaster');
      if (
        i < 0 ||
        s.phase !== 'playing' ||
        !s.unlocked.includes(type) ||
        s.cooldowns[type] ||
        s.sun < s.rules.plants[type].cost
      )
        return false;
      const { row, col } = s.plants[i];
      s.plants[i] = plant({ type, row, col });
      focus = s.plants[i].id;
      pay(type, row, col);
      return true;
    }
    function drop(row, col, value, source) {
      let id;
      do {
        id = 's' + ++serial;
      } while (s.sunDrops.some((d) => d.id === id));
      s.sunDrops.push({ id, row, col, value, source });
    }
    function collect(id) {
      const i = s.sunDrops.findIndex((d) => d.id === id);
      if (s.phase !== 'playing' || i < 0) return false;
      const [d] = s.sunDrops.splice(i, 1);
      s.sun += d.value;
      emit('collect', d.row, d.col, { value: d.value });
      return true;
    }
    function damage(z, amount) {
      const absorbed = Math.min(z.armor, amount);
      z.armor -= absorbed;
      z.health -= amount - absorbed;
      if (z.health <= 0) {
        s.defeated = (s.defeated || 0) + 1;
        emit('poof', z.row, z.x);
      }
    }
    function grow(p) {
      p.age += 10;
      if (p.asleep) return;
      const { type, row, col } = p,
        spec = s.rules.plants[type];
      if (type === 'gravevine' && p.age >= 2000) {
        s.gravestones = s.gravestones.filter((g) => g.row !== row || g.col !== col);
        p.health = 0;
        emit('dig', row, col);
      } else if (
        (type === 'rootmine' &&
          p.age >= spec.arm &&
          s.zombies.some((z) => z.health > 0 && z.row === row && Math.abs(z.x - col) <= 0.5)) ||
        (type === 'emberbud' && p.age >= spec.delay)
      ) {
        const reach = type === 'rootmine' ? 0 : 1;
        for (const z of s.zombies)
          if (z.health > 0 && Math.abs(z.row - row) <= reach && Math.abs(z.x - col) <= spec.radius)
            damage(z, spec.damage);
        p.health = 0;
        emit('burst', row, col);
      } else if (spec.interval && p.age % spec.interval < 10) {
        if (spec.sun) {
          drop(row, col, p.age >= spec.mature ? spec.mature_sun : spec.sun, 'plant');
          return;
        }
        let nearest;
        for (const z of s.zombies)
          if (
            z.row === row &&
            z.health > 0 &&
            !z.diving &&
            z.x >= col &&
            z.x - col <= (spec.range ?? Infinity) &&
            (!nearest || z.x < nearest.x)
          )
            nearest = z;
        if (nearest) {
          damage(nearest, spec.damage);
          if (spec.slow) nearest.slowed = spec.duration;
          emit('shot', row, col, { end: nearest.x, type });
        }
      }
    }
    function march(z) {
      const spec = s.rules.zombies[z.type];
      const step = spec.speed * 0.01 * (z.slowed > 0 ? 1 - s.rules.plants.frostvine.slow : 1);
      z.slowed = Math.max(0, z.slowed - 10);
      let blocker;
      for (const p of s.plants)
        if (
          p.row === z.row &&
          p.health > 0 &&
          p.col <= z.x + 0.001 &&
          z.x - step <= p.col + 0.2 &&
          (!blocker || p.col > blocker.col || blocker.type === 'floatleaf')
        )
          blocker = p;
      z.diving = !!spec.dives && !blocker;
      if (!blocker) {
        z.attack = 0;
        z.x -= step;
      } else if (spec.vault && !z.vaulted && blocker.type !== 'ironbark') {
        z.x = blocker.col - 1;
        z.vaulted = true;
        z.attack = 0;
        emit('vault', z.row, z.x, { id: z.id });
      } else {
        z.x = Math.max(blocker.col, z.x - step);
        z.attack += 10;
        if (z.attack >= spec.interval) {
          z.attack -= spec.interval;
          blocker.health -= spec.damage;
          emit('bite', z.row, z.x);
        }
      }
      if (z.x < 0) {
        if (!s.mowers[z.row]) {
          s.phase = 'lost';
          return;
        }
        s.mowers[z.row] = false;
        for (const other of s.zombies)
          if (other.row === z.row && other.health > 0) {
            other.health = 0;
            s.defeated = (s.defeated || 0) + 1;
          }
        emit('sweep', z.row, 0);
      }
    }
    function tick() {
      s.elapsed += 10;
      if (s.stage !== 'night' && s.elapsed % 7000 < 10)
        drop(Math.floor(rng() * s.rows), Math.floor(rng() * 9), 20, 'sky');
      if (s.wave > 0 && s.elapsed >= config.times[s.stage][s.wave]) {
        s.wave++;
        wave();
      }
      for (const t in s.cooldowns) s.cooldowns[t] = Math.max(0, s.cooldowns[t] - 10);
      for (const p of s.plants) grow(p);
      for (const z of s.zombies)
        if (z.health > 0) {
          march(z);
          if (s.phase === 'lost') break;
        }
      if (s.zombies.some((z) => z.health <= 0)) s.zombies = s.zombies.filter((z) => z.health > 0);
      if (s.plants.some((p) => p.health <= 0)) s.plants = s.plants.filter((p) => p.health > 0);
      if (s.phase === 'playing' && s.wave === s.waveCount && !s.zombies.length) s.phase = 'won';
      if (s.phase !== 'playing') emit(s.phase, 0, 0);
      while (events.length && s.elapsed - events[0].time > 900) events.shift();
    }
    function advance(ms) {
      requireThat(finite(ms, 0, 3600000));
      if (s.phase !== 'playing') return;
      const budget = residue + ms * s.speed;
      residue = budget % 10;
      for (let i = 10; i <= budget && s.phase === 'playing'; i += 10) tick();
      if (s.phase !== 'playing') residue = 0;
    }
    function valid(t) {
      requireThat(
        object(t) && config.stages.includes(t.stage) && ['classic', 'season'].includes(t.ruleset)
      );
      const expected = book(t.ruleset);
      requireThat(
        object(t.rules?.plants) &&
          object(t.rules.zombies) &&
          ['seedcaster', 'sunbloom'].every((k) => Object.hasOwn(t.rules.plants, k)) &&
          Object.hasOwn(t.rules.zombies, 'shambler')
      );
      requireThat(t.defeated === undefined || int(t.defeated, 0));
      requireThat(
        object(t.rules) &&
          ['plants', 'zombies'].every((group) => {
            const list = t.rules[group];
            return (
              object(list) &&
              Object.keys(list).length > 0 &&
              Object.entries(list).every(
                ([key, value]) =>
                  Object.hasOwn(expected[group], key) && same(value, expected[group][key])
              )
            );
          })
      );
      requireThat(
        ['playing', 'won', 'lost', 'paused', 'menu'].includes(t.phase) &&
          t.cols === 9 &&
          t.rows === (t.stage === 'pool' ? 6 : 5) &&
          t.waveCount === config.times[t.stage].length &&
          int(t.wave, 0, t.waveCount) &&
          int(t.sun, 0) &&
          finite(t.elapsed) &&
          [1, 3].includes(t.speed) &&
          typeof t.muted === 'boolean'
      );
      const lane = (p) => object(p) && int(p.row, 0, t.rows - 1),
        tile = (p) => lane(p) && int(p.col, 0, 8);
      const all = (k, test) => Array.isArray(t[k]) && t[k].every(test);
      const unit = (u, tab) =>
        typeof u.id === 'string' &&
        u.id.length > 0 &&
        typeof u.type === 'string' &&
        Object.hasOwn(t.rules[tab], u.type) &&
        finite(u.health);
      requireThat(
        all(
          'plants',
          (p) => tile(p) && unit(p, 'plants') && finite(p.age) && typeof p.asleep === 'boolean'
        ) &&
          all(
            'zombies',
            (z) =>
              lane(z) &&
              unit(z, 'zombies') &&
              Number.isFinite(z.x) &&
              [z.armor, z.attack, z.slowed].every((n) => finite(n)) &&
              typeof z.diving === 'boolean' &&
              typeof z.vaulted === 'boolean'
          ) &&
          all(
            'sunDrops',
            (d) =>
              tile(d) &&
              int(d.value, 1) &&
              typeof d.id === 'string' &&
              d.id.length > 0 &&
              ['sky', 'plant'].includes(d.source)
          ) &&
          all('gravestones', tile) &&
          all('mowers', (b) => typeof b === 'boolean') &&
          t.mowers.length === t.rows &&
          all(
            'unlocked',
            (n) => ['twinpod', 'burstpod'].includes(n) && Object.hasOwn(t.rules.plants, n)
          ) &&
          object(t.cooldowns) &&
          Object.entries(t.cooldowns).every(([n, v]) => Object.hasOwn(t.rules.plants, n) && finite(v)) &&
          (t.selected === null ||
            t.selected === 'shovel' ||
            (typeof t.selected === 'string' && Object.hasOwn(t.rules.plants, t.selected)))
      );
      const coords = (p) => p.row * 9 + p.col;
      const graves = new Set(t.gravestones.map(coords));
      const pads = new Set(t.plants.filter((p) => p.type === 'floatleaf').map(coords));
      const crops = new Set();
      requireThat(graves.size === t.gravestones.length);
      requireThat(pads.size === t.plants.filter((p) => p.type === 'floatleaf').length);
      for (const p of t.plants) {
        const key = coords(p);
        if (p.type === 'floatleaf') requireThat(water(t.stage, p.row));
        else {
          requireThat(!crops.has(key) && (p.type === 'gravevine') === graves.has(key));
          requireThat(!water(t.stage, p.row) || pads.has(key));
          crops.add(key);
        }
      }
      const unlocked =
        t.stage !== 'endless'
          ? []
          : ['twinpod', 'burstpod'].slice(0, t.wave >= 6 ? 2 : t.wave >= 3 ? 1 : 0);
      requireThat(
        unlocked.length === t.unlocked.length && unlocked.every((name, i) => t.unlocked[i] === name)
      );
      for (const group of [t.plants, t.zombies, t.sunDrops])
        requireThat(new Set(group.map((a) => a.id)).size === group.length);
    }
    function save() {
      return clone({ version: 1, seed, serial, residue, focus, state: s });
    }
    function restore(data) {
      const d = typeof data === 'string' ? JSON.parse(data) : clone(data);
      requireThat(
        d?.version === 1 &&
          int(d.seed, 0, 0xffffffff) &&
          int(d.serial, 0, Number.MAX_SAFE_INTEGER - 1000000) &&
          finite(d.residue ?? 0, 0, 10) &&
          (d.residue ?? 0) < 10
      );
      requireThat(d.focus == null || typeof d.focus === 'string');
      valid(d.state);
      // A stale serial must never alias a live generated ID on the next tick.
      for (const group of [d.state.plants, d.state.zombies, d.state.sunDrops])
        for (const item of group) {
          const match = /^[pzs]([0-9]+)$/.exec(item.id);
          if (match) requireThat(Number(match[1]) <= d.serial);
        }
      s = d.state;
      serial = d.serial;
      seed = d.seed;
      residue = d.residue ?? 0;
      focus = d.focus ?? null;
      events = [];
    }
    reset('day', config.initial);
    s.phase = 'menu';
    return {
      start,
      scenario,
      place,
      eligible,
      upgrade,
      collect,
      advance,
      save,
      restore,
      get state() {
        return s;
      },
      get events() {
        return events;
      },
      get focus() {
        return focus;
      },
      seed(n) {
        seed = n >>> 0;
      },
      select(t) {
        if (s.phase === 'playing') {
          s.selected = t;
          focus = null;
        }
      },
      pause() {
        if (s.phase === 'paused') s.phase = 'playing';
        else if (s.phase === 'playing') s.phase = 'paused';
      },
      toggleSpeed() {
        s.speed = s.speed === 1 ? 3 : 1;
      },
      mute() {
        s.muted = !s.muted;
      },
    };
  }
  root.createGarden = create;
})(globalThis);
