//! Linux terminal client. Input and the 40 ms clock share the same transaction
//! path as stdio. Pausing for a shop command consumes no simulation time.
use super::*;
use std::{
    fmt::Write as _,
    io::IsTerminal,
    time::{Duration, Instant},
};

mod terminal {
    use super::*;
    // glibc x86_64 termios ABI, the same fixed target as the static release.
    #[repr(C)]
    #[derive(Clone, Copy, Default)]
    struct Attr {
        input: u32,
        output: u32,
        control: u32,
        local: u32,
        line: u8,
        cc: [u8; 32],
        ispeed: u32,
        ospeed: u32,
    }
    extern "C" {
        fn tcgetattr(fd: i32, p: *mut Attr) -> i32;
        fn tcsetattr(fd: i32, when: i32, p: *const Attr) -> i32;
        fn read(fd: i32, p: *mut u8, n: usize) -> isize;
        fn ioctl(fd: i32, op: usize, ...) -> i32;
    }
    pub struct Tty(Attr);
    impl Tty {
        pub fn open() -> R<Self> {
            req(io::stdin().is_terminal() && io::stdout().is_terminal())?;
            let mut old = Attr::default();
            // SAFETY: all calls use the controlling terminal and fully initialized
            // buffers of the ABI-specified size. No pointer escapes the call.
            req(unsafe { tcgetattr(0, &mut old) } == 0)?;
            let mut a = old;
            a.local &= !(1 | 2 | 8 | 32768); // ISIG, ICANON, ECHO, IEXTEN
            a.input &= !(1024 | 256); // IXON, ICRNL
            a.cc[5] = 0;
            a.cc[6] = 0; // VTIME, VMIN
            req(unsafe { tcsetattr(0, 0, &a) } == 0)?;
            let tty = Self(old);
            tty.show("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[2J")?;
            Ok(tty)
        }
        pub fn size(&self) -> (usize, usize) {
            let mut v = [0u16; 4];
            // SAFETY: TIOCGWINSZ writes four unsigned shorts.
            if unsafe { ioctl(1, 0x5413, v.as_mut_ptr()) } == 0 && v[1] > 0 && v[0] > 0 {
                (v[1] as usize, v[0] as usize)
            } else {
                (80, 25)
            }
        }
        pub fn input<'a>(&self, v: &'a mut [u8]) -> R<&'a [u8]> {
            // SAFETY: the slice is writable for exactly v.len() bytes.
            let n = unsafe { read(0, v.as_mut_ptr(), v.len()) };
            req(n >= 0)?;
            Ok(&v[..n as usize])
        }
        pub fn show(&self, s: &str) -> R<()> {
            let mut out = io::stdout().lock();
            out.write_all(s.as_bytes())
                .and_then(|_| out.flush())
                .map_err(|_| "terminal closed")
        }
    }
    impl Drop for Tty {
        fn drop(&mut self) {
            // SAFETY: self.0 is the verbatim successful tcgetattr result.
            unsafe {
                tcsetattr(0, 0, &self.0);
            }
            let _ = self.show("\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l");
        }
    }
}

fn cells(w: &World, fog: bool, s: &mut String) {
    let mut grid = [['.'; 20]; 12];
    for &(x, y) in &w.walls {
        grid[y as usize][x as usize] = '#';
    }
    for &(z, x, y) in w.grounds.values() {
        if z == w.zone {
            grid[y as usize][x as usize] = '*';
        }
    }
    for e in &w.effects {
        if space::inside(e.x, e.y) {
            grid[e.y as usize][e.x as usize] = '~';
        }
    }
    for m in &w.minions {
        grid[m.y as usize][m.x as usize] = '+';
    }
    for m in &w.enemies {
        grid[m.y as usize][m.x as usize] = if m.boss {
            'B'
        } else if m.elite.is_empty() {
            'm'
        } else {
            '!'
        };
    }
    grid[w.y as usize][w.x as usize] = '@';
    let _ = writeln!(
        s,
        "\x1b[1;33mCINDERCRYPT   {:02} / {:13}  {:10}  {} P{}  t={}\x1b[0m\x1b[K",
        w.zone,
        w.room(),
        w.class,
        w.difficulty,
        w.players,
        w.tick
    );
    let _ = writeln!(
        s,
        "HP {:4}/{:<4}  MP {:4}/{:<4}  Gold {}  Keys {}  Kills {}  Ready +{}\x1b[K",
        w.hp,
        w.max_hp(),
        w.mp,
        w.max_mp(),
        w.gold,
        w.keys,
        w.kills,
        w.lock
    );
    for (j, line) in grid.iter().enumerate() {
        for (i, c) in line.iter().enumerate() {
            let c = if fog && w.explored[j] & (1 << i) == 0 {
                ' '
            } else {
                *c
            };
            let col = match c {
                '@' => 96,
                '#' => 90,
                '+' => 92,
                'B' | '!' => 91,
                'm' => 31,
                '*' => 93,
                '~' => 95,
                _ => 34,
            };
            let _ = write!(s, "\x1b[{col}m{c} ");
        }
        s.push_str("\x1b[0m  ");
        if j < 9 {
            let k = strv(&w.school()[j], "name");
            let _ = write!(
                s,
                "{} {:10} +{:02} {}",
                j + 1,
                k,
                w.level(k),
                if w.buffs.contains_key(k) { "ON" } else { "" }
            );
        } else if j == 9 {
            let _ = write!(s, "Ranks to spend  {}", w.xp / 50 - w.trained);
        } else if j == 10 {
            let _ = write!(s, "Belt  {:?}", w.belt);
        } else {
            let _ = write!(
                s,
                "Allies {}  Foes {}",
                w.minions.len() + (w.merc_hp > 0) as usize,
                w.enemies.len()
            );
        }
        s.push_str("\x1b[K\n");
    }
    s.push_str("@ You   + Ally   m Enemy   ! Elite   B Boss   * Loot   ~ Spell\x1b[K\n");
    for i in w.items.iter().rev().take(3) {
        let _ = writeln!(
            s,
            "  {:8} {:9} {:8} {:8} {} {}\x1b[K",
            i.id, i.slot, i.quality, i.base, i.kind, i.word
        );
    }
}

fn pixels(w: &World, fog: bool, size: (usize, usize), s: &mut String) {
    let frame = render::Canvas::frame(w, fog);
    let h = (size.0 / 3).min(size.1.saturating_sub(6)).clamp(1, 120);
    let width = h * 3;
    for j in 0..h {
        let mut previous = None;
        for i in 0..width {
            let x = ((2 * i + 1) * 480 / width) as i32;
            let sample = |k| frame.rgb(x, ((4 * j + k) * 160 / h) as i32);
            let a = sample(1usize);
            let b = sample(3);
            if previous != Some((a, b)) {
                let _ = write!(
                    s,
                    "\x1b[38;2;{};{};{};48;2;{};{};{}m",
                    a[0], a[1], a[2], b[0], b[1], b[2]
                );
                previous = Some((a, b));
            }
            s.push('▀');
        }
        s.push_str("\x1b[0m\x1b[K\n");
    }
}

fn issue(g: &mut Game, action: V) -> R<()> {
    g.run(&json!({"method":"issue_actions","params":{"actions":[action]}}))
        .map(|_| ())
}
fn pickup(g: &mut Game) -> R<()> {
    for y in 0..4 {
        for x in 0..10 {
            if g.w
                .items
                .iter()
                .all(|v| v.slot != "bag" || x < v.x || x >= v.x + v.w || y < v.y || y >= v.y + v.h)
            {
                return issue(g, json!({"op":"pickup","x":x,"y":y}));
            }
        }
    }
    Err("satchel full")
}
fn command(g: &mut Game, line: &str) -> R<String> {
    let parts = line.split_ascii_whitespace().collect::<Vec<_>>();
    let num = |s: &str| s.parse::<i64>().map_err(|_| "number");
    let a = match parts.as_slice() {
        ["list"] | ["list", _] => {
            let page = num(parts.get(1).copied().unwrap_or("1"))?.clamp(1, 100) as usize;
            return Ok(g
                .w
                .items
                .iter()
                .skip(3 * (page - 1))
                .take(3)
                .map(|i| format!("{} {} {}", i.id, i.base, i.slot))
                .collect::<Vec<_>>()
                .join(" | "));
        }
        ["inspect", id] => {
            let v = g.w.items.iter().find(|v| v.id == *id).ok_or("missing")?;
            return Ok(format!(
                "{} {} {} {} {:?} {:?}",
                v.quality, v.kind, v.base, v.word, v.stats, v.runes
            ));
        }
        ["hire", kind] => json!({"op":"hire","kind":kind}),
        ["equip", id, slot] => json!({"op":"equip","id":id,"slot":slot}),
        ["refit", id, base] => json!({"op":"refit","id":id,"base":base}),
        ["order", base, x, y] => json!({"op":"order","base":base,"x":num(x)?,"y":num(y)?}),
        ["charm", kind, x, y] => {
            json!({"op":"order","base":"charm","kind":kind,"x":num(x)?,"y":num(y)?})
        }
        ["buy" | "gamble", x, y] => json!({"op":parts[0],"x":num(x)?,"y":num(y)?}),
        ["unequip", id, x, y] => json!({"op":"unequip","id":id,"x":num(x)?,"y":num(y)?}),
        ["sell" | "repair" | "stash", id] => json!({"op":parts[0],"id":id}),
        ["refill"] => json!({"op":"refill"}),
        ["socket", id, n] => json!({"op":"socket","id":id,"rune":num(n)?}),
        ["cube", id, recipe] => {
            g.run(&json!({"method":"cube_transmute","params":{"id":id,"recipe":recipe}}))?;
            return Ok("forged".into());
        }
        ["difficulty", v] => json!({"op":"difficulty","value":v}),
        _ => {
            return Err(
                "list, inspect, equip, order, charm, refit, hire, cube, socket, stash, refill",
            )
        }
    };
    issue(g, a)?;
    Ok("done".into())
}
#[derive(Default)]
struct Player {
    paused: bool,
    run: bool,
    auto: bool,
    fog: bool,
    pixels: bool,
    training: bool,
    facing: (i64, i64),
    entry: Option<String>,
    message: String,
}
impl Player {
    fn key(&mut self, g: &mut Game, b: u8) -> R<String> {
        if let Some(input) = self.entry.as_mut() {
            match b {
                b'\r' | b'\n' => return command(g, &self.entry.take().unwrap()),
                27 => self.entry = None,
                8 | 127 => {
                    input.pop();
                }
                32..=126 if input.len() < 96 => input.push(b as char),
                _ => {}
            }
            return Ok(String::new());
        }
        let w = &g.w;
        let a = match b.to_ascii_lowercase() {
            b':' => {
                self.entry = Some(String::new());
                return Ok("command".into());
            }
            b' ' => {
                self.paused = !self.paused;
                return Ok(if self.paused { "paused" } else { "resumed" }.into());
            }
            b'v' => {
                self.pixels = !self.pixels;
                return Ok("view changed".into());
            }
            b'f' => {
                self.fog = !self.fog;
                return Ok("visibility changed".into());
            }
            b'r' => {
                self.run = !self.run;
                json!({"op":if self.run{"run"}else{"move"},"dx":0,"dy":0})
            }
            b'w' | b'a' | b's' | b'd' => {
                let (dx, dy) = match b.to_ascii_lowercase() {
                    b'w' => (0, -1),
                    b'a' => (-1, 0),
                    b's' => (0, 1),
                    _ => (1, 0),
                };
                self.facing = (dx, dy);
                json!({"op":if self.run{"run"}else{"move"},"dx":dx,"dy":dy})
            }
            b't' => {
                self.training = true;
                return Ok("train with 1-9".into());
            }
            b'1'..=b'9' => {
                let k = strv(&w.school()[(b - b'1') as usize], "name");
                let training = std::mem::take(&mut self.training);
                let x = (w.x + 5 * self.facing.0).clamp(0, 19);
                let y = (w.y + 5 * self.facing.1).clamp(0, 11);
                json!({"op":if training{"train"}else{"cast"},"skill":k,"x":x,"y":y})
            }
            b'h' | b'j' => {
                let i = if b.eq_ignore_ascii_case(&b'h') { 0 } else { 2 };
                json!({"op":"drink","column":i+(w.belt[i]==0)as usize})
            }
            b'g' => {
                pickup(g)?;
                return Ok("collected".into());
            }
            b'b' => {
                if w.merc.is_empty() {
                    json!({"op":"hire","kind":"maul"})
                } else {
                    json!({"op":"revive"})
                }
            }
            b'e' => json!({"op":"attack"}),
            b'x' => json!({"op":"shoot"}),
            b'z' => json!({"op":"swap"}),
            b'c' => {
                self.auto = !self.auto;
                return Ok(if self.auto { "auto fire" } else { "manual" }.into());
            }
            b'n' => json!({"op":"next"}),
            b'u' => json!({"op":"uber"}),
            b'p' => {
                let path = format!("g5-{}-{:06}.png", w.id, w.tick);
                render::write(w, &path, self.fog)?;
                return Ok(path);
            }
            b'k' => {
                req(w.hp > 0)?;
                let file = format!("g5-{}.json", w.id);
                let tmp = format!("{}.tmp", file);
                let bytes = serde_json::to_vec(&w.save("current")?).map_err(|_| "save")?;
                fs::write(&tmp, bytes)
                    .and_then(|_| fs::rename(&tmp, &file))
                    .map_err(|_| "disk")?;
                return Ok(file);
            }
            b'l' => {
                let file = format!("g5-{}.json", w.id);
                let bytes = fs::read(&file).map_err(|_| "save missing")?;
                let save: V = serde_json::from_slice(&bytes).map_err(|_| "save")?;
                g.run(&json!({"method":"load_save","params":{"save":save}}))?;
                self.run = g.w.running;
                return Ok("loaded".into());
            }
            _ => return Ok("press : for town commands".into()),
        };
        issue(g, a)?;
        Ok(String::new())
    }
    fn frame(&self, w: &World, size: (usize, usize)) -> String {
        let mut s = String::from("\x1b[H");
        if self.pixels {
            pixels(w, self.fog, size, &mut s);
        } else {
            cells(w, self.fog, &mut s);
        }
        let status = if w.hp == 0 {
            "FALLEN"
        } else if self.paused || self.entry.is_some() {
            "PAUSED"
        } else if w.won {
            "VICTORY"
        } else if w.enemies.is_empty() {
            "CLEAR"
        } else if self.auto {
            "AUTO"
        } else {
            "PLAY"
        };
        let _ = writeln!(
            s,
            "\x1b[1;36m{status}   {}    {}    HP {}   MP {}   t{}\x1b[0m\x1b[K",
            w.class,
            w.room(),
            w.hp,
            w.mp,
            w.tick
        );
        s.push_str("WASD move  R run  X fire  E hit  C auto  1-9 skill  T train  Z swap  H/J drink\x1b[K\n");
        s.push_str(
            "G loot  B ally  N advance  U eclipse  F fog  V view  P PNG  K/L save/load\x1b[K\n",
        );
        s.push_str("Space pause  : town  Q quit\x1b[K\n\x1b[33m");
        if let Some(entry) = &self.entry {
            let _ = write!(s, "> {entry}_");
        } else {
            s.extend(
                self.message
                    .chars()
                    .filter(|c| c.is_ascii_graphic() || *c == ' ')
                    .take(size.0),
            );
        }
        s.push_str("\x1b[0m\x1b[J");
        s
    }
}
pub fn run(g: &mut Game, args: &[String]) -> R<()> {
    let arg = |k: &str| args.windows(2).find(|v| v[0] == k).map(|v| v[1].clone());
    let seed = arg("--seed")
        .unwrap_or("1".into())
        .parse::<u32>()
        .map_err(|_| "seed")?;
    let players = arg("--players")
        .unwrap_or("1".into())
        .parse::<i64>()
        .map_err(|_| "players")?;
    g.w = World::create(
        seed,
        &json!({"class":arg("--class").unwrap_or("Templar".into()),
        "players":players,"mode":arg("--mode").unwrap_or("Standard".into()),
        "difficulty":arg("--difficulty").unwrap_or("Normal".into()),
        "id":arg("--id").unwrap_or("courier".into())}),
    )?;
    if g.locked(&g.w) {
        return Err("retired character, use --id for a fresh journey");
    }
    let tty = terminal::Tty::open().map_err(|_| "--play requires a Linux terminal")?;
    let mut player = Player {
        fog: args.iter().any(|v| v == "--fog"),
        pixels: args.iter().any(|v| v == "--pixels"),
        facing: (1, 0),
        ..Default::default()
    };
    let mut buf = [0; 128];
    let mut next = Instant::now();
    loop {
        for &b in tty.input(&mut buf)? {
            if b == 3 || player.entry.is_none() && b.eq_ignore_ascii_case(&b'q') {
                return Ok(());
            }
            player.message = player.key(g, b).unwrap_or_else(|e| e.to_string());
        }
        while Instant::now() >= next {
            next += Duration::from_millis(40);
            if player.paused || player.entry.is_some() || g.w.hp == 0 {
                continue;
            }
            if player.auto && g.w.lock == 0 && !g.w.enemies.is_empty() {
                issue(g, json!({"op":"shoot"}))?;
            }
            g.run(&json!({"method":"step_ticks","params":{"ticks":1}}))?;
        }
        tty.show(&player.frame(&g.w, tty.size()))?;
        std::thread::sleep(next.saturating_duration_since(Instant::now()));
    }
}
