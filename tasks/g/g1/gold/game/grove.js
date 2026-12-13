// A glass conservatory, parallax hills, foreground planting and a nine-column bed.
// Static scenery is rasterized only on viewport, stage or lane-count changes.
(function (root) {
  'use strict';
  function paintScene(canvas, stage, box, rows) {
    const W = innerWidth,
      H = innerHeight,
      ratio = Math.min(2, devicePixelRatio || 1);
    canvas.width = W * ratio;
    canvas.height = H * ratio;
    const c = canvas.getContext('2d');
    c.scale(ratio, ratio);
    const night = stage === 'night',
      autumn = stage === 'endless';
    let seed = 37207;
    const rnd = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
    const { x: X, y: Y, width: w, height: h } = box,
      dx = w / 9,
      dy = h / rows,
      u = Math.min(dx, dy) / 100;
    function grad(y, h, colors) {
      const f = c.createLinearGradient(0, y, 0, y + h);
      colors.forEach((a, i) => f.addColorStop(i / (colors.length - 1), a));
      return f;
    }
    function disk(x, y, rx, ry, color, a = 0) {
      c.beginPath();
      c.ellipse(x, y, rx, ry, a, 0, Math.PI * 2);
      c.fillStyle = color;
      c.fill();
    }
    function rect(x, y, w, h, color, r = 0) {
      c.fillStyle = color;
      c.beginPath();
      c.roundRect(x, y, w, h, r);
      c.fill();
    }
    function stroke(d, color, width) {
      c.strokeStyle = color;
      c.lineWidth = width;
      c.stroke(new Path2D(d));
    }
    function glow(x, y, r, color) {
      const g = c.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, color);
      g.addColorStop(1, 'transparent');
      disk(x, y, r, r, g);
    }
    function leaf(x, y, angle, r, tint) {
      c.save();
      c.translate(x, y);
      c.rotate(angle);
      c.scale(r, r);
      const p = new Path2D('M0 0Q-1 -0.15 -1.1 -1.7Q0 -1.4 0 0');
      c.fillStyle = tint;
      c.fill(p);
      c.strokeStyle = '#cfeb8d42';
      c.lineWidth = 0.053;
      c.stroke(new Path2D('M0 0L-.81 -1.27'));
      c.restore();
    }
    const sky = night
      ? ['#151e41', '#37518b', '#5a81af']
      : autumn
        ? ['#f79367', '#ffd578', '#ffefae']
        : ['#3cbbce', '#9ce6db', '#fff8af'];
    rect(0, 0, W, H, grad(0, Y + 55, sky));
    const sx = W * 0.234,
      sy = Y * 0.69;
    glow(sx, sy, 125 * u, night ? '#84dfff96' : '#fffa9c');
    disk(sx, sy, 28 * u, 28 * u, night ? '#fbf7d1' : '#fffcd9');
    if (night) {
      disk(sx + 9 * u, sy - 6 * u, 24 * u, 24 * u, '#405b91');
      for (let i = 0; i < 110; i++) disk(rnd() * W, rnd() * Y, 1.2, 1.2, '#fffbca');
    } else {
      for (let i = 0; i < 16; i++) {
        const x = rnd() * W,
          y = Y * (0.25 + rnd() * 0.7);
        for (let k = 0; k < 5; k++)
          disk(x + k * 15 * u, y + 6 * rnd(), (15 + rnd() * 13) * u, 6 + 8 * rnd(), '#fffde67a');
      }
    }
    for (let layer = 0; layer < 3; layer++) {
      const color = (
        night
          ? ['#384774', '#263c66', '#162c4f']
          : autumn
            ? ['#e0a765', '#b68047', '#805d3b']
            : ['#7cbda2', '#459b87', '#267a65']
      )[layer];
      for (let i = -2; i < 42; i++) {
        let x = (i * W) / 38,
          y = Y + H * (layer * 0.028 + 0.003) + Math.sin(i * 0.48 + layer) * 16;
        disk(x, y, W * 0.08, (36 + rnd() * 12) * u, color);
        for (let n = 0; n < 9; n++)
          disk(x + rnd() * 45 * u, y - 33 * u, rnd() * 12 * u, rnd() * 24 * u, color);
      }
    }
    // Copper trusses, glass reflections and hanging foliage.
    const iron = night ? '#162b46' : '#25514a';
    for (let i = -6; i <= 6; i++) {
      const x = W / 2 + (i * W) / 11;
      const d = 'M' + x + ' ' + (Y + 50) + 'Q' + x + ' 28 ' + (x - i * 34) + ' 0';
      stroke(d, iron, i % 3 === 0 ? 10 : 5);
      stroke(d, '#cae5ad69', 1.5);
      if (i % 2 === 0) {
        c.fillStyle = '#e6fffa22';
        c.beginPath();
        c.moveTo(x - 70, 0);
        c.lineTo(x - 43, 0);
        c.lineTo(x + 35, Y);
        c.lineTo(x + 13, Y);
        c.fill();
      }
    }
    for (const y of [Y * 0.5, Y * 0.94]) {
      stroke('M0 ' + y + 'Q' + W / 2 + ' ' + (y + 21) + ' ' + W + ' ' + y, iron, 6 * u);
      stroke('M0 ' + (y - 2) + 'Q' + W / 2 + ' ' + (y + 18) + ' ' + W + ' ' + (y - 2), '#dbb760', 1.2 * u);
    }
    rect(0, Y - 5, W, H, grad(Y, h, night ? ['#2e4360', '#172e41'] : ['#627c46', '#305838']));
    const greens = night
      ? ['#14293f', '#174558', '#206164', '#298179', '#5caaa0']
      : autumn
        ? ['#3b3f35', '#794533', '#bf5e2c', '#dd9135', '#ffd161']
        : ['#103b37', '#155548', '#27774a', '#6baa45', '#c2dc67'];
    function tuft(x, y, size, count = 10) {
      for (let i = 0; i < count; i++) {
        const angle = -0.8 + rnd() * 2.9;
        leaf(
          x,
          y,
          angle,
          size * (0.3 + rnd() * 0.8),
          greens[Math.floor(rnd() * 3) + Math.min(2, Math.floor((3 * i) / count))]
        );
      }
    }
    function flower(x, y, r, tone) {
      for (let i = 0; i < 5; i++) {
        const a = i * 1.257;
        disk(x + Math.cos(a) * r, y + Math.sin(a) * r, r * 0.95, r * 0.68, tone, a);
      }
      disk(x, y, r * 0.7, r * 0.7, '#ffe861');
    }
    for (let side = 0; side < 2; side++) {
      c.save();
      if (side) {
        c.translate(W, 0);
        c.scale(-1, 1);
      }
      const edge = side ? W - X - w : X;
      for (let r = 0; r < rows; r++) {
        const yy = Y + dy * r;
        const left = edge - dx * 0.87;
        rect(left, yy, dx, dy - 3, night ? '#475166' : '#b99f68', 9 * u);
        rect(left + 2, yy + 2, dx, dy - 10, night ? '#5b6480' : '#d4ba83', 10 * u);
        for (let i = 0; i < 14; i++)
          disk(left + dx * rnd(), yy + dy * rnd(), 1 + 4 * rnd(), 1 + 2 * rnd(), '#5e523c38');
        if (side) {
          for (let n = 0; n < 3; n++) {
            const x = edge - (0.14 + n * 0.17) * dx;
            stroke('M' + x + ' ' + (yy + 0.43 * dy) + 'l-7 6 7 6', night ? '#c1ceef87' : '#76471d73', 3);
          }
        }
      }
      for (let k = 0; k < 85; k++) {
        let x = rnd() * Math.max(12, edge - dx * 0.71),
          y = Y - 5 + rnd() * h * 1.16;
        tuft(x, y, (12 + rnd() * 26) * u);
        if (k % 3 === 0)
          flower(x, y - 14 * u, (2 + rnd() * 4) * u, night ? '#c384ff' : k % 2 ? '#ff9664' : '#fff0cd');
      }
      for (let i = 0; i < 14; i++) tuft(rnd() * edge, Y - 6, 42 * u);
      for (let i = 0; i < 8; i++) {
        const x = rnd() * edge * 1.25,
          len = (34 + rnd() * 111) * u;
        stroke('M' + x + ' 0q-10 ' + len / 2 + ' 5 ' + len, greens[1], 4);
        for (let k = 0; k < 8; k++)
          leaf(x + 1, (len * k) / 8, Math.PI + (k % 2 ? 1.35 : -0.2), 10 * u, greens[k % 4]);
      }
      const lx = edge * 0.57,
        ly = Y * 0.69;
      rect(lx - 2, 0, 4, ly, iron);
      glow(lx, ly, 50 * u, '#faff8dc4');
      rect(lx - 12 * u, ly - 18 * u, 24 * u, 36 * u, '#5c492c', 7 * u);
      rect(lx - 9 * u, ly - 14 * u, 18 * u, 28 * u, grad(ly - 15 * u, 28 * u, ['#fffbe6', '#ffbb36']), 5 * u);
      rect(lx - 14 * u, ly - 17 * u, 28 * u, 4 * u, '#dda251', 2 * u);
      rect(lx - 14 * u, ly + 13 * u, 28 * u, 4 * u, '#cc843c', 2 * u);
      c.restore();
    }
    for (let i = 0; i < 120; i++) tuft(W * rnd(), Y + h + u * (32 + rnd() * 35), 22 * u);
    const gutter = Math.max(8, 12 * u);
    for (const [b, top, bottom, col] of [
      [5, 0, 14, '#142f32'],
      [2, 0, 9, '#70402a'],
      [0, 0, 4, '#cb8647'],
      [-3, 0, 0, '#efc270'],
      [-6, -2, 0, '#73482c'],
      [-9, -1, 0, '#203f36'],
    ]) {
      const r = gutter + b * u;
      rect(X - r, Y - r + top, w + 2 * r, h + 2 * r + bottom, col, r + 5 * u);
    }
    for (let i = 0; i <= 9; i++)
      for (const y of [Y - 7 * u, Y + h + 7 * u]) {
        const x = X + dx * i;
        disk(x, y, 4 * u, 4 * u, '#633e2b');
        disk(x, y - u, 2.6 * u, 2.6 * u, '#ffdc81');
      }
    c.save();
    c.beginPath();
    c.roundRect(X, Y, w, h, 6 * u);
    c.clip();
    for (let r = 0; r < rows; r++)
      for (let k = 0; k < 9; k++) {
        const x = X + k * dx,
          y = Y + r * dy,
          water = stage === 'pool' && (r === 2 || r === 3),
          even = (r + k) % 2;
        const colors = water
          ? even
            ? ['#4fdbd2', '#1a9ec1']
            : ['#3bc9d9', '#2386bb']
          : night
            ? even
              ? ['#47747d', '#346071']
              : ['#39636d', '#2c505e']
            : autumn
              ? even
                ? ['#ccd757', '#95aa39']
                : ['#b6c343', '#82a237']
              : even
                ? ['#a8dc58', '#83bf46']
                : ['#8acb4c', '#69ac3d'];
        rect(x, y, dx + 1, dy + 1, grad(y, dy, colors));
        rect(x, y, dx, dy, '#19393a11');
        rect(x + 0.7, y + 1.5, dx - 1.5, dy - 3, grad(y, dy, colors), 6 * u);
        stroke('M' + (x + 7 * u) + ' ' + (y + 3 * u) + 'h' + (dx - 14 * u), '#ffffff35', 2 * u);
        if (water) {
          for (let n = 0; n < 17; n++) {
            const px = x + rnd() * dx,
              py = y + rnd() * dy;
            stroke(
              'M' + px + ' ' + py + 'q7 4 12 0t16 0',
              n % 4 ? '#d6fff933' : '#c7fff695',
              1 + rnd() * 1.6
            );
          }
          if (k % 4 === 1) {
            disk(x + dx * 0.24, y + dy * 0.85, 10 * u, 5 * u, '#107579');
            disk(x + dx * 0.24, y + dy * 0.825, 10 * u, 5 * u, '#79ca73');
            flower(x + dx * 0.26, y + dy * 0.8, 3 * u, '#ffe4eb');
          }
        } else {
          for (let n = 0; n < 25; n++) {
            const px = x + rnd() * dx,
              py = y + rnd() * dy;
            disk(px, py, (1 + rnd() * 3) * u, (0.4 + rnd() * 1.4) * u, n % 2 ? '#29644c2c' : '#eeffac30');
          }
          for (let n = 0; n < 4; n++) {
            const px = x + dx * (0.09 + 0.82 * rnd()),
              py = y + dy * (0.15 + 0.8 * rnd());
            stroke(
              'M' + px + ' ' + py + 'l-3 -4m5 4l2 -6m1 6l4 -3',
              n % 3 ? '#19533343' : '#eaff9280',
              2 * u
            );
          }
          if (rnd() > 0.57)
            flower(x + dx * (0.13 + rnd() * 0.6), y + dy * 0.82, 2.1 * u, night ? '#87efff' : '#ffffd5');
        }
      }
    if (stage === 'pool')
      for (const j of [2, 4]) {
        const y = Y + j * dy;
        rect(X, y - 3, w, 6, '#22554187');
        for (let i = 0; i < 95; i++) disk(X + rnd() * w, y + 2 * rnd(), rnd() * 9, 1.8, '#ecfffacd');
      }
    for (let i = 0; i < 3; i++) {
      c.fillStyle = night ? '#97c6f409' : '#fffad512';
      const x = X + w * 0.28 * i;
      c.beginPath();
      c.moveTo(x + 120, Y);
      c.lineTo(x + 240, Y);
      c.lineTo(x + 6, Y + h);
      c.lineTo(x - 100, Y + h);
      c.fill();
    }
    rect(X, Y, w, dy * 0.13, grad(Y, dy * 0.13, ['#0e362f47', '#00402000']));
    c.restore();
    for (const x of [X - 6 * u, X + w + 6 * u])
      for (const y of [Y - 6 * u, Y + h + 6 * u]) {
        disk(x, y, 11 * u, 11 * u, '#563d2a');
        disk(x, y, 8 * u, 8 * u, '#ffda7b');
        disk(x, y, 5 * u, 5 * u, '#6d5841');
        stroke('M' + (x - 3 * u) + ' ' + (y + 3 * u) + 'l' + 6 * u + ' ' + -6 * u, '#cdb17c', 2 * u);
      }
  }
  root.paintScene = paintScene;
})(globalThis);
