//! Animated effects. All positions follow the effect pool and impact log.
use super::{field::pos, *};
use crate::space::Style;
impl Canvas {
    fn sigil(&mut self, x: i32, y: i32, r: i32, c: C, t: i32) {
        let h = (r * 3 / 5).max(2);
        self.ring(x, y, r, h, c);
        self.ring(x, y, r - 3, h - 2, mix(c, INK, 86));
        for i in 0..8 {
            let a = t + i * 32;
            let (u, v) = (x + wave(a, r), y + wave(a + 64, h));
            self.kite(u, v, 2, 4, c);
            self.dot(u, v, 0xffffff);
            self.bloom(u, v, 10, c, 75);
        }
    }
    fn bolt(&mut self, (x, y): P, (u, v): P, c: C, t: i32) {
        let steps = (((x - u).abs() + (y - v).abs()) / 12).clamp(4, 34);
        let mut last = (x, y);
        for i in 1..=steps {
            let q = hash(i + t, x);
            let end = if i == steps {
                (u, v)
            } else {
                (
                    x + (u - x) * i / steps + q % 9 - 4,
                    y + (v - y) * i / steps + q / 9 % 17 - 8,
                )
            };
            self.line((last.0, last.1 - 1), (end.0, end.1 - 1), c);
            self.line(last, end, 0xe9faff);
            self.bloom(end.0, end.1, 12, c, 77);
            if i % 3 == 1 {
                self.path(
                    &[
                        end,
                        (end.0 - 6, end.1 + 7),
                        (end.0 + 2, end.1 + 10),
                        (end.0 - 4, end.1 + 17),
                    ],
                    mix(c, IVORY, 110),
                );
            }
            last = end;
        }
    }
    pub(super) fn ground_magic(&mut self, w: &World, t: i32) {
        for e in &w.effects {
            let (x, y) = pos(e.x, e.y);
            let age = e.ttl as i32;
            match e.kind.as_str() {
                "caldera" => {
                    self.bloom(x, y, 87, 0xff4626, 56);
                    self.sigil(x, y, 57, 0xffaf35, t * 3);
                    if age > 12 {
                        let h = (age - 12) * 13;
                        let p = x - h / 2;
                        for n in 0..28 {
                            let z = hash(n, x);
                            let k = z % 72;
                            self.line(
                                (p + n - 14, y - h),
                                (p + n - 14 - k / 2, y - h - k),
                                mix(0xe93617, 0xffe654, (14 - (n - 14).abs()) * 16),
                            );
                        }
                        self.oval(p, y - h, 14, 14, 0xffc44a);
                        self.oval(p, y - h, 11, 11, 0x632437);
                        self.bloom(p, y - h, 38, 0xff6e17, 110);
                    } else {
                        for i in 0..40 {
                            let a = i * 256 / 40;
                            let u = x + wave(a, 50);
                            let v = y + wave(a + 64, 29);
                            let h = hash(i, t) % 20 + 9;
                            self.poly(
                                &[(u - 4, v), (u + wave(a + 4 * t, 5), v - h), (u + 4, v)],
                                0xed4921,
                            );
                            self.kite(u, v - 4, 3, h / 3, 0xffbd48);
                            self.bloom(u, v - 6, 13, 0xff6f0b, 63);
                            self.dot(u, v - h - 4, IVORY);
                        }
                    }
                }
                "sleet" | "shards" => {
                    let shards = e.kind == "shards";
                    self.bloom(x, y, if shards { 24 } else { 74 }, ELEMENT[2], 47);
                    if !shards {
                        self.sigil(x, y, 49, 0x68dcff, t);
                    }
                    for j in 0..if shards { 4 } else { 28 } {
                        let q = hash(x + j, y);
                        let u = x + q % 101 - 50;
                        let v = y + (q / 101) % 57 - 28 - (age * 7 + j * 19) % 55;
                        let (a, b) = if shards {
                            (
                                x + wave(t * 6 + j * 64, 9),
                                y + wave(t * 6 + j * 64 + 64, 7),
                            )
                        } else {
                            (u, v)
                        };
                        self.line((a, b), (a + 7, b - 17), 0x63aadd);
                        self.poly(
                            &[(a, b + 4), (a - 2, b - 5), (a + 3, b - 10), (a + 3, b - 4)],
                            0x8cecff,
                        );
                        self.line((a, b + 3), (a + 2, b - 9), 0xe9fdff);
                        self.bloom(a, b, 10, BLUE, 90);
                    }
                }
                "orbit" => {
                    self.sigil(x, y, 33, GOLD, 4 * t);
                    let mut last = (x, y);
                    for a in 0..56 {
                        let r = 10 + a * 3 / 4;
                        let u = x + wave(a * 5 + t * 14, r);
                        let v = y - 12 + wave(a * 5 + 64 + t * 14, r * 3 / 5);
                        self.line(last, (u, v), mix(MINT, IVORY, 3 * a));
                        last = (u, v);
                        if a % 5 == 0 {
                            self.bloom(u, v, 12, MINT, 72);
                        }
                    }
                    self.star(last.0, last.1, 9, IVORY);
                }
                "snare" => {
                    self.sigil(x, y, 48, 0x93db78, t);
                    self.bloom(x, y, 44, 0x69cb65, 41);
                }
                _ => {}
            }
        }
        for f in &w.flashes {
            let (x, y) = pos(f.at.0, f.at.1);
            let age = (w.tick - f.start) as i32;
            let c = ELEMENT[f.kind];
            match f.style {
                Style::Nova
                | Style::Wave
                | Style::Oath
                | Style::Mend
                | Style::Mist
                | Style::Frost
                | Style::Root => {
                    let r = 19 + age * 4;
                    self.sigil(x, y, r, c, 3 * t);
                    if matches!(
                        f.style,
                        Style::Nova | Style::Mist | Style::Frost | Style::Root
                    ) {
                        for j in 0..26 {
                            let a = j * 256 / 26;
                            let x = x + wave(a, r - 6);
                            let y = y + wave(a + 64, r / 2);
                            self.kite(x, y, 3, hash(x, t) % 10 + 4, c);
                            self.bloom(x, y, 13, c, 75);
                        }
                    } else {
                        self.bloom(x, y, 42, c, 65);
                    }
                }
                _ => {}
            }
        }
    }
    pub(super) fn magic(&mut self, w: &World, t: i32) {
        let mut impacts = Map::<P, (i64, i32, C)>::new();
        for f in w.flashes.iter().rev() {
            let (x, y) = pos(f.at.0, f.at.1);
            let y = y - 9;
            let (a, b) = pos(f.from.0, f.from.1);
            let b = b - 12;
            let age = (w.tick - f.start) as i32;
            let c = ELEMENT[f.kind];
            match f.style {
                Style::Bolt => self.bolt((a, b), (x, y), c, t),
                Style::Blink | Style::Beam | Style::Arrow => {
                    let light = matches!(f.style, Style::Arrow);
                    let steps = (((x - a).abs() + (y - b).abs()) / 5).max(2);
                    if !matches!(f.style, Style::Blink) {
                        self.line((a, b), (x, y), mix(c, IVORY, 108));
                        if !light {
                            self.line((a, b + 1), (x, y + 1), c);
                        }
                    }
                    for i in 0..steps {
                        let u = a + (x - a) * i / steps;
                        let v = b + (y - b) * i / steps;
                        if !light || i % 3 == 0 {
                            self.bloom(u, v, if light { 6 } else { 11 }, c, 42);
                        }
                        if !light && i % 3 == 0 {
                            self.star(u, v + wave(t * 6 + i * 12, 7), 2, c);
                        }
                    }
                    self.star(x, y, 6, IVORY);
                }
                Style::Strike => {
                    self.path(&[(x - 11, y + 6), (x + 5, y - 10), (x + 12, y - 14)], c);
                    self.star(x, y, 4, IVORY);
                }
                Style::Hit if f.value > 0 => {
                    let v = impacts.entry((x, y + 9)).or_insert((0, age, c));
                    v.0 += f.value;
                    if age <= 4 && v.0 == f.value {
                        self.bloom(x, y, 13, c, 60);
                        for i in 0..5 {
                            let q = i * 51 + t * 5;
                            self.dot(
                                x + wave(q, 5 + age * 2),
                                y + wave(q + 64, 5 + age * 2),
                                IVORY,
                            );
                        }
                    }
                }
                _ => {}
            }
        }

        // Each impact cell gets one total for the last half second. Reserve
        // bars, immunity marks and live silhouettes before finding clear text.
        let mut avoid = Vec::<(i32, i32, i32, i32)>::new();
        for e in w.enemies.iter().chain(w.minions.iter()) {
            let (x, y) = pos(e.x, e.y);
            let (r, h) = if e.boss && w.zone < 21 {
                (27, 61)
            } else if e.boss {
                (15, 37)
            } else {
                (11, 28)
            };
            avoid.push((x - r, y - h, x + r, y + 3));
        }
        let (x, y) = pos(w.x, w.y);
        avoid.push((x - 16, y - 35, x + 16, y + 6));
        if w.merc_hp > 0 {
            avoid.push((x - 32, y - 17, x - 9, y + 13));
        }
        let mut entries: Vec<_> = impacts.into_iter().collect();
        entries.sort_by_key(|e| e.1 .1);
        for ((x, y), (amount, age, col)) in entries.into_iter().take(10) {
            let text = amount.to_string();
            let r = glyph::width(&text, 1) / 2 + 2;
            let offsets = [
                (0, 0),
                (0, -11),
                (-18, -6),
                (18, -6),
                (0, -22),
                (-20, -19),
                (20, -19),
                (0, -34),
                (0, -44),
            ];
            for (dx, dy) in offsets {
                let u = x + dx;
                let v = y - 37 - age + dy;
                if v < 54
                    || avoid
                        .iter()
                        .any(|&(l, t, h, b)| u + r >= l && u - r <= h && v + 8 >= t && v - 2 <= b)
                {
                    continue;
                }
                avoid.push((u - r, v - 2, u + r, v + 8));
                for (i, j) in [(0, 1), (0, -1), (-1, 0), (1, 0)] {
                    self.center(u + i, v + j, &text, 1, INK);
                }
                self.center(u, v, &text, 1, mix(col, IVORY, 164));
                break;
            }
        }
    }
}
