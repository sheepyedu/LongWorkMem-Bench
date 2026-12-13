//! Small cut-paper silhouettes with individual palettes. Actors share a
//! pivot at the feet. All highlighted equipment is drawn from the live loadout.
use super::*;

const COURIER: &[&str] = &[
    "   bCcccmmmmmAAmm    ",
    "    bCccMMMMAAMMm    ",
    "      bCcaAaAAam     ",
    "         agGGg       ",
    "        agbWWbg      ",
    "       abgAAAgba     ",
    "       abggGggba     ",
    "       abXxxxXba     ",
    "        aWWXWWa      ",
    "     gggaXxGxXaggg   ",
    "    aWYggabgbaggYWa  ",
    "   aGGGYYgxAxgYYGGGa ",
    "   abbggbCXWXCbggbba ",
    "    aabBbggAggbBbaa  ",
    "    aGCcCggGggCcCGa  ",
    "   aggbXccgYgccXbgga ",
    "   axbaXbgGGGgbXabxa ",
    "   aBBaabXgXgXbaaBBa ",
    "    aaCcgXcCcXgcCaa  ",
    "     ccggxcCcxxggc   ",
    "    mccabXcWcXbacc   ",
    "   mccaggbxCxbggaac  ",
    "   mc abbaaxaabba c  ",
    "     aBBba   abBBa   ",
    "     aaaa     aaaa   ",
];
const HOOD: &[&str] = &[
    "          Aa         ",
    "         CWAa        ",
    "        CWCAaa       ",
    "       CWWCcCaa      ",
    "      CCACccmcaa     ",
    "      CAGGGGGACa     ",
    "     CAgXxxxXgACa    ",
    "     CgxWWxWWxgCa    ",
    "     AacXxxxXcaAa    ",
    "    CcmaagGgaamcCa   ",
    "    gYgaXGAGXagYga   ",
    "   agGbcXAWAXcbGga   ",
    "   aCbCcXxGxXcCbCa   ",
    "   aAcmcXxgxXcmcAa   ",
    "   aggaabbgbbaagga   ",
    "   abxaabgggbaaxba   ",
    "   abacggbAbggcaba   ",
    "    acCmxXgXxmCca    ",
    "    cCAxXAgAXxACca   ",
    "   ccAgxXCgCXxgAca   ",
    "  mcAgbxXCACXxbgAcm  ",
    " mcAgcxabxCxbaxcgAcm ",
    "mccmx abba aabb axccm",
    "cm   aBBba   abBBa  m",
    "     aaaa     aaaa   ",
];
const WING: &[&str] = &[
    "X                 X",
    "Xa  X         X  aX",
    "XCb ab       ba bCX",
    "XWCcXb  aBa  bXcCWX",
    " XAccCbaGYGabCccAX ",
    " XCbbCmXbGbXmCbbCX ",
    "  aXcCXWAXAWXCcXa  ",
    "   abXagGXGgaXba   ",
    "  acCaaXbAbXaaCca  ",
    " aXcm  aGCga  mcXa ",
    " Xa    cAaAc    aX ",
    "      ca c ac      ",
    "     m   a   m     ",
];
const CRAB: &[&str] = &[
    " C  c         c  C ",
    " ACaC  Cc cC  CaCA ",
    " CWCa agGgGga aCWC ",
    " bCbaCcGGGGGcCabbC ",
    "  acCXgXbGbXgXCca  ",
    "   aXabWWXWWbaXa   ",
    " accCAaxGXGxaACcca ",
    " aXaXcgbGcGbgcXaXa ",
    "caa caXbbbbbXac aac",
    "a  ab  aaaaa  ba  a",
    "   a           a   ",
];
const MOTE: &[&str] = &[
    "       C      ",
    "    c CWA     ",
    "     cCCA  c  ",
    "    aGgGgGa   ",
    "   abXXgXXba  ",
    "  abXWWXWWXba ",
    "   acXXgXXca  ",
    "  aggcxAxcgga ",
    "  aXaXcWcXaXa ",
    " aCXabcAcbaXCa",
    " aa accCcca aa",
    "   cCmaXamCc  ",
    "  mcm  c  mcm ",
    "  c   c    m  ",
    "     m        ",
];
const SKELETON: &[&str] = &[
    "     aaaaa    ",
    "    aWWYYYa   ",
    "    aYYYYga   ",
    "    aCaxaCa   ",
    "     aYgYa    ",
    "    gXaaaxg   ",
    "   gYgYgYgYg  ",
    "   Y aaga  Y  ",
    "   g YgYg  g  ",
    "   Y bbgb  Y  ",
    "   a gYgYg a  ",
    "    aY  Ya    ",
    "     g  g     ",
    "    aYa aYa   ",
];
const BEAST: &[&str] = &[
    "   g             g   ",
    "  ag    g   g    ga  ",
    "  gYa   G   G   aYg  ",
    "  agYa agGYGga aYga  ",
    "   agggYcGYGcYggga   ",
    "    abgGCcCcCGgba    ",
    "    aCXbGAAAGbXCa    ",
    "   aCCXWWXgXWWXCCa   ",
    "   acAXXbXGXbXXAca   ",
    "    ggYaaaCaaaYgg    ",
    "  agGacYGxCxGYcaGga  ",
    " agYgCbGGAWAGGbCgYga ",
    "aGgcCbaGGACAGGabCcgGa",
    "abccAcaabgAgbaacAccba",
    " aGGgcCaxgggxaCcgGGa ",
    " acCcxagbXGXbgaXcCca ",
    " aabxaXgacWcagXaxbaa ",
    "  aXaaagcXAXcgaaaXa  ",
    " acac abggaggba caca ",
    " c    axacccaXa    c ",
    "      agx c xga      ",
    "     aaba c abaa     ",
    "         m           ",
];

impl Canvas {
    fn stamp(&mut self, x: i32, bottom: i32, scale: i32, pattern: &[&str], accent: C, metal: C) {
        let x0 = x - (pattern[0].len() as i32 * scale) / 2;
        let y0 = bottom - pattern.len() as i32 * scale;
        let metal_lit = mix(metal, IVORY, 145);
        let dull = mix(metal, 0x271727, 124);
        let bright = mix(accent, 0xffffff, 114);
        let mid = mix(accent, 0x161327, 100);
        let low = mix(accent, 0x100f20, 177);
        for (j, row) in pattern.iter().enumerate() {
            for (i, byte) in row.bytes().enumerate() {
                let c = match byte {
                    b'a' => INK,
                    b'x' => 0x251e34,
                    b'X' => 0x131526,
                    b'b' => 0x3c4055,
                    b'B' => 0x7d7b84,
                    b'm' => low,
                    b'c' => mid,
                    b'C' => accent,
                    b'M' => bright,
                    b'A' => bright,
                    b'W' => 0xfff7dc,
                    b'g' => dull,
                    b'G' => metal,
                    b'Y' => metal_lit,
                    _ => continue,
                };
                let (a, b) = (x0 + i as i32 * scale, y0 + j as i32 * scale);
                self.rect(a, b, scale, scale, c);
                if scale >= 4 && matches!(byte, b'G' | b'C' | b'Y' | b'A') {
                    self.rect(a, b, scale, 1, mix(c, IVORY, 56));
                    self.rect(a, b + scale - 1, scale, 1, mix(c, INK, 44));
                }
            }
        }
    }
    pub(super) fn hero(&mut self, x: i32, y: i32, w: &World, s: i32, portrait: bool) {
        let k = CLASSES.iter().position(|v| *v == w.class).unwrap_or(0);
        let col = CLASS[k];
        let metal = [0xf0b562, 0xddecff, 0xe6d2b3, 0xf0a367][k];
        let swing = wave((w.tick % 256) as i32 * 4, 2);
        let y = y + if portrait { 0 } else { swing / 2 };
        self.oval(x, y + 1, 11 * s, 3 * s, 0x090d1a);
        if portrait {
            self.bloom(x, y - 15 * s, 64, col, 28);
            self.ring(x, y - 15 * s, 42, 43, mix(GOLD, DARK, 125));
            self.ring(x, y - 15 * s, 39, 40, mix(GOLD, DARK, 166));
            for t in (0..256).step_by(16) {
                self.kite(x + wave(t, 42), y - 15 * s + wave(t + 64, 43), 1, 2, GOLD);
            }
        } else {
            self.ring(x, y, 14, 6, INK);
            self.ring(x, y - 1, 15, 6, col);
            self.bloom(x, y, 17, col, 55);
        }
        let off = if w.second { "off" } else { "hand" };
        let held = w
            .items
            .iter()
            .find(|i| i.slot == off)
            .map(|i| i.base.as_str())
            .unwrap_or(["blade", "polearm", "spear", "bow"][k]);
        for sign in [-1, 1] {
            let cape = x + sign * (10 * s + swing);
            self.poly(
                &[
                    (x, y - 13 * s),
                    (cape, y - 7 * s),
                    (cape + sign * s, y - 2 * s),
                    (x, y - 6 * s),
                ],
                mix(col, INK, 145),
            );
            self.line(
                (cape, y - 7 * s),
                (cape + sign * s, y - 2 * s),
                mix(col, INK, 70),
            );
        }
        self.stamp(x, y, s, if k == 0 { COURIER } else { HOOD }, col, metal);
        if k == 2 {
            self.stamp(
                x,
                y - 15 * s,
                s,
                &[
                    " aYYYYYa ",
                    "aWYYYYYga",
                    "aYaYYYaYa",
                    "aYCaYaCYa",
                    " aYYaYYa ",
                    "  agaGa  ",
                ],
                col,
                0xf2e3be,
            );
            for side in [-1, 1] {
                self.path(
                    &[
                        (x + side * s * 4, y - 18 * s),
                        (x + side * s * 7, y - 23 * s),
                        (x + side * s * 7, y - 25 * s),
                    ],
                    IVORY,
                );
            }
        }
        if k == 1 {
            for side in [-1, 1] {
                self.poly(
                    &[
                        (x + side * 3 * s, y - 17 * s),
                        (x + side * 5 * s, y - 19 * s),
                        (x + side * 8 * s, y - 24 * s),
                    ],
                    IVORY,
                );
            }
            self.kite(x, y - 21 * s, s, 2 * s, 0xfcfffb);
        }
        let a = x + 9 * s;
        let b = y - 10 * s;
        if held == "bow" {
            for i in 0..s {
                self.path(
                    &[
                        (a - 2 * s + i, b - 10 * s),
                        (a + s + i, b - 6 * s),
                        (a + 2 * s + i, b),
                        (a + s + i, b + 6 * s),
                        (a - 2 * s + i, b + 9 * s),
                    ],
                    mix(GOLD, IVORY, i * 40),
                );
            }
            self.line((a - 2 * s, b - 10 * s), (a - 2 * s, b + 9 * s), IVORY);
            self.line((a - 6 * s, b), (a + 4 * s, b), IVORY);
        } else if held == "blade" {
            self.poly(
                &[
                    (a - s, b),
                    (a, b - 10 * s),
                    (a + 2 * s, b - 14 * s),
                    (a + s, b),
                ],
                0x71879d,
            );
            self.line((a, b), (a + 2 * s, b - 14 * s), IVORY);
            self.rect(a - 3 * s, b, 7 * s, s, metal);
            self.kite(a, b, s, s, col);
        } else {
            self.rect(a, b - 12 * s, s, 20 * s, BRASS);
            self.rect(a, b - 10 * s, 1, 17 * s, metal);
            self.kite(a, b - 12 * s, 2 * s, 4 * s, metal);
            self.kite(a, b - 13 * s, s, 2 * s, col);
            self.bloom(a, b - 13 * s, 5 * s, col, 85);
            self.star(a, b - 13 * s, s, IVORY);
        }
        if k == 0 || w.items.iter().any(|i| i.slot == "guard") {
            let u = x - 7 * s;
            self.poly(
                &[
                    (u - 4 * s, b - 4 * s),
                    (u + 3 * s, b - 4 * s),
                    (u + 3 * s, b + 2 * s),
                    (u, b + 6 * s),
                    (u - 4 * s, b + 2 * s),
                ],
                GOLD,
            );
            self.poly(
                &[
                    (u - 3 * s, b - 3 * s),
                    (u + 2 * s, b - 3 * s),
                    (u + 2 * s, b + 2 * s),
                    (u, b + 4 * s),
                    (u - 3 * s, b + 2 * s),
                ],
                mix(col, INK, 172),
            );
            self.kite(u, b, 2 * s, 3 * s, col);
            self.kite(u, b, s, 2 * s, IVORY);
        }
        self.bloom(x, y - s * 12, 4 * s, col, 66);
        if !portrait {
            self.kite(x, y - 32, 3, 3, INK);
            self.kite(x, y - 32, 2, 2, IVORY);
        }
    }
    pub(super) fn mob(&mut self, x: i32, y: i32, e: &Actor, t: i32, friend: bool) {
        let name = e.kind.as_str();
        let n = name.bytes().fold(0, |v, b| (v + b as usize) % 8);
        let aura = !e.elite.is_empty();
        let large = e.boss;
        let c = if friend {
            MINT
        } else if e.slow > 0 {
            0x89d9fb
        } else if large {
            match name {
                "Coolant" | "Dawn" => 0x5bd6ff,
                "Keelwright" | "Dusk" => 0xd78bff,
                "Fogkeeper" | "Nightgardener" => 0x9ad871,
                _ => 0xff6a39,
            }
        } else if e.elite.iter().any(|k| k == "frost") {
            0x94d9ff
        } else {
            [
                0xf44a3b, 0xef9140, 0xf16b80, 0xba80ee, 0xf2ac56, 0xfb9767, 0xf15461, 0xb5b572,
            ][n]
        };
        self.oval(
            x,
            y,
            if large { 22 } else { 10 },
            if large { 7 } else { 4 },
            mix(INK, DARK, 36),
        );
        if aura || large {
            let r = if large && !matches!(name, "Dawn" | "Noon" | "Dusk") {
                26
            } else {
                13
            };
            self.ring(x, y, r, r / 3, c);
            self.ring(x, y, r - 3, r / 3 - 1, mix(c, INK, 94));
            self.bloom(x, y, r, c, 56);
            if large {
                for v in (0..256).step_by(32) {
                    self.kite(x + wave(v + t, r), y + wave(v + t + 64, r / 3), 1, 2, IVORY);
                }
            }
        }
        let top;
        if large {
            let m = if matches!(name, "Dawn" | "Noon" | "Dusk") {
                1
            } else {
                2
            };
            top = y - 26 * m - 4;
            let center = y - 17 * m;
            self.ring(x, center, 12 * m, 12 * m, mix(c, GOLD, 120));
            self.ring(x, center, 10 * m, 10 * m, mix(c, INK, 96));
            self.bloom(x, center, 23 * m, c, 39);
            for j in 0..12 {
                let a = j * 256 / 12 + t;
                self.kite(
                    x + wave(a, 12 * m),
                    center + wave(a + 64, 12 * m),
                    1,
                    m + 1,
                    GOLD,
                );
            }
            for side in [-1, 1] {
                let x0 = x + side * 7 * m;
                for j in 0..3 {
                    let a = x + side * (14 - j) * m;
                    let b = y - m * (26 - 6 * j) + wave(t * 4, 2);
                    self.poly(
                        &[
                            (x0, y - 14 * m),
                            (a, b),
                            (a - side * m, y - 9 * m + j * 3 * m),
                            (x0, y - 6 * m),
                        ],
                        mix(c, INK, 113 + j * 26),
                    );
                    self.path(
                        &[
                            (x0, y - 14 * m),
                            (a, b),
                            (a - side * m, y - 9 * m + j * 3 * m),
                        ],
                        mix(c, GOLD, 110),
                    );
                }
            }
            self.stamp(x, y, m, BEAST, c, 0xd28c43);
            match name {
                "Nightgardener" | "Fogkeeper" => {
                    for s in [-1, 1] {
                        for j in 0..5 {
                            let u = x + s * (16 + j * 4);
                            let b = y - 14 - j * 5;
                            self.path(&[(u, b), (u + s * 3, b - 6), (u + s * 1, b - 11)], 0x7ac767);
                            self.kite(u + s * 2, b - 7, 3, 5, mix(c, 0x61cb55, 115));
                            self.dot(u + s * 2, b - 10, IVORY);
                        }
                        if name == "Fogkeeper" {
                            self.ring(x + s * 21, y - 33, 5, 8, IVORY);
                            self.star(x + s * 21, y - 33, 3, MINT);
                        }
                    }
                }
                "Coolant" => {
                    for i in -2i32..=2 {
                        let u = x + 6 * i;
                        let b = y - 44 + 2 * i.abs();
                        self.kite(u, b, 3, 10 - i.abs(), 0x53d6fa);
                        self.line((u, b - 8), (u - 1, b + 4), IVORY);
                    }
                }
                "Keelwright" => {
                    for s in [-1, 1] {
                        for n in 0..6 {
                            self.ring(x + s * (18 + n * 3), y - 26 + n * 5, 2, 4, GOLD);
                        }
                    }
                }
                "Heliarch" => {
                    for n in 0..12 {
                        let a = t + n * 256 / 12;
                        self.star(x + wave(a, 31), center + wave(a + 64, 26), 5, IVORY);
                    }
                }
                "Dawn" | "Noon" | "Dusk" => {
                    self.star(x, y - 22, 4, c);
                }
                _ => {}
            }
            self.bloom(x, y - 12 * m, 8 * m, c, 80);
        } else {
            let shape = match name {
                "bone" => SKELETON,
                "echo" | "ward" | "maul" | "bow" | "pike" => {
                    if friend {
                        HOOD
                    } else {
                        MOTE
                    }
                }
                "moth" | "gull" | "ibis" | "siren" | "mirage" | "cormorant" | "ray" | "rotor"
                | "crane" => WING,
                "pincer" | "urchin" | "urchinling" | "toad" | "scarab" | "squid" | "clay"
                | "coil" | "tendril" | "sparring" => CRAB,
                _ => MOTE,
            };
            let float = if shape == WING || shape == MOTE {
                wave(t * 5 + e.id as i32 % 32 * 8, 2) - 2
            } else {
                0
            };
            top = y + float - shape.len() as i32 - 5;
            self.stamp(
                x,
                y + float,
                1,
                shape,
                c,
                if friend { 0xd4c99b } else { mix(c, GOLD, 108) },
            );
            if matches!(name, "relay" | "coil") && friend {
                self.ring(x, y - 10, 10, 10, MINT);
            }
        }
        let bw = if large { 28 } else { 16 };
        if friend || aura || large || e.hp < e.max_hp {
            self.rect(x - bw / 2 - 1, top - 1, bw + 2, 4, INK);
            self.rect(x - bw / 2, top, bw, 2, 0x462f39);
            self.rect(
                x - bw / 2,
                top,
                (e.hp * bw as i64 / e.max_hp.max(1)) as i32,
                2,
                if friend { MINT } else { RED },
            );
        }
        let colors: Vec<_> = ELEMENTS
            .iter()
            .enumerate()
            .filter(|(_, v)| e.res.get(**v).copied().unwrap_or(0) >= 100)
            .map(|(j, _)| ELEMENT[j])
            .collect();
        if aura && colors.is_empty() {
            self.kite(x, top - 4, 3, 3, INK);
            self.kite(x, top - 4, 2, 2, GOLD);
        }
        for (i, col) in colors.iter().enumerate() {
            let u = x + (2 * i as i32 + 1 - colors.len() as i32) * 4;
            self.kite(u, top - 6, 4, 5, INK);
            self.kite(u, top - 6, 3, 4, *col);
            self.kite(u, top - 6, 1, 2, INK);
        }
    }
}
