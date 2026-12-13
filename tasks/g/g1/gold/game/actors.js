// All sprites are drawn at 3x resolution in a 100-unit design space.
(function (root) {
  'use strict';
  const ink = '#173833',
    deep = '#152f3b',
    white = '#fffce0';
  const stock = new Map();
  function draw(name) {
    const sheet = document.createElement('canvas');
    sheet.width = sheet.height = 300;
    const g = sheet.getContext('2d');
    g.scale(3, 3);
    g.lineCap = g.lineJoin = 'round';
    const shade = (a, b, y = 18, h = 70) => {
      const grad = g.createLinearGradient(0, y, 0, y + h);
      grad.addColorStop(0, a);
      grad.addColorStop(1, b);
      return grad;
    };
    function paint(shape, color, stroke = ink, w = 3) {
      if (color) {
        g.fillStyle = color;
        g.fill(shape);
      }
      if (stroke) {
        g.strokeStyle = stroke;
        g.lineWidth = w;
        g.stroke(shape);
      }
    }
    const path = (d, ...args) => paint(new Path2D(d), ...args);
    const line = (d, c = ink, w = 3) => path(d, null, c, w);
    function oval(x, y, a, b, c, stroke = ink, w = 3, angle = 0) {
      const shape = new Path2D();
      shape.ellipse(x, y, a, b, angle, 0, Math.PI * 2);
      paint(shape, c, stroke, w);
    }
    const dot = (x, y, r, c) => oval(x, y, r, r, c, null);
    function around(x, y, angle, fn) {
      g.save();
      g.translate(x, y);
      g.rotate(angle);
      fn();
      g.restore();
    }
    function shine(x, y, w = 5) {
      oval(x, y, w, 2.3, '#ffffefc9', null, 0, -0.42);
    }
    function face(x, y, spread = 10, style = 'smile') {
      for (const k of [-1, 1]) {
        const a = x + spread * k;
        if (style === 'sleep') line('M' + (a - 4) + ' ' + y + 'q4 5 8 0', deep, 2.7);
        else {
          oval(a, y, 3.8, 5.7, deep, null);
          dot(a + 1, y - 2, 1.45, 'white');
          if (style === 'fierce') line('M' + (a - k * 4) + ' ' + (y - 5) + 'l' + k * 8 + ' -3', ink, 2.3);
        }
        if (style !== 'fierce') oval(a + k * 4, y + 6, 4.2, 2.1, '#ff8763cb', null);
      }
      line('M' + (x - 3.3) + ' ' + (y + 5) + 'q3 4.2 6.6 0', deep, 2.1);
    }
    function leaves(cold = false) {
      path(
        'M45 81Q19 84 7 63Q27 56 45 72Q34 56 42 45Q59 56 57 72Q71 58 89 65Q79 85 55 84Z',
        cold ? '#36aeb4' : '#46a954'
      );
      path(
        'M49 84Q27 69 14 81Q29 98 50 88Q68 100 85 81Q67 72 54 82L56 54L44 54Z',
        shade(cold ? '#92f1ff' : '#d1fc61', cold ? '#2197b4' : '#3eae51', 63, 28)
      );
      line('M21 83L44 87M57 86L76 83', '#286b49', 1.7);
      line('M13 65Q24 65 34 73M72 69L81 67', '#d5ff8d', 2.3);
    }
    function crown() {
      path('M47 28Q27 31 24 9Q42 7 49 21Q54 4 75 6Q68 26 54 26L51 35Z', shade('#d7ff65', '#5aba35', 7, 17));
      line('M33 15L47 26M65 11L52 23', '#53972d', 2);
    }
    if (name === 'sun') {
      for (let k = 0; k < 12; k++)
        around(50, 50, (k * Math.PI) / 6, () => path('M-7-31L0-48L7-31Z', '#ffdd47', '#9b4f1c', 2));
      oval(50, 50, 33, 33, shade('#fff68c', '#ff8b11'), '#8a4b21', 3);
      oval(50, 50, 25, 25, shade('#fffbd0', '#ffcd16'), '#fff7a0', 3);
      shine(40, 34, 8);
    } else if (name === 'sunbloom') {
      leaves();
      for (let k = 0; k < 10; k++)
        around(49, 42, (k * Math.PI) / 5, () => {
          path('M-9-15Q-19-34 0-40Q20-31 9-15Z', '#ffab19', '#793b23', 2.7);
          path('M-7-21Q-10-32 0-37Q10-31 6-24L0-19Z', '#ffe650', null);
          line('M0-35L0-29', '#fffabc', 2.5);
        });
      oval(51, 43, 25, 24, shade('#fff39d', '#ffab35', 19, 47), '#874323', 3.5);
      path('M30 40Q34 23 52 24Q60 24 67 31Q44 27 30 40', '#fffdd8', null);
      face(54, 44, 11);
      for (let i = 0; i < 3; i++) dot(43 + 6 * i, 33 - (i % 2) * 3, 1.7, '#ed8d28');
      path('M37 68L29 74Q48 82 62 69L49 68Z', '#e86046', ink, 2.5);
    } else if (['seedcaster', 'twinpod', 'burstpod'].includes(name)) {
      const twin = name === 'twinpod',
        burst = name === 'burstpod';
      leaves();
      crown();
      const color = burst ? '#ff9544' : twin ? '#34efc7' : '#9cdf3d';
      path(
        'M22 46Q23 23 46 22Q67 21 72 43Q78 58 61 72Q34 84 19 62Q14 57 22 46Z',
        shade('#eeff91', color, 26, 32)
      );
      path('M20 53Q27 70 60 66L58 73Q27 82 20 57', '#448e456f', null);
      path('M20 51Q1 46 7 31Q25 32 30 40Z', '#58b635');
      line('M10 35L22 44', '#d2ed5b', 2);
      shine(36, 32, 8);
      face(48, 46, 10, burst ? 'fierce' : 'smile');
      path(
        'M25 64Q49 74 63 62L65 70Q50 79 41 76L31 85L33 75L19 75Z',
        burst ? '#a04acb' : twin ? '#008c91' : '#fa8430'
      );
      function horn(y) {
        around(77, y, -0.15, () => {
          path('M-16-5Q-9-5 3-12L5 12Q-9 9-17 7Z', '#4f9e48');
          oval(6, 0, 10, 14, color, ink, 3);
          oval(8, 0, 5, 8, '#245449', null);
          dot(8, 2, 3, '#92d630');
          shine(4, -9, 3);
        });
      }
      horn(twin ? 39 : 55);
      if (twin) horn(65);
      if (burst) path('M23 25L20 6L34 14L46 4L50 21Z', '#ffe268');
    } else if (name === 'barkshield' || name === 'ironbark') {
      const steel = name === 'ironbark',
        hi = steel ? '#c5e0d9' : '#f9c273',
        lo = steel ? '#395672' : '#a05639';
      leaves();
      path('M20 72L16 20L29 24L32 12L48 20L65 11L68 26L82 20L79 73Q51 96 20 72Z', shade(hi, lo));
      path('M25 26L32 34L38 26L49 34L62 26L65 36L76 31L72 67L50 81L28 69Z', shade(lo, hi), ink, 2);
      line('M32 39L33 62L39 67M65 40L63 64M46 34L47 48M53 72L53 61', lo, 3);
      path('M22 11Q37 8 46 21Q47 4 62 4L59 19L43 26Z', '#9cce40');
      path('M15 31L50 40L84 31L81 48L51 53L18 47Z', steel ? '#77969a' : '#7e4431');
      for (const i of [37, 65]) {
        oval(i, 48, 6, 9, deep, null);
        dot(i + 1, 47, 3.2, '#fff58e');
      }
      line('M26 39L44 44M56 44L75 39', hi, 4);
      path('M35 57L52 51L68 57L51 67Z', steel ? '#f2bb5c' : '#ef992e');
      if (steel) {
        path('M16 58L28 71L50 79L74 68L83 54L80 77L50 91L17 77Z', '#7894a4');
        for (const i of [22, 76]) dot(i, 72, 3, '#ffdf76');
        path('M12 24L46 32L84 20L82 30L48 40L14 33Z', '#ffe387');
      }
    } else if (name === 'frostvine') {
      leaves(true);
      const blue = shade('#ecffff', '#409bdd', 7, 65);
      path('M46 58L14 51L4 20L29 27L24 9L43 21L54 2L64 26L88 16L77 56Z', blue);
      path('M31 37L11 27L29 49M43 32L52 11L57 29M69 44L81 25L65 34', '#fff', null);
      path('M32 34Q57 21 71 39L92 45L75 54Q73 78 47 73Q24 72 20 51Z', shade('#b2ffff', '#5586ed', 24, 55));
      path('M17 44L42 23L50 33L29 53Z', '#39bedc');
      face(54, 49, 10, 'fierce');
      shine(49, 36, 5);
      path('M33 66L53 72L72 63L67 78L53 75L35 83Z', '#ac73e5');
      line('M83 5V25M74 10L92 20M74 20L92 10', '#eaffff', 3);
    } else if (name === 'rootmine' || name === 'emberbud') {
      leaves();
      const fire = name === 'emberbud';
      if (fire)
        path(
          'M18 59Q4 45 23 20Q19 39 32 33Q28 20 50 2Q53 23 68 25L75 13Q96 40 76 64Z',
          shade('#fff226', '#f74320', 0, 53),
          '#7d3435'
        );
      else {
        path('M45 47L46 24L55 24L55 47Z', '#957460');
        oval(50, 21, 13, 10, '#ff4440');
        dot(47, 18, 4, '#ffe79a');
      }
      path(
        'M15 62Q13 33 47 33Q78 30 85 62Q83 81 53 81Q18 82 15 62Z',
        shade(fire ? '#ffb619' : '#e99abe', fire ? '#db2625' : '#863059', 32, 48)
      );
      path('M23 49L8 45L14 60L22 58M76 50L91 44L89 60L79 58', '#ffc948');
      face(52, 58, 12, 'fierce');
      shine(34, 44, 6);
      if (fire) path('M40 42L54 19L64 41L51 48Z', '#fffab3', '#ef7629', 2);
    } else if (['mooncap', 'sporecap', 'wakebud'].includes(name)) {
      const moon = name === 'mooncap',
        bud = name === 'wakebud';
      leaves(moon);
      path('M31 41Q37 63 29 73Q45 87 70 73Q63 63 65 41Z', shade('#e798cb', '#fff6cc', 43, 33));
      face(51, 62, 10);
      path(
        'M10 45Q13 32 20 26Q22 6 51 7Q77 6 82 29Q92 36 91 46Q81 59 49 55Q16 59 10 45Z',
        shade(
          bud ? '#ffef6b' : moon ? '#83efff' : '#ec9dff',
          bud ? '#e5462b' : moon ? '#3c63b2' : '#7535a5',
          5,
          45
        )
      );
      path('M12 46Q52 38 90 46Q79 56 52 55Q19 57 12 46Z', moon ? '#79f3ff' : '#ffd4fe', ink, 2.3);
      if (moon) path('M56 11A14 14 0 1 0 68 31Q45 36 56 11Z', '#fff38a', '#493977', 1.8);
      else
        for (const [x, y, r] of [
          [50, 24, 9],
          [27, 35, 5],
          [71, 34, 6],
        ])
          dot(x, y, r, '#fff5c7');
      shine(32, 18, 6);
      if (bud) line('M46 13L50 1M56 15L68 5M37 12L29 4', '#ffe670', 4);
    } else if (name === 'gravevine') {
      leaves();
      path(
        'M21 75Q76 79 37 55Q11 37 35 17Q57 1 79 28Q51 20 52 36Q100 66 65 79Z',
        shade('#c8ff91', '#459964')
      );
      path('M22 34L6 29L22 47M62 39L80 34L75 49M38 61L28 55L34 70', '#ffe986');
      face(45, 31, 8, 'fierce');
    } else if (name === 'floatleaf') {
      oval(50, 72, 46, 19, '#168c7d');
      path(
        'M48 66L77 49Q49 41 22 51Q-7 62 12 76Q36 92 79 79Q102 69 87 55Z',
        shade('#bbf465', '#24965d', 45, 40)
      );
      line('M16 62L49 66L72 78M38 52L49 66L37 79', '#d0eb72', 2.2);
      dot(22, 69, 5, '#a6fff0');
      dot(20, 67, 2, 'white');
    } else if (name === 'stone') {
      path('M16 86L21 41Q25 8 50 10Q80 11 81 43L84 86Z', shade('#aebac5', '#52617d'), deep, 4);
      path('M29 70L30 40Q32 20 50 20Q69 19 70 42L73 70Z', '#65778d', '#d4daca', 2);
      path('M45 31H56V39H63V48H55V59H45V48H36V39H45Z', '#b9bdc6', deep, 2);
      path('M13 89L15 76L35 74L49 79L64 72L83 74L89 89Z', '#677784');
      line('M20 32L32 39L26 51M66 61L75 56L81 60', deep, 2);
      line('M23 32Q27 15 41 15M57 77L75 76', '#84b994', 5);
    } else if (name === 'mower') {
      line('M31 64L19 25L5 23', deep, 7);
      line('M29 53L19 25L8 24', '#ecd795', 3);
      path('M17 70L12 52L37 43L71 43L85 68Z', shade('#ffcd4a', '#c73723', 40, 30));
      path('M24 43L27 28L52 28L59 46Z', '#365262');
      line('M31 34H46M32 39H48', '#82b8bd', 2);
      path('M70 55L90 49L86 61L98 62L86 76L70 76Z', '#eae7c0');
      for (const x of [26, 65]) {
        oval(x, 72, 14, 14, '#1d3140');
        dot(x, 72, 8, '#789292');
        dot(x, 72, 4, '#ffdb70');
      }
      path('M39 49H52L47 54H54L42 64L44 57H37Z', '#fff09c', null);
      line('M23 50L32 48', '#fffd9f', 3);
    } else {
      // The night crew wear patched work suits, masks and garden salvage.
      const heavy = name === 'ironback',
        jumper = name === 'reedjumper' || name === 'vaulter',
        diver = name === 'diver';
      const coat = heavy ? '#8263aa' : jumper ? '#c75244' : diver ? '#348eae' : '#bd683e';
      const skin = shade('#bbdeb4', '#548f80', 16, 41);
      const iron = shade('#bbd2d6', '#45526e', 8, 35);
      if (jumper) {
        line('M16 88L84 5', deep, 8);
        line('M16 88L84 5', '#ecb869', 4);
        line('M30 70L32 72M34 65L36 67', '#633539', 3);
        path('M77 19L85 5L98 11L89 12L93 19Z', name === 'reedjumper' ? '#66e3b1' : '#f2574e', deep, 2);
      }
      path('M41 63L36 81L24 81Q14 93 41 91L53 73L61 83Q54 94 79 91L71 65Z', '#372f44', deep);
      path('M36 50L63 41L78 69L63 76L54 72L46 78L32 72Z', coat, deep);
      path('M33 62L72 58L76 65L33 69Z', '#513649', deep, 2);
      path('M43 62L53 60L55 67L44 69Z', '#ffca59', deep, 1.8);
      path('M44 47Q40 64 24 67L14 64L8 70L5 61L13 55L27 55L34 44Z', skin, deep);
      path('M65 46Q87 47 86 69L75 73L69 66L73 61L63 57Z', skin, deep);
      path(
        'M27 26L7 20L16 41L22 41Q19 55 40 58Q61 60 70 44L86 26L69 26Q65 8 40 10Q26 11 27 26Z',
        skin,
        deep,
        3.5
      );
      path('M27 41Q38 53 59 41Q57 55 40 55Q28 55 27 41Z', '#422f43', deep, 2);
      path('M33 45L39 47L36 52ZM48 47L55 44L52 51Z', '#ffffcc', null);
      for (const x of [29, 50]) {
        oval(x, 34, 9, 9, deep, deep, 2);
        oval(x - 2, 34, 5, 6, '#ffbe49', null);
        dot(x - 3, 33, 2.9, '#fffda3');
      }
      line('M18 24L37 29M44 29L61 23', deep, 4);
      if (heavy || name === 'scrapguard') {
        path('M14 28L19 10L58 4L73 25L59 29L54 23L13 33Z', heavy ? iron : '#d78745', deep);
        path('M12 22L66 15L72 22L12 30Z', heavy ? '#8295af' : '#f6b657', deep, 2);
        for (const x of [24, 49, 59]) dot(x, 28 - x * 0.13 - 2, 2, '#f9f7bf');
        if (heavy) {
          path('M56 31L72 23L77 46L61 50Z', iron, deep);
          path('M66 51L81 46L94 58L92 72L74 66Z', iron, deep);
          path('M4 55L25 47L33 74L20 85L7 78Z', iron, deep);
          line('M11 60L26 55M13 69L27 65', '#e6d6a9', 3);
        }
      } else if (diver) {
        line('M62 49Q78 53 78 40V9H70', deep, 9);
        line('M62 49Q78 53 78 40V9H70', '#ff9e32', 5);
        path('M16 24Q35 19 61 24L64 42L19 44Z', '#76eff29c', deep);
        line('M22 39L32 25M34 39L44 26', '#e3fffa', 2.5);
        oval(41, 52, 10, 7, '#d9a341');
      } else {
        path(
          'M23 21L22 11L36 13L40 3L48 11L63 6L59 15L70 16L67 25L53 18L42 23L36 17Z',
          jumper ? '#f6b547' : '#6a4d86',
          deep,
          2.7
        );
        line('M31 16L34 19M59 14L61 18', '#fff7c8', 1.8);
      }
    }
    return sheet;
  }
  root.sprite = (name) => {
    if (!stock.has(name)) stock.set(name, draw(name));
    return stock.get(name);
  };
})(globalThis);
