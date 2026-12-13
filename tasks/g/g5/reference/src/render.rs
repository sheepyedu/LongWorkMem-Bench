//! CPU rasterizer, 3x5 ink type, hand-drawn lanterns and tidal masonry.
use super::*;
type Ink = u32;
const GOLD: Ink = 0xd4ac67;
const BLUE: Ink = 0x72e0db;
const PEARL: Ink = 0xfde4b0;
const VOID: Ink = 0x0b111e;
const QUALITY: [Ink; 7] = [
    0xe4e0d8, 0x96b0be, 0x508fff, 0xf2d345, 0xd59847, 0x58d894, 0xef7739,
];
struct Canvas(Vec<u8>);
fn mix(a: Ink, b: Ink, f: i64) -> Ink {
    let f = f.clamp(0, 100) as u32;
    let mut c = 0;
    for n in [0, 8, 16] {
        c |= ((((a >> n) & 255) * (100 - f) + ((b >> n) & 255) * f) / 100) << n;
    }
    c
}
fn glyph(c: char) -> u16 {
    match c {
        'A' => 0x2bed,
        'B' => 0x6bae,
        'C' => 0x3923,
        'D' => 0x6b6e,
        'E' => 0x79a7,
        'F' => 0x79a4,
        'G' => 0x396b,
        'H' => 0x5bed,
        'I' => 0x7497,
        'J' => 0x124e,
        'K' => 0x5bad,
        'L' => 0x4927,
        'M' => 0x5fed,
        'N' => 0x5f7d,
        'O' | '0' => 0x2b6a,
        'P' => 0x6ba4,
        'Q' => 0x2b7b,
        'R' => 0x6bad,
        'S' => 0x388e,
        'T' => 0x7492,
        'U' => 0x5b6f,
        'V' => 0x5b6a,
        'W' => 0x5bfd,
        'X' => 0x5aad,
        'Y' => 0x5a92,
        'Z' => 0x72a7,
        '1' => 0x3497,
        '2' => 0x62a7,
        '3' => 0x628e,
        '4' => 0x5bc9,
        '5' => 0x798e,
        '6' => 0x39aa,
        '7' => 0x7292,
        '8' => 0x2aaa,
        '9' => 0x2b8e,
        '-' => 0x01c0,
        '/' => 0x12a4,
        '.' => 2,
        _ => 0,
    }
}
impl Canvas {
    fn dot(&mut self, x: i64, y: i64, c: Ink) {
        if (0..960).contains(&x) && (0..640).contains(&y) {
            let p = ((y * 960 + x) * 3) as usize;
            self.0[p..p + 3].copy_from_slice(&c.to_be_bytes()[1..]);
        }
    }
    fn boxx(&mut self, x: i64, y: i64, w: i64, h: i64, c: Ink) {
        for b in y..y + h {
            for a in x..x + w {
                self.dot(a, b, c);
            }
        }
    }
    fn plate(&mut self, x: i64, y: i64, w: i64, h: i64, c: Ink) {
        self.boxx(x, y, w, h, c);
        self.boxx(x + 1, y + 1, w - 2, h - 2, VOID);
        self.boxx(x + 3, y + 3, w - 6, h - 6, mix(c, VOID, 89));
    }
    fn orb(&mut self, x: i64, y: i64, r: i64, c: Ink, fill: i64) {
        for b in -r..=r {
            for a in -r..=r {
                let d = a * a + b * b;
                if d > r * r {
                    continue;
                }
                let mut tint = if d > (r - 2).pow(2) {
                    GOLD
                } else if d > (r - 6).pow(2) {
                    0x382934
                } else if (r - b) * 50 > fill * r {
                    0x191828
                } else {
                    mix(c, VOID, d * 65 / (r * r))
                };
                if (a + r / 3).pow(2) + (b + r / 2).pow(2) < (r / 5).pow(2) {
                    tint = mix(tint, 0xffffff, 48);
                }
                self.dot(x + a, y + b, tint);
            }
        }
    }
    fn diamond(&mut self, x: i64, y: i64, w: i64, h: i64, c: Ink) {
        for j in -h..=h {
            let i = w * (h - j.abs()) / h;
            self.boxx(x - i, y + j, 2 * i + 1, 1, c);
        }
    }
    fn text(&mut self, x: i64, y: i64, t: &str, s: i64, c: Ink) {
        for (i, ch) in t.to_uppercase().chars().enumerate() {
            for n in 0..15 {
                if (glyph(ch) >> (14 - n)) & 1 == 1 {
                    self.boxx(x + (i as i64 * 4 + n % 3) * s, y + n / 3 * s, s, s, c);
                }
            }
        }
    }
    fn doll(&mut self, x: i64, y: i64, k: i64, c: Ink, horns: bool) {
        self.diamond(x, y + 2 * k, 11 * k, 4 * k, VOID);
        self.boxx(x - 5 * k, y - 5 * k, 3 * k, 7 * k, 0x231e2e);
        self.boxx(x + 2 * k, y - 5 * k, 3 * k, 7 * k, 0x231e2e);
        for j in 0..9 {
            let w = (5 + (j / 3)) * k;
            self.boxx(x - w, y + (j - 12) * k, 2 * w, k, mix(c, VOID, 9 * j));
        }
        for d in [-1, 1] {
            self.diamond(x + d * 6 * k, y - 10 * k, 3 * k, 3 * k, mix(c, GOLD, 50));
            if horns {
                self.boxx(x + d * 4 * k, y - 22 * k, k, 9 * k, c);
            }
        }
        self.diamond(x, y - 16 * k, 5 * k, 6 * k, c);
        self.boxx(x - 3 * k, y - 17 * k, 7 * k, 3 * k, VOID);
        self.boxx(x - 2 * k, y - 16 * k, 4 * k, k, PEARL);
        self.boxx(x + 8 * k, y - 19 * k, k, 19 * k, GOLD);
        self.diamond(x + 8 * k, y - 19 * k, 2 * k, 4 * k, PEARL);
        self.diamond(x, y - 8 * k, 2 * k, 3 * k, PEARL);
    }
}
fn pos(x: i64, y: i64) -> (i64, i64) {
    (262 + 19 * (x - y), 107 + 12 * (x + y))
}
pub fn draw(w: &World, path: &str) -> R<()> {
    let mut p = Canvas(vec![0; 960 * 640 * 3]);
    let tint =
        [0x245463, 0x804636, 0x356256, 0x473a69, 0x335579, 0x66564c][((w.zone - 1) / 4) as usize];
    for y in 0..640 {
        p.boxx(
            0,
            y,
            960,
            1,
            mix(VOID, tint, 5 + (320 - (y - 320).abs()) / 17),
        );
    }
    for i in 0..300 {
        let x = (i * 173 + 61) % 620;
        let y = (i * i * 71 + w.tick / 2) % 480;
        p.dot(x, y, if i % 7 == 0 { GOLD } else { tint });
    }
    for x in 0..20 {
        for y in 0..12 {
            let (u, v) = pos(x, y);
            if y == 11 || x == 19 {
                for a in 1..=16 {
                    p.diamond(u, v + 17 - a, 19, 12, mix(0x080e19, tint, a));
                }
            }
            p.diamond(u, v, 19, 12, mix(tint, VOID, 42));
            p.diamond(u, v - 1, 17, 10, mix(tint, VOID, 7 + (x * 7 + y * 13) % 26));
            if w.walls.contains(&(x, y)) {
                for j in 1..19 {
                    p.diamond(u, v - j, 17, 10, mix(tint, VOID, 74 - j * 2));
                }
                p.diamond(u, v - 19, 17, 10, mix(tint, PEARL, 20));
                p.diamond(u, v - 20, 13, 7, tint);
                if (x + y) % 3 == 0 {
                    p.diamond(u, v - 25, 5, 10, 0xff852d);
                    p.diamond(u, v - 25, 2, 6, PEARL);
                }
            }
        }
    }
    for m in &w.corpses {
        let (x, y) = pos(m.x, m.y);
        p.diamond(x, y, 9, 4, 0x853f3b);
    }
    for m in w.enemies.iter().chain(w.minions.iter()) {
        let (x, y) = pos(m.x, m.y);
        let k = if m.boss { 2 } else { 1 };
        let col = if m.level > 0 { BLUE } else { 0xe36455 };
        if !m.elite.is_empty() || m.boss {
            p.diamond(x, y, 17, 9, GOLD);
            p.diamond(x, y, 15, 7, VOID);
            p.diamond(x + 13, y - 23, 5, 7, BLUE);
            p.diamond(x + 13, y - 23, 2, 4, VOID);
        }
        p.doll(x, y, k, col, m.boss);
        p.boxx(x - 10, y - 24 * k, 20, 2, VOID);
        p.boxx(x - 10, y - 24 * k, 20 * m.hp / m.max_hp.max(1), 2, col);
    }
    let (u, v) = pos(w.x, w.y);
    p.diamond(u, v, 18, 9, BLUE);
    p.diamond(u, v, 15, 7, VOID);
    p.doll(u, v, 2, BLUE, false);
    for fx in &w.effects {
        let (x, y) = pos(fx.x, fx.y);
        p.diamond(x, y - 20, 8, 16, 0xff993b);
        p.diamond(x, y - 20, 3, 9, PEARL);
    }
    p.text(24, 19, "CINDERCRYPT", 4, PEARL);
    p.text(26, 49, &format!("{}  /  {}", w.zone, w.room()), 2, BLUE);
    if let Some(m) = w.enemies.iter().find(|m| m.boss) {
        p.text(316, 23, &m.kind, 2, PEARL);
        p.plate(314, 41, 292, 12, GOLD);
        p.boxx(318, 45, 284 * m.hp / m.max_hp, 4, 0xe25a47);
    }
    for (j, i) in w.loot.iter().take(5).enumerate() {
        let y = 365 + j as i64 * 22;
        p.plate(26, y, 112, 20, GOLD);
        p.text(33, y + 5, &format!("{} {}", i.quality, i.rank), 2, PEARL);
    }
    p.plate(650, 20, 288, 462, GOLD);
    p.text(672, 39, "OUTFITTER", 3, PEARL);
    p.text(672, 66, &w.class, 2, BLUE);
    p.doll(792, 216, 5, BLUE, false);
    for j in 0..6 {
        let x = 673 + j % 2 * 192;
        let y = 91 + j / 2 * 49;
        p.plate(x, y, 48, 43, GOLD);
        p.diamond(x + 24, y + 21, 10 + j, 15, QUALITY[j as usize]);
        p.diamond(x + 24, y + 20, 5, 10, VOID);
    }
    p.text(672, 265, "FIELD PACK", 2, GOLD);
    for j in 0..40 {
        p.plate(674 + j % 10 * 24, 291 + j / 10 * 27, 23, 26, 0x725444);
    }
    for i in w.items.iter().filter(|i| i.slot == "bag") {
        let x = 674 + 24 * i.x;
        let y = 291 + 27 * i.y;
        let c = QUALITY[["plain", "fine", "magic", "rare", "unique", "set", "crafted"]
            .iter()
            .position(|&q| q == i.quality)
            .unwrap_or(0)];
        p.plate(x, y, i.w * 24 - 1, i.h * 27 - 1, c);
        p.diamond(x + 11, y + 12, 6, 9, c);
    }
    p.text(674, 423, &format!("{} GOLD", w.gold), 2, PEARL);
    p.text(
        675,
        450,
        &format!("FCR {}  IAS {}", w.frames("fcr"), w.frames("ias")),
        2,
        BLUE,
    );
    p.plate(18, 498, 924, 125, GOLD);
    for (x, now, max, col) in [
        (98, w.hp, w.max_hp(), 0xed2733),
        (862, w.mp, w.max_mp(), 0x246cff),
    ] {
        p.orb(x, 558, 51, col, now * 100 / max.max(1));
        p.text(x - 18, 554, &now.to_string(), 2, 0xffffff);
    }
    for j in 0..16 {
        let x = 432 + j % 4 * 24;
        let y = 507 + j / 4 * 23;
        p.plate(x, y, 22, 21, GOLD);
        if j / 4 < w.belt[j as usize % 4] {
            p.boxx(x + 9, y + 4, 4, 4, PEARL);
            p.diamond(
                x + 11,
                y + 12,
                6,
                6,
                if j % 4 < 2 { 0xe94148 } else { 0x4388ea },
            );
        }
    }
    p.text(188, 533, "ASH TIDE", 3, GOLD);
    p.text(188, 565, &format!("KILLS {}", w.kills), 2, PEARL);
    p.text(613, 533, &w.difficulty, 3, BLUE);
    p.text(614, 565, &format!("TICK {}", w.tick), 2, PEARL);
    p.plate(178, 602, 604, 12, 0x816645);
    p.boxx(181, 605, w.xp % 600, 6, BLUE);
    let file = fs::File::create(path).map_err(|_| "output")?;
    let mut enc = png::Encoder::new(file, 960, 640);
    enc.set_color(png::ColorType::Rgb);
    enc.write_header()
        .map_err(|_| "png")?
        .write_image_data(&p.0)
        .map_err(|_| "pixels")
}
