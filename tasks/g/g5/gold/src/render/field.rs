//! A tiled, obliquely projected ruin. Each room carries its own light, tide
//! and masonry. The animation clock below is read-only and never rolls loot.
use super::*;
pub(super) fn pos(x: i64, y: i64) -> P {
    let (i, j) = (x as i32, y as i32);
    (128 + 24 * i - 8 * j, 82 + 5 * i + 22 * j)
}
#[derive(Clone, Copy)]
struct Light {
    sea: C,
    stone: C,
    lit: C,
    fire: C,
    night: C,
}
impl Light {
    fn for_room(zone: i64) -> Self {
        let (sea, stone, lit, fire, night) = [
            (0x125064, 0x364960, 0x7ab3ac, 0x43ffda, 0x10172d),
            (0x733a2d, 0x5b3f3d, 0xd49c65, 0xff9d3c, 0x270f21),
            (0x17483a, 0x30484a, 0x8bbf76, 0xa6ff6f, 0x101e2b),
            (0x403667, 0x453e60, 0xac8ac9, 0xc98afa, 0x15132d),
            (0x244b75, 0x354767, 0x96d7da, 0x63deff, 0x0e1732),
            (0x6b2744, 0x523750, 0xdb9464, 0xff7e44, 0x220f2e),
        ][((zone - 1) / 4) as usize];
        Self {
            sea,
            stone,
            lit,
            fire,
            night,
        }
    }
}
impl Canvas {
    fn tide(&mut self, l: Light, t: i32) {
        for y in 0..496 {
            let c = mix(
                l.night,
                l.sea,
                (y - 44).min(200) - ((y - 208).max(0) * 3 / 5),
            );
            self.rect(0, y, 640, 1, c);
            for x in 0..640 {
                let foam = wave(y * 3 + x / 12 + t, 14) + wave(y * 6 - x / 4 - t, 5);
                let v = hash(x / 4, y) & 31;
                let f = if y < 129 { 0 } else { (v + foam - 20).max(0) };
                self.tint(
                    x,
                    y,
                    if y < 129 { l.lit } else { l.fire },
                    f / 2 + (hash(x, y) & 3),
                );
            }
        }
        // The eclipse and its reflection.
        let (x, y) = (522, 91);
        self.bloom(x, y, 116, l.fire, 48);
        for r in [31, 39, 56] {
            self.ring(x, y, r, r, mix(l.sea, l.lit, 92));
        }
        self.oval(x, y, 28, 28, mix(l.fire, IVORY, 148));
        self.oval(x - 8, y - 4, 28, 28, mix(l.night, l.sea, 56));
        self.ring(x, y, 28, 28, l.lit);
        for i in 0..760 {
            let a = hash(i, 39) % 640;
            let b = hash(i, 44) % 496;
            let glow = if i % 11 == 0 { GOLD } else { l.lit };
            let c = mix(self.sample(a, b), glow, 65 + wave(i * 3 + t, 39));
            if b < 130 {
                if i % 8 == 0 {
                    self.star(a, b, 2, c);
                } else {
                    self.dot(a, b, c);
                }
            } else {
                let a = a + wave(t + i * 5, 7);
                self.rect(a, b, hash(i, 34) % 12 + 1, 1, c);
                if (a - 540).abs() < 53 && b < 237 {
                    self.rect(a, b, 18, 1, mix(c, l.fire, 74));
                }
            }
        }
        for i in 0..30 {
            let x = hash(13, i) % 630;
            let h = hash(32, i) % 60 + 9;
            let b = 151 + wave(i * 9, 13);
            let c = mix(l.night, l.sea, 25 + hash(i, 99) % 60);
            self.rect(x, b - h, 17, h, c);
            self.poly(&[(x - 2, b - h), (x + 8, b - h - 14), (x + 18, b - h)], c);
            for j in 0..h / 12 {
                self.rect(
                    x + 6,
                    b - h + 5 + j * 12,
                    3,
                    5,
                    mix(l.sea, GOLD, if j == 1 { 135 } else { 14 }),
                );
            }
            self.rect(x + 8, b - h - 25, 1, 15, c);
            self.rect(x + 2, b, 12, h / 4, mix(l.sea, c, 160));
        }
        for x in [8, 607] {
            let mut j = 0;
            for y in (22..418).step_by(8) {
                let a = x + wave(y / 2, 9);
                self.oval(a, y, if j % 2 == 0 { 4 } else { 2 }, 6, INK);
                self.oval(
                    a,
                    y,
                    if j % 2 == 0 { 2 } else { 1 },
                    4,
                    mix(l.sea, INK, 152),
                );
                self.dot(a - 2, y - 4, l.lit);
                j += 1;
            }
        }
    }
    fn torch(&mut self, x: i32, y: i32, flame: C, t: i32) {
        let a = wave(t * 9 + x, 2);
        let b = wave(t * 5 + y, 2);
        self.bloom(x, y - 5, 29, flame, 50);
        self.rect(x - 2, y + 1, 5, 6, INK);
        self.rect(x - 4, y, 9, 2, GOLD);
        self.rect(x - 5, y - 2, 11, 2, BRASS);
        self.poly(
            &[
                (x - 4, y - 3),
                (x - 2, y - 9),
                (x + a, y - 15 + b),
                (x + 3, y - 9),
                (x + 4, y - 3),
            ],
            flame,
        );
        self.kite(x, y - 5, 2, 5, 0xffffcb);
        self.bloom(x, y - 6, 12, flame, 68);
        self.dot(x - a, y - 18 - b, flame);
        self.dot(x + a - 3, y - 12 - b, IVORY);
    }
    fn pillar(&mut self, x: i32, y: i32, h: i32, l: Light, t: i32, banner: bool) {
        let c = mix(l.night, l.stone, 130);
        self.oval(x, y, 15, 6, INK);
        self.rect(x - 11, y - h, 23, h, c);
        for d in [-8, -3, 2, 7] {
            self.rect(x + d, y - h, 3, h, mix(l.stone, l.lit, 14 + (d + 8) * 3));
            self.rect(x + d, y - h, 1, h, mix(l.stone, l.lit, 85));
        }
        for v in [y - 5, y - 11, y - h + 6, y - h] {
            self.rect(x - 14, v - 3, 29, 5, INK);
            self.rect(x - 13, v - 2, 27, 3, l.stone);
            self.rect(x - 12, v - 3, 25, 1, if v == y - h { GOLD } else { l.lit });
        }
        self.kite(x, y - h - 3, 14, 4, mix(l.lit, l.stone, 66));
        self.torch(x, y - h - 6, if banner { 0xff9443 } else { l.fire }, t);
        if banner {
            self.poly(
                &[
                    (x - 7, y - h + 8),
                    (x + 7, y - h + 8),
                    (x + 7, y - 23),
                    (x, y - 15),
                    (x - 7, y - 23),
                ],
                0x842b3a,
            );
            self.line((x - 6, y - h + 8), (x - 6, y - 23), 0xde7044);
            self.kite(x, y - h + 22, 5, 9, GOLD);
            self.kite(x, y - h + 22, 3, 6, 0x64253b);
            self.kite(x, y - h + 22, 1, 3, IVORY);
        }
    }
    fn parapet(&mut self, l: Light, t: i32) {
        for i in 0..10 {
            let (x, y) = pos(i * 2 + 1, 0);
            let (x, y) = (x + 7, y - 12);
            let col = mix(l.stone, INK, 75);
            self.poly(
                &[
                    (x - 25, y - 18),
                    (x + 25, y - 6),
                    (x + 25, y + 7),
                    (x - 25, y - 5),
                ],
                col,
            );
            self.line((x - 25, y - 19), (x + 25, y - 7), l.lit);
            self.line((x - 25, y - 15), (x + 25, y - 3), BRASS);
            if i % 2 == 1 && i > 1 {
                self.pillar(
                    x - 10,
                    y - 1,
                    if i == 9 {
                        56
                    } else if i == 3 {
                        24
                    } else {
                        26
                    },
                    l,
                    t,
                    i == 9,
                );
            }
        }
        for i in [0, 3, 6, 9] {
            let (x, y) = pos(0, i + 1);
            self.pillar(x - 23, y - 2, if i == 0 { 24 } else { 56 }, l, t, i > 0);
        }
    }
    fn slab(&mut self, x: i32, y: i32, side: i32, l: Light, c: C) {
        let (a, b, d, e) = (
            (x - 8, y - 14),
            (x + 16, y - 8),
            (x + 8, y + 13),
            (x - 16, y + 9),
        );
        if side > 0 {
            let low = mix(l.night, INK, 104);
            for j in (0..26).rev() {
                if side & 1 != 0 {
                    self.line((e.0, e.1 + j), (d.0, d.1 + j), mix(low, c, 106 - j * 4));
                }
                if side & 2 != 0 {
                    self.line((b.0, b.1 + j), (d.0, d.1 + j), mix(low, c, 62 - j * 2));
                }
            }
            self.rect(d.0, d.1, 1, 25, low);
            if side & 1 != 0 {
                for i in [3, 7, 19] {
                    self.line(
                        (e.0, e.1 + i),
                        (d.0, d.1 + i),
                        if i == 7 { BRASS } else { low },
                    );
                }
                self.kite(x - 4, y + 24, 4, 4, INK);
                self.kite(x - 4, y + 24, 2, 2, l.fire);
                self.bloom(x - 4, y + 24, 9, l.fire, 38);
            }
        }
        self.poly(&[a, b, d, e], mix(c, INK, 96));
        self.poly(
            &[
                (x - 8, y - 13),
                (x + 15, y - 7),
                (x + 8, y + 11),
                (x - 15, y + 8),
            ],
            c,
        );
        self.path(&[e, a, b], mix(c, l.lit, 72));
        self.line((e.0 + 2, e.1 - 1), (d.0, d.1 - 1), mix(c, INK, 96));
        self.path(&[b, d, e], mix(l.night, INK, 60));
        for j in 0..26 {
            let seed = hash(x + j, y);
            let dx = seed % 18 - 9;
            let dy = (seed / 28) % 16 - 8;
            let delta = if j % 3 == 0 { l.lit } else { INK };
            self.tint(x + dx, y + dy, delta, (seed % 65) + 12);
            if j % 5 == 0 {
                self.tint(x + dx + 1, y + dy, delta, 45);
            }
        }
    }
    fn wall(&mut self, x: i32, y: i32, l: Light, t: i32, light: bool, region: i64) {
        self.oval(x + 4, y + 4, 15, 6, mix(INK, l.stone, 65));
        for j in 0..3 {
            let y = y - j * 5;
            let r = if j == 2 { 12 } else { 10 };
            self.poly(
                &[
                    (x - r, y - 4),
                    (x + r, y - 4),
                    (x + r, y),
                    (x + 5, y + 5),
                    (x - r, y + 1),
                ],
                INK,
            );
            self.poly(
                &[
                    (x - r + 1, y - 4),
                    (x + 4, y - 1),
                    (x + 4, y + 4),
                    (x - r + 1, y),
                ],
                mix(l.night, l.stone, 130 + j * 34),
            );
            self.poly(
                &[
                    (x + 5, y),
                    (x + r - 1, y - 4),
                    (x + r - 1, y),
                    (x + 5, y + 4),
                ],
                l.night,
            );
            self.poly(
                &[
                    (x - r, y - 5),
                    (x - 5, y - 10),
                    (x + r, y - 6),
                    (x + 5, y - 1),
                ],
                if j == 2 {
                    mix(l.stone, l.lit, 100)
                } else {
                    INK
                },
            );
            self.path(&[(x - r, y - 5), (x - 5, y - 10), (x + r, y - 6)], l.lit);
            self.line((x + 4, y), (x + 4, y + 3), mix(l.lit, l.stone, 80));
        }
        let c = mix(l.stone, l.lit, 30);
        self.kite(x, y - 15, 7, 3, c);
        if light {
            self.rect(x - 3, y - 23, 7, 8, BRASS);
            self.torch(x, y - 23, l.fire, t);
        } else if region == 2 {
            for j in 0..7 {
                let a = x + hash(x + j, y) % 16 - 8;
                let b = y - 15 + hash(y + j, x) % 12;
                self.kite(a, b, 3, 4, 0x1a3730);
                self.kite(a - 1, b - 1, 2, 3, 0x4e9254);
                self.dot(a - 1, b - 3, l.fire);
            }
        } else if region >= 4 {
            for (dx, h) in [(-4, 5), (3, 9), (6, 5)] {
                self.kite(x + dx, y - 14 - h / 2, 3, h, mix(l.sea, l.lit, 92));
                self.line((x + dx, y - 14 - h - h / 2), (x + dx + 1, y - 14), l.lit);
            }
        } else {
            self.kite(x, y - 15, 4, 2, BRASS);
            self.kite(x, y - 15, 2, 1, GOLD);
        }
    }
    fn header(&mut self, w: &World, l: Light, fog: bool) {
        let i = ((w.zone - 1) / 4) as usize;
        let region = if i >= 5 {
            "Sunless Court"
        } else {
            table([1, 3, 5, 6, 8][i])[format!("region{}", i + 1)]["name"]
                .as_str()
                .unwrap()
        };
        self.shade(0, 0, 640, 50, 0x202839, DARK);
        self.rule(1, 49, 638, BRASS);
        self.kite(31, 25, 25, 25, 0x543724);
        self.kite(31, 25, 23, 23, INK);
        self.ring(31, 25, 14, 14, GOLD);
        self.ring(31, 25, 12, 12, BRASS);
        self.star(31, 25, 18, l.fire);
        self.kite(31, 25, 6, 10, INK);
        self.kite(31, 25, 3, 6, IVORY);
        self.text(
            67,
            10,
            &format!("{}   /   {}   /   P{}", w.mode, w.difficulty, w.players),
            1,
            l.fire,
        );
        self.title(67, 24, region, IVORY);
        self.text(
            279,
            10,
            &format!("{}  {:02}", if i == 5 { "RIFT" } else { "ACT" }, i + 1),
            1,
            DIM,
        );
        self.text(279, 28, &w.room(), 1, GOLD);
        self.rect(345, 9, 1, 32, BRASS);
        if let Some(m) = w.enemies.iter().filter(|m| m.boss).min_by_key(|m| m.hp) {
            let hp = m.hp.max(0);
            self.text(365, 12, &m.kind, 1, IVORY);
            self.right(619, 12, &format!("{hp} / {}", m.max_hp), 1, RED);
            self.rect(364, 26, 256, 10, BRASS);
            self.rect(365, 27, 254, 8, INK);
            self.shade(366, 28, (252 * hp / m.max_hp) as i32, 6, 0xff9666, 0xb82542);
            for j in 1..4 {
                self.rect(366 + 63 * j, 28, 1, 6, INK);
            }
            for x in [363, 621] {
                self.kite(x, 31, 3, 6, GOLD);
            }
        } else {
            self.text(
                365,
                10,
                &format!("FOES  {:02}    SLAIN  {:03}", w.enemies.len(), w.kills),
                1,
                IVORY,
            );
            self.text(
                365,
                28,
                &format!("WAVE  {:02}    KEYS   {:02}", w.wave, w.keys),
                1,
                GOLD,
            );
            self.right(621, 10, &format!("T {:05}", w.tick), 1, MINT);
            self.right(621, 28, if fog { "VEILED" } else { "SURVEY" }, 1, DIM);
        }
        if w.hp <= 0 || w.won || w.enemies.is_empty() {
            let label = if w.hp <= 0 {
                "TIDEFALL"
            } else if w.won && w.zone == 21 {
                "ECLIPSE BROKEN"
            } else if w.won {
                "LAMPS RESTORED"
            } else {
                "PASSAGE OPEN"
            };
            self.shade(199, 405, 242, 44, 0x211c2d, DARK);
            for y in [406, 447] {
                self.rule(199, y, 242, GOLD);
            }
            for x in [209, 430] {
                self.star(x, 427, 7, GOLD);
            }
            self.center(320, 420, label, 2, if w.hp <= 0 { RED } else { IVORY });
        }
        let facing = if w.second { "II" } else { "I" };
        self.shade(0, 466, 640, 30, DARK, 0x1d2231);
        self.rule(1, 466, 638, BRASS);
        self.text(
            16,
            478,
            &format!(
                "SECTOR {:02}    X{:02} Y{:02}    {}",
                w.zone,
                w.x,
                w.y,
                if w.running { "RUN" } else { "WALK" }
            ),
            1,
            DIM,
        );
        self.center(
            319,
            478,
            &format!("HAND {facing}   /   BLOCK {}%", w.block()),
            1,
            GOLD,
        );
        let status = if w.buffs.is_empty() {
            format!(
                "ALLIES  {}   /   AURA {}",
                w.minions.len() + (w.merc_hp > 0) as usize,
                w.stat("aura")
            )
        } else {
            w.buffs
                .keys()
                .map(String::as_str)
                .collect::<Vec<_>>()
                .join("  ")
                .chars()
                .take(31)
                .collect()
        };
        self.right(621, 478, &status, 1, l.fire);
    }
    fn on_ground(&mut self, w: &World) {
        let visible: Vec<_> = w
            .loot
            .iter()
            .filter(|v| w.grounds.get(&v.id).is_none_or(|p| p.0 == w.zone))
            .collect();
        let n = visible.len();
        if n == 0 {
            return;
        }
        let rows = n.min(3);
        let y = 448 - rows as i32 * 17;
        self.shade(10, y - 5, 144, rows as i32 * 17 + 20, 0x1e2030, INK);
        self.rule(11, y - 6, 142, BRASS);
        self.text(18, y, &format!("SALVAGE   {n:02}"), 1, GOLD);
        for (j, v) in visible.iter().take(rows).enumerate() {
            let y = y + 16 + j as i32 * 17;
            let col = quality(&v.quality);
            self.kite(22, y + 3, 4, 5, BRASS);
            self.kite(22, y + 3, 2, 3, col);
            self.text(33, y, &format!("{} {}", v.quality, v.base), 1, col);
        }
    }
    pub(super) fn scene(&mut self, w: &World, fog: bool) {
        let l = Light::for_room(w.zone);
        let t = (w.tick % 256) as i32;
        let (px, py) = pos(w.x, w.y);
        self.tide(l, t);
        self.parapet(l, t);
        let seen = |x: i64, y: i64| !fog || w.explored[y as usize] & (1 << x) != 0;
        for j in 0..12 {
            for i in 0..20 {
                let (x, y) = pos(i, j);
                let r = hash(x + w.zone as i32, y);
                let c = mix(l.night, l.stone, 155 + (r % 109));
                let c = if (i + j) % 2 == 0 {
                    mix(c, l.lit, 18)
                } else {
                    c
                };
                self.slab(x, y, (j == 11) as i32 + 2 * (i == 19) as i32, l, c);
                if r % 8 == 0 {
                    self.path(
                        &[(x - 8, y - 6), (x - 3, y - 3), (x - 4, y), (x + 3, y + 5)],
                        mix(c, INK, 155),
                    );
                    self.path(&[(x - 4, y), (x - 9, y + 2)], mix(c, INK, 99));
                }
                if j == 0 || j == 11 || i == 0 || i == 19 {
                    self.kite(x, y, 5, 3, BRASS);
                    self.kite(x, y, 3, 2, l.night);
                    self.dot(x, y, l.fire);
                }
            }
        }
        let (cx, cy) = pos(10, 6);
        for r in [40, 56, 59, 82] {
            self.ring(cx, cy, r, r * 2 / 3, mix(l.lit, l.stone, 97));
        }
        for a in (0..256).step_by(16) {
            self.kite(cx + wave(a, 70), cy + wave(a + 64, 46), 2, 3, GOLD);
        }
        for (i, j) in &w.walls {
            let (x, y) = pos(*i, *j);
            self.wall(x, y, l, t, (*i + *j + w.zone) % 7 == 0, (w.zone - 1) / 4);
        }
        for e in &w.corpses {
            if !seen(e.x, e.y) {
                continue;
            }
            let (x, y) = pos(e.x, e.y);
            self.oval(x, y, 9, 4, 0x582439);
            self.line((x - 5, y + 2), (x + 6, y - 3), 0xbe9774);
            self.line((x - 4, y - 2), (x + 5, y + 2), 0xb18668);
        }
        for v in &w.loot {
            if let Some(&(room, i, j)) = w.grounds.get(&v.id) {
                if room != w.zone || !seen(i, j) {
                    continue;
                }
                let (x, y) = pos(i, j);
                let c = quality(&v.quality);
                self.bloom(x, y, 15, c, 55);
                self.kite(x, y, 4, 6, c);
                self.star(x, y - 8, 3, IVORY);
            }
        }
        if fog {
            for y in 50i32..466 {
                for x in 0i32..640 {
                    let (a, b) = (x - 128, y - 82);
                    let i = (22 * a + 8 * b + 284).div_euclid(568);
                    let j = (24 * b - 5 * a + 284).div_euclid(568);
                    if !(0..20).contains(&i) || !(0..12).contains(&j) {
                        continue;
                    }
                    let d = (x - px).pow(2) + (y - py).pow(2);
                    let roll = wave(t + x / 2 + y, 11) + wave(x / 4 - y + 2 * t, 21);
                    let extra = if seen(i as i64, j as i64) { 0 } else { 85 };
                    self.tint(
                        x,
                        y,
                        mix(l.night, l.sea, 41 + roll),
                        ((d - 3100) / 130 + roll + extra).clamp(0, 220),
                    );
                }
            }
        }
        self.bloom(px, py - 8, 96, l.fire, 34);
        self.ground_magic(w, t);
        let mut figures: Vec<_> = w
            .enemies
            .iter()
            .filter(|m| seen(m.x, m.y))
            .map(|e| (e, false))
            .chain(w.minions.iter().map(|e| (e, true)))
            .collect();
        figures.sort_by_key(|(e, _)| e.y * 22 + e.x * 6);
        let mut crowded = Map::new();
        for (e, f) in figures {
            let (x, y) = pos(e.x, e.y);
            let n = crowded.entry((x, y)).or_insert(0);
            let offset = if x == px && y == py { *n + 1 } else { *n };
            if offset < 4 {
                self.mob(
                    x + [0, 14, -14, 1][offset],
                    y + [0, 6, 6, -13][offset],
                    e,
                    t,
                    f,
                );
            }
            *n += 1;
        }
        for ((x, y), n) in crowded {
            if n > 4 {
                self.text(x + 7, y - 28, &format!("X{n}"), 1, IVORY);
            }
        }
        if w.merc_hp > 0 {
            let hire = Actor {
                kind: w.merc.clone(),
                hp: w.merc_hp,
                max_hp: w.merc_hp.max(300),
                ..Default::default()
            };
            self.mob(px - 20, py + 10, &hire, t, true);
        }
        self.magic(w, t);
        self.hero(px, py, w, 1, false);
        self.on_ground(w);
        self.header(w, l, fog);
    }
}
