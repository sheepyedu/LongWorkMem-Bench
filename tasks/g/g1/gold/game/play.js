(function () {
  'use strict';
  const $ = (q) => document.querySelector(q),
    cmd = (name) => $('[data-command="' + name + '"]');
  const cfg = window.GARDEN;
  const title = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const stages = { day: 'Day Lawn', night: 'Night Lawn', pool: 'Lily Pool', endless: 'Endless' };
  const notes = {
    sunbloom: 'Harvest 20 sun every 8s. Plant early and collect the golden orbs.',
    seedcaster: 'Fires a seed every second at the closest exposed foe ahead.',
    barkshield: 'A sturdy barrier. Give your shooters time to work.',
    frostvine: 'Chills a target for 4s. A fresh hit renews the slow.',
    rootmine: 'Arms underground and bursts when a foe comes close.',
    emberbud: 'Flares after 1.1s, striking the surrounding nine tiles.',
    sporecap: 'Free short-range spores. Sleeps in daylight.',
    mooncap: 'Grows from 10 to 25 sun per harvest after two minutes.',
    gravevine: 'Plant on a gravestone to reclaim its tile in two seconds.',
    wakebud: 'Wake a sleeping mushroom by planting on it.',
    floatleaf: 'Place in a water lane to support a land plant.',
    ironbark: 'A towering barrier that even jumpers cannot clear.',
    twinpod: 'Upgrade a Seedcaster for a double-strength volley.',
    burstpod: 'Upgrade a Seedcaster for a rapid, powerful volley.',
    shambler: 'A hungry garden hand. Stop it before it reaches the west gate.',
    scrapguard: 'A salvaged helmet takes the first 90 points of damage.',
    ironback: 'Heavy plating absorbs 180 damage before the pilot is exposed.',
    vaulter: 'Hops one ordinary plant. Put a second blocker behind it.',
    diver: 'Dodges straight shots while submerged. A blocker forces it up.',
    reedjumper: 'Vaults one blocker in the water. Ironbark stops it cold.',
  };
  const icons = {
    day: '<circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M1 12h2M21 12h2M4 4l2 2M18 18l2 2M4 20l2-2M18 6l2-2"/>',
    night: '<path d="M18 16a10 10 0 0 1-11-13A10 10 0 1 0 21 15Z"/><path d="M16 3v6M13 6h6"/>',
    pool: '<path d="M2 7q3 3 6 0t6 0 7 0M2 12q3 3 6 0t6 0 7 0M2 17q3 3 6 0t6 0 7 0"/>',
    endless: '<path d="M12 12C-2-7-2 31 12 12S26 31 12 12"/>',
    shovel: '<path d="M15 6L19 2L23 6L19 10L15 6ZM17 8L10 15M7 11L14 18Q9 23 2 22Q2 15 7 11Z"/>',
    pause: '<path stroke-width="4" d="M8 5V19M16 5V19"/>',
    start: '<path fill="currentColor" d="M6 3L20 12L6 21Z"/>',
    mute: '<path d="M3 9H7L13 4V20L7 15H3ZM17 8q4 4 0 8M20 5q6 7 0 14"/>',
    quiet: '<path d="M3 9H7L13 4V20L7 15H3ZM17 9l5 6M22 9l-5 6"/>',
    restart: '<path d="M4 10A8.5 8.5 0 1 1 5 17M4 4V10H10"/>',
    journal: '<path d="M12 6Q7 2 2 4V19Q7 17 12 21Q17 17 22 19V4Q17 2 12 6V21"/>',
  };
  const icon = (n) =>
    '<svg viewBox="0 0 24 24" aria-hidden="true" stroke="currentColor" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
    icons[n] +
    '</svg>';
  const tones = {
    plant: [380, 560],
    bite: [110, 68],
    shot: [410, 178],
    collect: [710, 1090],
    burst: [150, 38],
    dig: [280, 110],
    wave: [300, 490],
    sweep: [120, 530],
    won: [525, 1050],
    lost: [280, 80],
    vault: [250, 610],
  };
  let audio,
    lastTone = 0,
    manual = false,
    lastFrame = performance.now(),
    modal = false,
    challenge = '',
    notice = '',
    until = 0;
  function sound(kind) {
    if (!audio || !tones[kind] || audio.state !== 'running') return;
    const t = audio.currentTime;
    if (t - lastTone < 0.035) return;
    lastTone = t;
    const [a, b] = tones[kind],
      length = kind === 'shot' ? 0.1 : kind === 'burst' ? 0.4 : 0.21;
    const osc = audio.createOscillator(),
      vol = audio.createGain();
    osc.type = ['bite', 'dig', 'burst'].includes(kind) ? 'sawtooth' : 'sine';
    osc.frequency.setValueAtTime(a, t);
    osc.frequency.exponentialRampToValueAtTime(b, t + length);
    vol.gain.setValueAtTime(0.001, t);
    vol.gain.exponentialRampToValueAtTime(0.044, t + 0.01);
    vol.gain.exponentialRampToValueAtTime(0.001, t + length);
    osc.connect(vol).connect(audio.destination);
    osc.start(t);
    osc.stop(t + length + 0.02);
  }
  function remember(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
      return true;
    } catch {
      return null;
    }
  }
  const game = createGarden(cfg, sound, remember('brass-muted') === '1');
  function node(tag, parent, cls = '') {
    const n = document.createElement(tag);
    n.className = cls;
    parent.append(n);
    return n;
  }
  function picture(type, parent, canvas) {
    const sheet = sprite(type),
      to = canvas || node('canvas', parent);
    if (!canvas) to.width = to.height = sheet.width;
    to.getContext('2d').drawImage(sheet, 0, 0, to.width, to.height);
    return to;
  }
  function label(button, text) {
    button.setAttribute('aria-label', text);
    button.title = text;
  }
  function pressed(b, on) {
    if (b.getAttribute('aria-pressed') !== String(on)) b.setAttribute('aria-pressed', String(on));
  }
  function say(text) {
    notice = text;
    until = performance.now() + 2100;
  }
  const tiles = $('#tiles'),
    actors = $('#actors'),
    lights = $('#lights'),
    lawn = $('#lawn'),
    deck = $('#deck');
  const fx = $('#fx'),
    book = $('#book'),
    banner = $('#banner'),
    ghost = $('#ghost');
  const figures = new Map(),
    orbs = new Map(),
    cards = new Map();
  const keys = ['sunbloom', 'seedcaster', 'barkshield', 'frostvine', 'rootmine', 'emberbud'];
  let hover = null,
    ground = '',
    deckKey = '',
    previousWave = '',
    message = '';
  function buildCards(s) {
    const available = Object.keys(s.rules.plants).filter((t) =>
      s.stage === 'endless'
        ? keys.includes(t) || ['twinpod', 'burstpod'].includes(t)
        : !['twinpod', 'burstpod'].includes(t)
    );
    const signature = JSON.stringify([available, s.ruleset]);
    if (deckKey === signature) return;
    deckKey = signature;
    deck.replaceChildren();
    cards.clear();
    available.forEach((t, i) => {
      const card = node('button', deck, 'card'),
        upgrade = ['twinpod', 'burstpod'].includes(t);
      label(card, title(t) + ' · ' + notes[t]);
      card.dataset[upgrade ? 'upgrade' : 'plant'] = t;
      picture(t, card).className = 'pic';
      node('b', card).textContent = title(t);
      const cost = node('span', card, 'cost');
      picture('sun', cost);
      cost.append(s.rules.plants[t].cost);
      if (i < 6) node('sup', card).textContent = i + 1;
      const timer = node('em', card);
      cards.set(t, { card, timer, upgrade });
    });
  }
  function terrain(s) {
    const key = [innerWidth, innerHeight, s.stage, s.rows].join();
    if (key === ground) return;
    ground = key;
    tiles.replaceChildren();
    hover = null;
    lawn.style.setProperty('--rows', s.rows);
    for (let row = 0; row < s.rows; row++)
      for (let col = 0; col < 9; col++) {
        const b = node('button', tiles);
        b.dataset.row = row;
        b.dataset.col = col;
        b.setAttribute('aria-label', 'Lane ' + (row + 1) + ', plot ' + (col + 1));
        if (s.stage === 'pool' && [2, 3].includes(row)) b.dataset.water = '';
      }
    const box = lawn.getBoundingClientRect();
    paintScene($('#grove'), s.stage, box, s.rows);
    fx.width = box.width * 1.12;
    fx.height = box.height * 1.12;
  }
  function preview() {
    const s = game.state,
      t = s.selected;
    ghost.hidden = true;
    if (!hover || !t || t === 'shovel' || s.phase !== 'playing') return;
    const { row, col } = hover;
    if (ghost.dataset.kind !== t) {
      ghost.replaceChildren();
      picture(t, ghost);
      ghost.dataset.kind = t;
    }
    ghost.hidden = false;
    ghost.classList.toggle('bad', !game.eligible(t, row, col));
    ghost.style.left = (col * 100) / 9 + '%';
    ghost.style.top = (row * 100) / s.rows + '%';
  }
  function locate(n, x, y, rows) {
    n.style.left = ((x + 0.5) * 100) / 9 + '%';
    n.style.top = ((y + 0.5) * 100) / rows + '%';
  }
  function renderUnits(s) {
    const keep = new Set(),
      motion = game.events;
    function put(id, type, row, x, kind, data, extra = '') {
      keep.add(id);
      let a = figures.get(id);
      if (!a || a.type !== type) {
        a?.el.remove();
        const el = node('div', actors),
          img = picture(type, el);
        const hp = node('div', el, 'hp'),
          bar = node('i', hp),
          tag = node('b', el);
        if (data) {
          el.dataset[kind === 'foe' ? 'liveZombie' : 'livePlant'] = data.id;
          el.setAttribute('aria-label', title(type));
          el.setAttribute('role', 'img');
        }
        a = { el, img, hp, bar, tag, type };
        figures.set(id, a);
      }
      const { el, img, hp, bar, tag } = a;
      const z = kind === 'foe',
        frost = data?.slowed > 0;
      el.className =
        'actor ' + kind + ' ' + extra + (frost ? ' cold' : '') + (data?.diving ? ' dive' : '');
      el.style.zIndex = 5 * row + (z ? 4 : kind === 'pad' ? 1 : 2);
      locate(el, x, row, s.rows);
      const bob = Math.sin(0.005 * s.elapsed + x * 5 + row * 8);
      let transform = '';
      if (z) {
        const jump = motion.find((m) => m.kind === 'vault' && m.id === data.id),
          t = jump ? (s.elapsed - jump.time) / 440 : 1;
        transform =
          'translate(' +
          Math.max(0, 1 - t) * 90 +
          '%,' +
          (-Math.max(0, Math.sin(Math.min(t, 1) * Math.PI)) * 39 - Math.abs(bob) * 3) +
          '%) rotate(' +
          bob * 3 +
          'deg)';
      } else if (data && kind !== 'pad')
        transform = (extra ? 'translateY(-10%) ' : '') + 'rotate(' + bob * 2.4 + 'deg)';
      img.style.transform = data?.diving ? '' : transform;
      tag.textContent = data?.asleep
        ? 'z Z'
        : frost
          ? '❄'
          : type === 'rootmine'
            ? data.age >= s.rules.plants.rootmine.arm
              ? '!'
              : Math.ceil((s.rules.plants.rootmine.arm - data.age) / 1000) + 's'
            : '';
      hp.hidden = true;
      if (data) {
        const rule = s.rules[z ? 'zombies' : 'plants'][type],
          armor = data.armor > 0;
        const fraction = armor ? data.armor / rule.armor : data.health / rule.health;
        hp.hidden = !armor && fraction >= 1;
        hp.classList.toggle('armor', armor);
        bar.style.width = Math.min(100, fraction * 100) + '%';
      }
    }
    for (let i = 0; i < s.rows; i++) if (s.mowers[i]) put('machine' + i, 'mower', i, -1.04, 'machine');
    for (const p of s.gravestones) put('g' + p.row + '-' + p.col, 'stone', p.row, p.col, 'grave');
    for (const p of s.plants) {
      const pad = p.type === 'floatleaf',
        floating = !pad && s.stage === 'pool' && [2, 3].includes(p.row);
      put('p' + p.id, p.type, p.row, p.col, pad ? 'pad' : 'crop', p, floating ? 'paired' : '');
    }
    for (const z of s.zombies) if (z.x <= 9.5) put('z' + z.id, z.type, z.row, z.x, 'foe', z);
    for (const [id, a] of figures)
      if (!keep.has(id)) {
        a.el.remove();
        figures.delete(id);
      }
    const active = new Set(),
      size = 9 * s.rows;
    // Reserve distinct corners, including the wrap from the last cell.
    // Keep a spill queue for dense harvests and reveal the next drop on pickup.
    const occupied = new Set();
    for (const d of s.sunDrops) {
      active.add(d.id);
      let b = orbs.get(d.id);
      if (!b) {
        b = node('button', lights);
        b.dataset.sunId = d.id;
        label(b, 'Collect ' + d.value + ' sun');
        picture('sun', b);
        orbs.set(d.id, b);
      }
      let slot = d.row * 9 + d.col;
      // Reserve corners so drops remain reachable without covering plant targets.
      b.hidden = occupied.size === size;
      if (b.hidden) continue;
      while (occupied.has(slot)) slot = (slot + 1) % size;
      occupied.add(slot);
      locate(b, (slot % 9) + 0.285, Math.floor(slot / 9) - 0.265, s.rows);
    }
    for (const [id, b] of orbs)
      if (!active.has(id)) {
        b.remove();
        orbs.delete(id);
      }
  }
  function effects(s) {
    const c = fx.getContext('2d'),
      w = fx.width / 1.12,
      h = fx.height / 1.12,
      dx = w / 9,
      dy = h / s.rows;
    c.clearRect(0, 0, fx.width, fx.height);
    c.save();
    c.translate(0.06 * w, 0.06 * h);
    function light(x, y, size, color) {
      c.fillStyle = color;
      c.beginPath();
      c.arc(x, y, size, 0, Math.PI * 2);
      c.fill();
    }
    for (const e of game.events) {
      const age = s.elapsed - e.time;
      const x = (e.col + 0.5) * dx,
        y = (e.row + 0.5) * dy;
      if (e.kind === 'shot' && age < 410) {
        const ice = e.type === 'frostvine',
          end = (e.end + 0.4) * dx,
          start = x + 0.24 * dx;
        const t = Math.min(1, age / 300);
        for (let k = 5; k >= 0; k--) {
          const q = Math.max(0, t - k * 0.022),
            px = start + (end - start) * q;
          c.globalAlpha = (6 - k) / 6;
          light(px, y - 8, 7 - k * 0.85, ice ? '#38cdff' : '#3d9131');
          light(px, y - 8, 5 - k * 0.8, ice ? '#acfaff' : '#deff34');
          if (!k) light(px - 1, y - 10, 2, 'white');
        }
      }
      if (['poof', 'plant', 'burst', 'bite', 'dig', 'collect'].includes(e.kind)) {
        const big = e.kind === 'burst',
          t = age / (big ? 810 : 510);
        if (t > 1) continue;
        c.globalAlpha = 1 - t;
        if (e.kind === 'collect') {
          c.fillStyle = '#fff7c0';
          c.font = 'bold 22px sans-serif';
          c.fillText('+' + e.value, x, y - 35 * t);
        } else {
          for (let j = 0; j < 12; j++) {
            const a = 2.4 * j,
              r = (big ? 155 : 41) * t * (0.63 + (j % 5) * 0.12);
            light(
              x + Math.cos(a) * r,
              y + Math.sin(a) * r - t * 12,
              (big ? 24 : 6) * (1 - t),
              big ? (j % 2 ? '#ffba30' : '#ff531d') : j % 2 ? '#fff39c' : '#ffffec'
            );
          }
        }
      }
      if (e.kind === 'sweep') c.drawImage(sprite('mower'), -dx + (w * age) / 730, y - 0.45 * dy, dx, dy);
      c.globalAlpha = 1;
    }
    c.restore();
  }
  function bannerFor(s) {
    const k =
      s.phase +
      s.stage +
      s.ruleset +
      challenge +
      (s.phase === 'playing' ? '' : s.wave + '/' + s.defeated);
    if (message === k) return;
    message = k;
    banner.hidden = s.phase === 'playing';
    banner.removeAttribute('data-result');
    if (banner.hidden) return;
    const menu = s.phase === 'menu',
      paused = s.phase === 'paused',
      win = s.phase === 'won';
    const tagline = menu
      ? 'THE BRASS GARDEN'
      : paused
        ? 'INTERMISSION'
        : win
          ? 'GARDEN SECURED'
          : 'GATE BREACHED';
    const line = menu ? stages[s.stage] : paused ? 'Game paused' : win ? 'Victory!' : 'The crew got in';
    const instructions = {
      day: 'Gather sun and plant a defense across five lanes.',
      night: 'Grow Mooncaps for sun and reclaim the gravestones.',
      pool: 'Plant Floatleaf first in each water lane.',
      endless: 'Hold ten waves and upgrade your Seedcasters.',
    };
    const text = menu
      ? instructions[s.stage]
      : paused
        ? 'Your plants, timers and visitors are on hold.'
        : (challenge || stages[s.stage]) +
          ' · Wave ' +
          s.wave +
          ' of ' +
          s.waveCount +
          ' · ' +
          (s.defeated || 0) +
          ' stopped';
    if (!menu && !paused) banner.dataset.result = s.phase;
    banner.innerHTML = '<small>' + tagline + '</small><h1>' + line + '</h1><p>' + text + '</p>';
    const b = node('button', banner);
    if (menu) b.dataset.command = 'start';
    b.innerHTML = icon('start') + (menu ? 'Start garden' : paused ? 'Resume' : 'Play again');
    b.onclick = () => {
      if (paused) game.pause();
      else launch();
      render();
    };
  }
  function render() {
    const s = game.state;
    terrain(s);
    buildCards(s);
    for (const b of $('#stages').children) pressed(b, s.stage === b.dataset.stage);
    for (const b of $('#rules').children) pressed(b, s.ruleset === b.dataset.rules);
    if (cmd('mute').getAttribute('aria-pressed') !== String(s.muted)) {
      cmd('mute').innerHTML = icon(s.muted ? 'quiet' : 'mute');
      pressed(cmd('mute'), s.muted);
      label(cmd('mute'), s.muted ? 'Enable sound' : 'Mute sound');
    }
    const pause = s.phase === 'paused';
    pressed(cmd('shovel'), s.selected === 'shovel');
    if (cmd('pause').dataset.paused !== String(pause)) {
      cmd('pause').dataset.paused = pause;
      cmd('pause').innerHTML = icon(pause ? 'start' : 'pause');
      label(cmd('pause'), pause ? 'Resume' : 'Pause');
    }
    if (cmd('speed').textContent !== s.speed + '×') cmd('speed').textContent = s.speed + '×';
    $('#guideShortcut').hidden = s.phase !== 'menu';
    cmd('shovel').hidden = cmd('speed').hidden = s.phase === 'menu';
    cmd('pause').hidden = cmd('restart').hidden = s.phase === 'menu';
    if ($('#balance').textContent !== String(s.sun)) $('#balance').textContent = s.sun;
    const wavekey = s.stage + s.wave + s.phase;
    if (previousWave !== wavekey) {
      $('#wave').textContent =
        s.phase === 'menu'
          ? 'Ready'
          : (s.wave === s.waveCount ? 'Final wave ' : 'Wave ') + s.wave + ' / ' + s.waveCount;
      $('#track').innerHTML = Array.from(
        { length: s.waveCount },
        (_, i) =>
          '<i class="' +
          (i < s.wave - 1 || s.wave === s.waveCount ? 'on' : i === s.wave - 1 ? 'now' : '') +
          '"></i>'
      ).join('');
      $('#track').hidden = s.phase === 'menu';
      previousWave = wavekey;
    }
    const next = cfg.times[s.stage][s.wave],
      prev = cfg.times[s.stage][s.wave - 1] || 0;
    $('#track').style.setProperty(
      '--progress',
      (next ? Math.max(5, Math.min(100, (100 * (s.elapsed - prev)) / (next - prev))) : 100) + '%'
    );
    for (const [t, { card, timer, upgrade }] of cards) {
      const rule = s.rules.plants[t],
        remaining = s.cooldowns[t] || 0;
      card.classList.toggle('selected', s.selected === t);
      pressed(card, s.selected === t);
      const locked = upgrade && !s.unlocked.includes(t);
      card.classList.toggle('poor', locked || s.sun < rule.cost);
      timer.hidden = !(locked || remaining);
      const countdown = locked ? (t === 'twinpod' ? 'W3' : 'W6') : Math.ceil(remaining / 1000) + 's';
      if (timer.textContent !== countdown) timer.textContent = countdown;
      card.style.setProperty('--wait', (remaining * 100) / rule.cooldown + '%');
    }
    const focused = s.plants.find((p) => p.id === game.focus);
    for (const tile of tiles.children)
      tile.classList.toggle(
        'mark',
        s.stage === 'endless' &&
          focused?.type === 'seedcaster' &&
          +tile.dataset.row === focused.row &&
          +tile.dataset.col === focused.col
      );
    renderUnits(s);
    effects(s);
    preview();
    bannerFor(s);
    let info = s.selected
      ? '<strong>' +
        title(s.selected) +
        '</strong>' +
        (notes[s.selected] || 'Remove a plant. A passenger comes off before its leaf.')
      : s.stage === 'endless'
        ? 'Select a Seedcaster to upgrade it at waves 3 and 6.'
        : '1–6  Select seed　·　S  Shovel　·　Space  Pause　·　Esc  Cancel　·　G  Field guide';
    if (challenge && !s.selected)
      info = '<strong>' + challenge + '</strong> Hold the garden through the final wave.';
    if (s.phase === 'menu')
      info = 'Choose a garden, or open the field guide to play a rescue challenge.';
    const hint = performance.now() < until ? notice : info;
    if ($('#hint').innerHTML !== hint) $('#hint').innerHTML = hint;
  }
  // Short, playable garden rescues. Same rules and wave clock as ordinary matches.
  const visits = {
    day: [
      'Orchard gate',
      'SX..B....|.FX..R...|SX..B....|.X..E....|SR..B....',
      '0,6.4,scrapguard 0,8,shambler 1,5.5,vaulter 2,7,ironback 3,7.9,shambler 4,5.9,scrapguard',
    ],
    night: [
      'Lantern vigil',
      'M.F......|MP..B....|.MP......|M.X..B...|M.P......',
      '0,7,ironback 1,5.1,shambler 1,7,vaulter 2,4.3,scrapguard 3,6.8,shambler 4,7.5,ironback',
    ],
    pool: [
      'Glasswater',
      'SX...B...|.F..R....|.X..I....|..F..B...|SX..B....|.X.R.....',
      '0,6.1,shambler 1,6.4,ironback 2,4.1,diver 2,7,diver 3,7.3,reedjumper 4,6.7,scrapguard 5,5.3,vaulter 5,8,shambler',
    ],
    endless: [
      'Last harvest',
      'ST...B...|.XF..R...|SXB......|.T..B....|SY..R....',
      '0,6.2,ironback 1,7.3,vaulter 2,4.5,scrapguard 2,7.3,shambler 3,5.4,vaulter 4,6.1,ironback 4,8.1,shambler',
    ],
  };
  function rescue(stage, menu = false, ruleset = game.state.ruleset) {
    const [name, layout, foes] = visits[stage];
    const ids = {
      S: 'sunbloom',
      X: 'seedcaster',
      B: 'barkshield',
      F: 'frostvine',
      R: 'rootmine',
      E: 'emberbud',
      P: 'sporecap',
      M: 'mooncap',
      I: 'ironbark',
      T: 'twinpod',
      Y: 'burstpod',
    };
    const plants = [];
    layout.split('|').forEach((line, row) =>
      Array.from(line).forEach((letter, col) => {
        const type = ids[letter];
        if (!type || !cfg.plants[type]) return;
        if (stage === 'pool' && [2, 3].includes(row)) plants.push({ type: 'floatleaf', row, col });
        plants.push({
          type,
          row,
          col,
          age: type === 'emberbud' ? 0 : type === 'rootmine' ? 15300 : 500 + 150 * (row % 3),
        });
      })
    );
    const zombies = foes.split(' ').map((entry) => {
      const [r, x, type] = entry.split(',');
      return { type: cfg.zombies[type] ? type : 'shambler', row: +r, x: +x };
    });
    const wave = stage === 'endless' ? 8 : 2;
    game.scenario({
      stage,
      ruleset,
      plants,
      zombies,
      wave,
      sun: 240,
      elapsed: cfg.times[stage][wave - 1] + 3500,
    });
    challenge = menu ? '' : name;
    if (menu) game.state.phase = 'menu';
    hover = null;
    until = 0;
  }
  function launch() {
    challenge = '';
    hover = null;
    until = 0;
    game.start();
  }
  function select(t) {
    if (game.state.phase !== 'playing' || (!game.state.rules.plants[t] && t !== 'shovel')) return;
    until = 0;
    game.select(t);
    if (game.state.cooldowns[t]) say(title(t) + ' is recharging.');
    else if (game.state.sun < game.state.rules.plants[t]?.cost)
      say('Collect more sun for ' + title(t) + '.');
  }
  function openGuide() {
    if (modal) return;
    modal = true;
    book.showModal();
    chapter('seeds');
  }
  function chapter(page) {
    const s = game.state,
      area = $('#pages');
    area.replaceChildren();
    for (const b of $('#chapters').children) pressed(b, b.value === page);
    if (page === 'seeds' || page === 'crew') {
      const plants = page === 'seeds';
      for (const [name, rule] of Object.entries(s.rules[plants ? 'plants' : 'zombies'])) {
        const article = node('article', area);
        picture(name, article);
        const text = node('div', article);
        node('b', text).textContent = title(name);
        node('p', text).textContent = notes[name];
        const stats = [plants ? rule.cost + ' sun' : rule.speed + ' tiles/s', rule.health + ' HP'];
        if (rule.damage) stats.push(rule.damage + ' dmg');
        if (rule.slow) stats.push(Math.round(rule.slow * 100) + '% slow');
        if (rule.arm) stats.push(rule.arm / 1000 + 's fuse');
        node('small', text).textContent = stats.join(' · ');
      }
    } else {
      const section = node('section', area);
      function action(text, fn) {
        const b = node('button', section, 'act');
        b.textContent = text;
        b.onclick = fn;
      }
      const p = (t) => (node('p', section).textContent = t);
      if (page === 'visits') {
        p(
          'Rescue a planted garden in mid-wave. Each challenge replaces the current match. Save your game first if you plan to return.'
        );
        for (const stage of cfg.stages)
          action(visits[stage][0], () => {
            rescue(stage);
            book.close();
            render();
          });
        p(
          'Collect sunlight by clicking the golden drops. Pick a seed packet, then click a plot. Each mower stops a single breach in its lane. Clear every last visitor.'
        );
        if (cfg.showModes)
          p(
            'Choose Classic or Season before starting a new garden. A save brings back its original rules.'
          );
      } else {
        p(
          'Keep a local bookmark or transfer a garden as a version 1 JSON file. Loading replaces the current garden.'
        );
        const status = node('p', section);
        function load(data) {
          try {
            game.restore(data);
            challenge = '';
            hover = null;
            book.close();
            render();
            say('Garden restored.');
          } catch {
            status.textContent = 'Invalid save. Your current garden is unchanged.';
          }
        }
        action('Bookmark', () => {
          status.textContent = remember('brass-garden', JSON.stringify(game.save()))
            ? 'Garden saved on this device.'
            : 'Storage unavailable. Download a file instead.';
        });
        action('Resume bookmark', () => {
          const saved = remember('brass-garden');
          if (saved) load(saved);
          else status.textContent = 'No bookmark on this device.';
        });
        action('Download save', () => {
          const blob = new Blob([JSON.stringify(game.save())], { type: 'application/json' });
          const link = document.createElement('a');
          link.href = URL.createObjectURL(blob);
          link.download = 'garden-v1.json';
          link.click();
          setTimeout(() => URL.revokeObjectURL(link.href), 2000);
        });
        p('Load a local JSON file');
        const input = node('input', section);
        input.type = 'file';
        input.accept = '.json,application/json';
        input.onchange = async () => {
          try {
            if (input.files[0]) load(await input.files[0].text());
          } catch {
            status.textContent = 'Cannot read this file. Try another save.';
          }
        };
      }
    }
  }
  for (const stage of cfg.stages) {
    const b = node('button', $('#stages'));
    b.dataset.stage = stage;
    b.innerHTML = icon(stage) + title(stage);
    b.onclick = () => {
      rescue(stage, true);
      render();
    };
  }
  if (cfg.showModes)
    for (const rules of ['classic', 'season']) {
      const b = node('button', $('#rules'));
      b.dataset.rules = rules;
      b.textContent = title(rules);
      b.onclick = () => {
        rescue(game.state.stage, true, rules);
        render();
      };
    }
  $('#rules').hidden = !cfg.showModes;
  $('#journal').innerHTML = icon('journal');
  $('#guideShortcut').onclick = openGuide;
  $('#journal').onclick = openGuide;
  $('#close').onclick = () => book.close();
  book.onclose = () => {
    lastFrame = performance.now();
    modal = false;
  };
  $('#chapters').onclick = (e) => {
    if (e.target.value) chapter(e.target.value);
  };
  picture('sun', null, $('#sun'));
  for (const t of ['shovel', 'restart']) cmd(t).innerHTML = icon(t);
  function command(name) {
    if (name === 'start' || name === 'restart') launch();
    if (name === 'mute') {
      game.mute();
      remember('brass-muted', game.state.muted ? '1' : '0');
    }
    if (name === 'shovel') game.select(game.state.selected === 'shovel' ? null : 'shovel');
    if (name === 'pause') game.pause();
    if (name === 'speed') game.toggleSpeed();
    render();
  }
  for (const b of document.querySelectorAll('[data-command]'))
    b.onclick = () => command(b.dataset.command);
  document.addEventListener(
    'pointerdown',
    () => {
      try {
        audio ??= new AudioContext();
        if (audio.state === 'suspended') audio.resume();
      } catch {}
    },
    { once: true }
  );
  deck.onclick = (e) => {
    const card = e.target.closest('button');
    if (!card) return;
    const t = card.dataset.upgrade;
    if (t) {
      if (!game.upgrade(t)) say('Select a Seedcaster and check the upgrade unlock and price.');
    } else select(card.dataset.plant);
    render();
  };
  tiles.onpointerover = (e) => {
    if (e.target.dataset.row === undefined) return;
    hover = { row: +e.target.dataset.row, col: +e.target.dataset.col };
    preview();
  };
  tiles.onpointerleave = () => {
    hover = null;
    preview();
  };
  tiles.onclick = (e) => {
    if (e.target.dataset.row === undefined) return;
    const r = +e.target.dataset.row,
      c = +e.target.dataset.col;
    const t = game.state.selected;
    if (game.place(r, c)) until = 0;
    else if (t && game.state.phase === 'playing') say('Check the plot, sun cost and recharge time.');
    render();
  };
  lights.onclick = (e) => {
    const b = e.target.closest('button');
    if (b) {
      game.collect(b.dataset.sunId);
      render();
    }
  };
  window.addEventListener('keydown', (e) => {
    if (modal || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    const k = e.key.toLowerCase();
    if (k === 'g') openGuide();
    else if (k === 'escape') {
      game.select(null);
      until = 0;
    } else if (k === 's') command('shovel');
    else if (k === ' ') {
      e.preventDefault();
      game.pause();
    } else if (k === 'enter' && game.state.phase === 'menu') {
      e.preventDefault();
      launch();
    } else if (keys[+k - 1]) select(keys[+k - 1]);
    render();
  });
  window.addEventListener('resize', () => {
    ground = '';
    render();
  });
  document.addEventListener('visibilitychange', () => {
    lastFrame = performance.now();
  });
  rootAPI();
  function rootAPI() {
    window.__PVZ_DEBUG__ = {
      getState: () => structuredClone(game.state),
      setSeed(n) {
        manual = true;
        game.seed(n);
      },
      step(ms) {
        manual = true;
        game.advance(ms);
        render();
      },
      loadScenario(data) {
        manual = true;
        challenge = '';
        hover = null;
        game.scenario(data);
        render();
      },
      exportSave: game.save,
      importSave(data) {
        game.restore(data);
        challenge = '';
        hover = null;
        render();
      },
    };
  }
  rescue('day', true);
  render();
  function frame(t) {
    if (!manual && !modal && !document.hidden && game.state.phase === 'playing' && t - lastFrame >= 15) {
      game.advance(Math.min(120, Math.max(0, t - lastFrame)));
      render();
    }
    if (t - lastFrame >= 15) lastFrame = t;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
