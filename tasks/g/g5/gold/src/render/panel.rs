//! Instrument panel, equipment icons and the two glass gauges.
use super::*;
impl Canvas {
    fn chamfer(&mut self, x: i32, y: i32, w: i32, h: i32, c: C) {
        self.shade(x, y, w, h, mix(c, INK, 187), mix(c, INK, 235));
        self.edge(x, y, w, h, mix(c, INK, 43));
        self.edge(x + 2, y + 2, w - 4, h - 4, mix(c, INK, 173));
        for i in [x, x + w - 1] {
            for j in [y, y + h - 1] {
                self.kite(i, j, 1, 1, mix(c, IVORY, 67));
            }
        }
    }
    fn icon(&mut self, x: i32, y: i32, base: &str, c: C, lit: bool) {
        let a = if lit { mix(c, IVORY, 170) } else { c };
        let b = mix(c, INK, 120);
        let metal = if lit { GOLD } else { b };
        if lit {
            self.bloom(x, y, 13, c, 29);
        }
        match base {
            "helm" => {
                self.oval(x, y - 1, 7, 8, b);
                self.path(
                    &[
                        (x - 6, y + 7),
                        (x - 6, y - 4),
                        (x - 3, y - 7),
                        (x + 3, y - 7),
                        (x + 6, y - 4),
                        (x + 6, y + 7),
                    ],
                    a,
                );
                self.rect(x - 5, y, 11, 3, INK);
                self.rect(x - 1, y - 7, 3, 12, c);
                self.rect(x - 7, y - 2, 15, 2, metal);
                self.kite(x, y - 4, 2, 4, a);
                self.rect(x - 5, y + 1, 3, 1, c);
                self.rect(x + 3, y + 1, 2, 1, c);
            }
            "shield" => {
                self.poly(
                    &[
                        (x - 8, y - 6),
                        (x, y - 9),
                        (x + 8, y - 6),
                        (x + 7, y + 3),
                        (x, y + 10),
                        (x - 7, y + 3),
                    ],
                    metal,
                );
                self.poly(
                    &[
                        (x - 6, y - 5),
                        (x, y - 7),
                        (x + 6, y - 5),
                        (x + 5, y + 3),
                        (x, y + 8),
                        (x - 5, y + 3),
                    ],
                    b,
                );
                self.kite(x, y - 1, 4, 6, c);
                self.kite(x, y - 1, 2, 3, a);
            }
            "coat" => {
                for s in [-1, 1] {
                    self.poly(
                        &[
                            (x, y - 4),
                            (x + s * 6, y - 8),
                            (x + s * 10, y - 3),
                            (x + s * 5, y),
                            (x + s * 6, y + 7),
                            (x, y + 9),
                        ],
                        if s == 1 { b } else { c },
                    );
                    self.path(
                        &[
                            (x, y - 4),
                            (x + s * 6, y - 8),
                            (x + s * 10, y - 3),
                            (x + s * 6, y - 2),
                        ],
                        a,
                    );
                    self.line((x, y + 2), (x + 5 * s, y - 2), metal);
                }
                self.rect(x - 6, y + 4, 13, 2, metal);
                self.kite(x, y, 2, 4, a);
            }
            "charm" | "ore" => {
                self.ring(x, y - 6, 3, 4, metal);
                self.kite(x, y + 2, 7, 8, metal);
                self.kite(x, y + 2, 6, 7, b);
                self.kite(x, y, 4, 5, c);
                self.kite(x - 1, y - 2, 2, 3, a);
                self.dot(x + 2, y + 4, a);
            }
            "bow" => {
                self.path(
                    &[
                        (x - 9, y - 9),
                        (x - 6, y - 4),
                        (x + 1, y - 4),
                        (x + 4, y - 1),
                        (x + 4, y + 6),
                        (x + 9, y + 9),
                    ],
                    a,
                );
                self.line((x - 8, y - 8), (x + 8, y + 8), b);
                self.line((x - 8, y + 8), (x + 8, y - 8), c);
                self.kite(x + 7, y - 7, 2, 2, metal);
            }
            _ => {
                self.line((x - 8, y + 9), (x + 7, y - 6), metal);
                self.line((x - 9, y + 8), (x + 6, y - 7), b);
                if base == "polearm" {
                    self.poly(
                        &[
                            (x - 2, y - 9),
                            (x + 5, y - 6),
                            (x + 9, y + 1),
                            (x + 2, y - 1),
                        ],
                        c,
                    );
                    self.line((x - 2, y - 9), (x + 3, y - 2), a);
                } else {
                    let r = if base == "blade" { 3 } else { -3 };
                    self.poly(
                        &[
                            (x + 9, y - 9),
                            (x - r - 2, y + r - 2),
                            (x - r + 2, y + r + 2),
                        ],
                        c,
                    );
                    self.line((x - r, y + r), (x + 9, y - 9), a);
                }
                self.line((x - 9, y), (x, y + 9), metal);
                self.kite(x - 5, y + 5, 2, 2, a);
            }
        }
    }
    fn equipment(&mut self, w: &World) {
        let k = CLASSES.iter().position(|c| *c == w.class).unwrap_or(0);
        let col = CLASS[k];
        self.shade(640, 0, 320, 496, 0x1e293c, 0x111427);
        self.rect(640, 0, 4, 496, BRASS);
        self.rect(641, 0, 1, 496, GOLD);
        self.edge(648, 4, 307, 487, 0x684c39);
        for y in [8, 48, 250, 409, 487] {
            for x in [642, 951] {
                self.kite(x, y, 5, 6, BRASS);
                self.kite(x, y, 2, 3, GOLD);
            }
        }
        self.text(662, 14, "C I N D E R C R Y P T", 1, GOLD);
        self.title(662, 28, &w.class, IVORY);
        self.right(939, 14, "TRAINING", 1, DIM);
        self.right(939, 28, &format!("+{}", w.xp / 50 - w.trained), 2, col);
        self.rule(660, 51, 280, BRASS);
        self.bloom(800, 127, 78, col, 14);
        self.hero(800, 179, w, 4, true);
        for (j, (slot, title, shape)) in [
            ("head", "HEAD", "helm"),
            ("body", "COAT", "coat"),
            ("guard", "GUARD", "shield"),
            ("hand", "MAIN", "blade"),
            ("off", "ALT", "bow"),
            ("merc_hand", "ALLY", "spear"),
        ]
        .iter()
        .enumerate()
        {
            let x = if j < 3 { 689 } else { 911 };
            let y = 79 + (j as i32 % 3) * 46;
            let item = w.items.iter().find(|v| v.slot == *slot);
            let c = item.map(|i| quality(&i.quality)).unwrap_or(0x536176);
            self.chamfer(x - 16, y - 16, 33, 33, c);
            self.icon(
                x,
                y,
                item.map(|i| i.base.as_str()).unwrap_or(shape),
                c,
                item.is_some(),
            );
            let active = (*slot == "hand" && !w.second) || (*slot == "off" && w.second);
            let shade = if active { IVORY } else { DIM };
            if j < 3 {
                self.text(x + 22, y - 3, title, 1, shade);
            } else {
                self.right(x - 22, y - 3, title, 1, shade);
            }
            if active {
                self.kite(x + 22, y, 2, 5, col);
            }
        }
        self.rule(660, 197, 280, BRASS);
        for (j, (label, value)) in [
            ("DEF", if w.running { 0 } else { 100 + w.stat("armor") }),
            ("PWR", 96 + w.stat("power") + w.xp / 30),
            ("CAST", w.frames("fcr")),
            ("ATK", w.frames("ias")),
        ]
        .iter()
        .enumerate()
        {
            let x = 691 + 72 * j as i32;
            self.center(x, 208, label, 1, DIM);
            self.center(
                x,
                222,
                &value.to_string(),
                if value.abs() > 99999 { 1 } else { 2 },
                if j > 1 { col } else { IVORY },
            );
            if j != 3 {
                self.rect(x + 36, 210, 1, 26, 0x3a3d4a);
            }
        }
        self.rule(660, 247, 280, BRASS);
        self.text(661, 259, "SATCHEL", 1, GOLD);
        let count = w
            .items
            .iter()
            .filter(|i| i.slot == "bag")
            .map(|i| i.w * i.h)
            .sum::<i64>();
        self.right(939, 259, &format!("{} / 40", count), 1, DIM);
        self.rect(660, 276, 282, 114, INK);
        for j in 0..4 {
            for i in 0..10 {
                let (x, y) = (661 + 28 * i, 277 + 28 * j);
                self.rect(x, y, 27, 27, 0x131b2c);
                self.edge(x, y, 27, 27, 0x2b3445);
                self.kite(x + 13, y + 13, 2, 2, 0x273045);
            }
        }
        for i in w.items.iter().filter(|i| i.slot == "bag") {
            let (x, y) = (661 + 28 * i.x as i32, 277 + 28 * i.y as i32);
            let (a, b) = (28 * i.w as i32 - 1, 28 * i.h as i32 - 1);
            let c = quality(&i.quality);
            self.chamfer(x + 1, y + 1, a - 2, b - 2, c);
            if b > 36 {
                self.rule(x + a / 2 - 6, y + 8, 13, c);
                self.kite(x + a / 2, y + b - 9, 2, 4, c);
            }
            self.icon(x + a / 2, y + b / 2, &i.base, c, true);
            for n in 0..i.sockets {
                self.kite(
                    x + a / 2 + 4 * n as i32 - 2 * (i.sockets as i32 - 1),
                    y + b - 4,
                    1,
                    1,
                    if n < i.runes.len() { IVORY } else { INK },
                );
            }
        }
        self.rule(661, 403, 279, BRASS);
        self.text(662, 417, "HIRELING", 1, DIM);
        self.text(
            662,
            432,
            if w.merc.is_empty() { "NONE" } else { &w.merc },
            2,
            IVORY,
        );
        if !w.merc.is_empty() {
            self.rect(662, 455, 93, 5, INK);
            self.rect(663, 456, (w.merc_hp * 91 / 300) as i32, 3, MINT);
            self.text(662, 469, &format!("HP  {}", w.merc_hp), 1, DIM);
        }
        for (i, slot) in ["merc_head", "merc_body", "merc_hand"].iter().enumerate() {
            if let Some(v) = w.items.iter().find(|v| v.slot == *slot) {
                let c = quality(&v.quality);
                let x = 766 + 27 * i as i32;
                self.chamfer(x, 427, 25, 25, c);
                self.icon(x + 12, 439, &v.base, c, true);
            }
        }
        self.right(938, 417, "GOLD", 1, GOLD);
        self.right(
            938,
            432,
            &w.gold.to_string(),
            if w.gold <= 999999 { 2 } else { 1 },
            IVORY,
        );
        self.right(
            938,
            469,
            &format!(
                "STASH  {}",
                w.items.iter().filter(|i| i.slot == "stash").count()
            ),
            1,
            DIM,
        );
    }
    fn globe(&mut self, x: i32, y: i32, v: i64, max: i64, red: bool, t: i32) {
        let (lo, mid, hi) = if red {
            (0x500f29, 0xcf1f32, 0xff7850)
        } else {
            (0x101b63, 0x174fc6, 0x51d6ff)
        };
        self.bloom(x, y, 65, mid, 36);
        self.oval(x, y, 51, 51, INK);
        for (r, c) in [(50, BRASS), (49, GOLD), (46, 0x745138), (44, 0x352c3b)] {
            self.ring(x, y, r, r, c);
        }
        for i in (0..256).step_by(16) {
            self.kite(x + wave(i, 48), y + wave(i + 64, 48), 1, 1, IVORY);
        }
        let high = 42 - (84 * v / max) as i32;
        for j in -42..=42 {
            for i in -42..=42 {
                let d = i * i + j * j;
                if d > 42 * 42 {
                    continue;
                }
                let f = high + wave(i * 4 + t * 4, 2) + wave(i * 8 - t * 6, 1);
                let mut c = if j >= f {
                    let a = mix(hi, mid, (j - f) * 9);
                    if j == f {
                        mix(hi, IVORY, 130)
                    } else {
                        mix(a, lo, d / 9)
                    }
                } else {
                    mix(DARK, 0x3c4057, (42 - j) * 2)
                };
                if d > 38 * 38 {
                    c = mix(c, hi, (d - 38 * 38) / 3);
                }
                let shine = (i + 17).pow(2) + (j + 22).pow(2);
                if shine < 170 {
                    c = mix(c, 0xfff9ed, 185 - shine);
                }
                self.dot(x + i, y + j, c);
            }
        }
        self.oval(x - 16, y - 24, 4, 3, 0xffede4);
        self.dot(x - 24, y - 16, IVORY);
        for s in [-1, 1] {
            self.kite(x + s * 49, y, 9, 14, BRASS);
            self.kite(x + s * 49, y, 7, 12, GOLD);
            self.kite(x + s * 49, y, 5, 10, INK);
            self.kite(x + s * 49, y, 3, 6, hi);
        }
        self.center(x, y + 56, &format!("{v} / {max}"), 1, IVORY);
    }
    fn belt(&mut self, w: &World) {
        self.edge(422, 504, 116, 108, BRASS);
        for j in 0..4 {
            for i in 0..4 {
                let (x, y) = (438 + 28 * i, 519 + 26 * j);
                let c = if i < 2 { 0xf53440 } else { 0x3086ff };
                self.chamfer(x - 12, y - 12, 25, 24, 0x786048);
                if w.belt[i as usize] < 4 - j as i64 {
                    continue;
                }
                self.rect(x - 2, y - 8, 5, 7, 0x9da8b3);
                self.rect(x - 3, y - 8, 7, 2, GOLD);
                self.oval(x, y + 2, 7, 7, 0x91acbb);
                self.oval(x, y + 2, 6, 6, mix(c, DARK, 98));
                self.oval(x, y + 3, 5, 4, c);
                self.rect(x - 4, y + 1, 9, 1, mix(c, IVORY, 87));
                self.rect(x - 4, y - 2, 2, 3, 0xfff7dd);
                self.dot(x + 2, y + 5, IVORY);
            }
        }
    }
    fn hotkey(&mut self, x: i32, y: i32, j: usize, w: &World) {
        let d = &w.school()[j];
        let name = strv(d, "name");
        let c = ELEMENT[ELEMENTS
            .iter()
            .position(|v| *v == d["element"])
            .unwrap_or(0)];
        let on = w.buffs.contains_key(name);
        self.chamfer(
            x - 19,
            y - 19,
            39,
            39,
            if on { IVORY } else { mix(c, BRASS, 92) },
        );
        if on {
            self.edge(x - 16, y - 16, 33, 33, c);
        }
        self.bloom(x, y, 16, c, 34);
        match j {
            0 => self.icon(x, y, "blade", c, true),
            1 | 7 => {
                self.ring(x, y, 10, 10, c);
                for k in 0..3 {
                    self.kite(x + wave(k * 85, 10), y + wave(k * 85 + 64, 10), 2, 3, IVORY);
                }
                self.star(x, y, if j == 1 { 5 } else { 9 }, c);
            }
            2 => self.icon(x, y, "shield", c, true),
            3 => {
                for i in -1..=1 {
                    self.line((x - 9, y + i * 6), (x + 9, y), c);
                }
                self.star(x + 6, y, 5, IVORY);
            }
            4 => {
                for i in -1..=1 {
                    self.kite(x + i * 6, y + i.abs() * 3, 3, 10 - i.abs() * 3, c);
                }
                self.kite(x, y + 3, 2, 6, IVORY);
            }
            5 => {
                self.poly(
                    &[
                        (x + 2, y - 12),
                        (x + 8, y - 12),
                        (x - 4, y + 2),
                        (x - 9, y + 2),
                    ],
                    c,
                );
                self.poly(&[(x + 9, y - 2), (x + 3, y - 2), (x - 6, y + 12)], c);
                self.rect(x - 5, y - 2, 9, 4, IVORY);
            }
            6 => {
                self.ring(x, y, 11, 8, c);
                self.ring(x, y, 8, 6, c);
                self.kite(x, y, 2, 4, IVORY);
            }
            _ => self.icon(x, y, "charm", c, true),
        }
        self.center(
            x,
            y - 34,
            &format!("{}  +{}", j + 1, w.level(name)),
            1,
            if on { MINT } else { DIM },
        );
        self.center(x, y + 28, name, 1, if on { MINT } else { IVORY });
    }
    pub(super) fn hud(&mut self, w: &World) {
        self.equipment(w);
        self.shade(0, 496, 960, 144, 0x202a3c, DARK);
        self.rect(0, 496, 960, 4, BRASS);
        self.rect(0, 497, 960, 1, GOLD);
        self.rect(0, 501, 960, 1, INK);
        for x in [126, 412, 548, 834] {
            self.rect(x, 515, 1, 88, BRASS);
            for y in [515, 603] {
                self.kite(x, y, 3, 4, GOLD);
            }
        }
        self.globe(63, 559, w.hp, w.max_hp(), true, (w.tick % 256) as i32);
        self.globe(897, 559, w.mp, w.max_mp(), false, (w.tick % 256) as i32);
        self.belt(w);
        for j in 0..9 {
            let x = if j < 5 {
                157 + 56 * j
            } else {
                582 + 68 * (j - 5)
            };
            self.hotkey(x, 557, j as usize, w);
        }
        self.text(142, 617, &format!("XP {:05}", w.xp), 1, GOLD);
        self.rect(212, 616, 515, 8, BRASS);
        self.rect(213, 617, 513, 6, INK);
        self.shade(214, 618, (w.xp % 50 * 511 / 50) as i32, 4, IVORY, 0xda832e);
        for j in 1..10 {
            self.rect(214 + j * 51, 618, 1, 4, INK);
        }
        self.right(
            817,
            617,
            &if w.lock > 0 {
                format!("RECOVER {:02}", w.lock)
            } else {
                "READY".into()
            },
            1,
            MINT,
        );
    }
}
