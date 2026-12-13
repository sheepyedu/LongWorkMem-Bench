//! 960 x 640 software renderer. Every layer reads the same live simulation.
//! All art, including the lettering, is built from the geometry below.
use super::*;
mod field;
mod glyph;
mod magic;
mod panel;
mod sprites;
type C = u32;
type P = (i32, i32);
const WIDTH: i32 = 960;
const HEIGHT: i32 = 640;
const DARK: C = 0x090f1e;
const GOLD: C = 0xeabb72;
const IVORY: C = 0xffedc0;
const MINT: C = 0x68f2d8;
const DIM: C = 0x99afbf;
const BRASS: C = 0x936340;
const INK: C = 0x090b15;
const RED: C = 0xff6755;
const BLUE: C = 0x6fbaff;
const ELEMENT: [C; 6] = [0xffdea0, 0xff6931, 0x85ebff, 0xb899ff, 0x9ae75f, 0x6afbd4];
const CLASS: [C; 4] = [0x57e6d0, 0x66b7ff, 0xc29aff, 0xff9566];
fn quality(k: &str) -> C {
    match k {
        "magic" => 0x599dff,
        "rare" => 0xffe24e,
        "set" => 0x6ae289,
        "unique" => 0xe5a450,
        "crafted" => 0xff6d27,
        "fine" => 0xb4c6d8,
        _ => 0xede5ce,
    }
}
fn ink(c: C) -> [u8; 3] {
    [(c >> 16) as u8, (c >> 8) as u8, c as u8]
}
#[inline]
fn mix(a: C, b: C, t: i32) -> C {
    let t = t.clamp(0, 256) as u32;
    let s = 256 - t;
    let rb = ((a & 0xff00ff) * s + (b & 0xff00ff) * t) >> 8;
    let g = ((a & 0x00ff00) * s + (b & 0x00ff00) * t) >> 8;
    (rb & 0xff00ff) | (g & 0xff00)
}
fn hash(x: i32, y: i32) -> i32 {
    let mut z = (x as u32).wrapping_mul(0x9e3779b9) ^ (y as u32).wrapping_mul(0x7f4a7c15);
    z ^= z >> 16;
    z = z.wrapping_mul(0x45d9f3b);
    ((z ^ (z >> 13)) & 0xffff) as i32
}
fn wave(q: i32, amp: i32) -> i32 {
    ((q as f32 * std::f32::consts::TAU / 256.).sin() * amp as f32).round() as i32
}

pub struct Canvas {
    pixels: Vec<C>,
    clip: (i32, i32, i32, i32),
}
impl Canvas {
    fn new() -> Self {
        Self {
            pixels: vec![DARK; (WIDTH * HEIGHT) as usize],
            clip: (0, 0, WIDTH, HEIGHT),
        }
    }
    #[inline]
    fn dot(&mut self, x: i32, y: i32, c: C) {
        let (l, t, r, b) = self.clip;
        if x >= l && y >= t && x < r && y < b {
            self.pixels[(x + y * WIDTH) as usize] = c;
        }
    }
    fn sample(&self, x: i32, y: i32) -> C {
        self.pixels[(x.clamp(0, WIDTH - 1) + y.clamp(0, HEIGHT - 1) * WIDTH) as usize]
    }
    fn tint(&mut self, x: i32, y: i32, c: C, t: i32) {
        self.dot(x, y, mix(self.sample(x, y), c, t))
    }
    fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, c: C) {
        let (l, t, r, b) = self.clip;
        let (a, z) = (x.max(l), (x + w).min(r));
        if a >= z {
            return;
        }
        for j in y.max(t)..(y + h).min(b) {
            self.pixels[(a + j * WIDTH) as usize..(z + j * WIDTH) as usize].fill(c)
        }
    }
    fn shade(&mut self, x: i32, y: i32, w: i32, h: i32, a: C, b: C) {
        for j in 0..h {
            self.rect(x, y + j, w, 1, mix(a, b, 256 * j / h.max(1)));
        }
    }
    fn edge(&mut self, x: i32, y: i32, w: i32, h: i32, c: C) {
        self.rect(x, y, w, 1, c);
        self.rect(x, y + h - 1, w, 1, c);
        self.rect(x, y, 1, h, c);
        self.rect(x + w - 1, y, 1, h, c);
    }
    fn line(&mut self, (mut x, mut y): P, (a, b): P, c: C) {
        let (dx, dy) = ((a - x).abs(), -(b - y).abs());
        let mut error = dx + dy;
        loop {
            self.dot(x, y, c);
            if (x, y) == (a, b) {
                break;
            }
            let e2 = 2 * error;
            if e2 >= dy {
                error += dy;
                x += (a - x).signum();
            }
            if e2 <= dx {
                error += dx;
                y += (b - y).signum();
            }
        }
    }
    fn path(&mut self, v: &[P], c: C) {
        for pts in v.windows(2) {
            self.line(pts[0], pts[1], c);
        }
    }
    // Convex scan conversion with integer endpoints.
    fn poly(&mut self, pts: &[P], c: C) {
        let top = pts.iter().map(|v| v.1).min().unwrap().max(self.clip.1);
        let low = pts.iter().map(|v| v.1).max().unwrap().min(self.clip.3 - 1);
        for y in top..=low {
            let (mut a, mut b) = (WIDTH, -1);
            for i in 0..pts.len() {
                let (x0, y0) = pts[i];
                let (x1, y1) = pts[(i + 1) % pts.len()];
                if y < y0.min(y1) || y > y0.max(y1) {
                    continue;
                }
                if y0 == y1 {
                    a = a.min(x0.min(x1));
                    b = b.max(x0.max(x1));
                    continue;
                }
                let x = x0 + (x1 - x0) * (y - y0) / (y1 - y0);
                a = a.min(x);
                b = b.max(x);
            }
            if b >= a {
                self.rect(a, y, b - a + 1, 1, c);
            }
        }
    }
    fn kite(&mut self, x: i32, y: i32, w: i32, h: i32, c: C) {
        for j in -h..=h {
            let q = w * (h - j.abs()) / h.max(1);
            self.rect(x - q, y + j, 2 * q + 1, 1, c);
        }
    }
    fn oval(&mut self, x: i32, y: i32, w: i32, h: i32, c: C) {
        for j in -h..=h {
            let q = (w as f32 * ((h * h - j * j) as f32).sqrt() / h.max(1) as f32) as i32;
            self.rect(x - q, y + j, 2 * q + 1, 1, c);
        }
    }
    fn ring(&mut self, x: i32, y: i32, w: i32, h: i32, c: C) {
        let mut a = (x + w, y);
        for q in (4..=256).step_by(4) {
            let b = (x + wave(q + 64, w), y + wave(q, h));
            self.line(a, b, c);
            a = b;
        }
    }
    fn bloom(&mut self, x: i32, y: i32, r: i32, c: C, strength: i32) {
        let [cr, cg, cb] = ink(c);
        let (l, t, right, bot) = self.clip;
        for b in (y - r).max(t)..=(y + r).min(bot - 1) {
            for a in (x - r).max(l)..=(x + r).min(right - 1) {
                let d = (b - y).pow(2) + (a - x).pow(2);
                if d >= r * r {
                    continue;
                }
                let t = 256 - 256 * d / (r * r);
                let g = ((t * t * strength) >> 16) as u32;
                let p = &mut self.pixels[(a + b * WIDTH) as usize];
                let [red, green, blue] = ink(*p);
                let lit = |v: u8, add: u8| (v as u32 + ((g * add as u32) >> 8)).min(255);
                *p = lit(red, cr) << 16 | lit(green, cg) << 8 | lit(blue, cb);
            }
        }
    }
    fn star(&mut self, x: i32, y: i32, k: i32, c: C) {
        self.kite(x, y, 1, k + 1, c);
        self.kite(x, y, k, 1, c);
        self.dot(x, y, 0xffffff);
    }
    fn rule(&mut self, x: i32, y: i32, w: i32, c: C) {
        self.rect(x, y, w, 1, mix(c, DARK, 104));
        for u in [x, x + w - 1] {
            self.kite(u, y, 2, 2, c);
        }
    }
    fn paint(&mut self, w: &World, fog: bool) {
        self.clip = (0, 0, 640, 496);
        self.scene(w, fog);
        self.clip = (0, 0, WIDTH, HEIGHT);
        self.hud(w);
    }
    pub fn rgb(&self, x: i32, y: i32) -> [u8; 3] {
        ink(self.sample(x, y))
    }
    pub fn frame(w: &World, fog: bool) -> Self {
        let mut canvas = Self::new();
        canvas.paint(w, fog);
        canvas
    }
}
pub fn write(w: &World, path: &str, fog: bool) -> R<()> {
    let frame = Canvas::frame(w, fog);
    let mut bytes = Vec::with_capacity((WIDTH * HEIGHT * 3) as usize);
    for c in frame.pixels {
        bytes.extend_from_slice(&ink(c));
    }
    let mut file = fs::File::create(path).map_err(|_| "output")?;
    let mut stream = png::Encoder::new(&mut file, WIDTH as u32, HEIGHT as u32);
    stream.set_color(png::ColorType::Rgb);
    stream.set_depth(png::BitDepth::Eight);
    stream.set_filter(png::FilterType::Sub);
    let mut writer = stream.write_header().map_err(|_| "png")?;
    writer.write_image_data(&bytes).map_err(|_| "pixels")?;
    writer.finish().map_err(|_| "finish")
}
