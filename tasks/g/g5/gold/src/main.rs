#![recursion_limit = "512"]
mod battle;
mod gear;
mod milestones;
mod play;
mod render;
mod space;
mod stress;
mod world;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value as V};
use std::{
    collections::{BTreeMap as Map, BTreeSet as Set},
    fs,
    io::{self, BufRead, Write},
    sync::OnceLock,
};

const DROP_LIMIT: usize = 1024;
const CLASSES: [&str; 4] = ["Templar", "Arcanist", "Ossuary", "Strider"];
const ELEMENTS: [&str; 6] = ["physical", "fire", "cold", "spark", "rot", "arc"];
type R<T> = Result<T, &'static str>;
type Stats = Map<String, i64>;
fn table(n: u8) -> &'static V {
    static DATA: OnceLock<V> = OnceLock::new();
    &DATA.get_or_init(|| serde_json::from_str(include_str!("atlas.json")).unwrap())[n.to_string()]
}
fn int(v: &V, k: &str, d: i64) -> i64 {
    v[k].as_i64().unwrap_or(d)
}
fn strv<'a>(v: &'a V, k: &str) -> &'a str {
    v[k].as_str().unwrap_or("")
}
fn req(ok: bool) -> R<()> {
    if ok {
        Ok(())
    } else {
        Err("invalid")
    }
}
fn range(v: &V, k: &str, lo: i64, hi: i64) -> R<i64> {
    let a = v[k].as_i64().ok_or("integer")?;
    req((lo..=hi).contains(&a))?;
    Ok(a)
}
fn clamp_name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 48
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"-_".contains(&b))
}
fn fnv(bytes: &[u8]) -> String {
    let h = bytes.iter().fold(14695981039346656037u64, |h, b| {
        (h ^ *b as u64).wrapping_mul(1099511628211)
    });
    format!("{h:016x}")
}

#[derive(Clone, Serialize, Deserialize, Default)]
struct Actor {
    id: u32,
    kind: String,
    x: i64,
    y: i64,
    hp: i64,
    max_hp: i64,
    base: i64,
    level: i64,
    damage: i64,
    elite: Vec<String>,
    res: Stats,
    boss: bool,
    slow: i64,
}
#[derive(Clone, Serialize, Deserialize, Default)]
struct Fx {
    x: i64,
    y: i64,
    dx: i64,
    dy: i64,
    ttl: i64,
    power: i64,
    kind: String,
    element: String,
}
#[derive(Clone, Serialize, Deserialize, Default)]
#[serde(default)]
struct Item {
    id: String,
    base: String,
    quality: String,
    kind: String,
    x: i64,
    y: i64,
    w: i64,
    h: i64,
    strength: i64,
    dexterity: i64,
    sockets: usize,
    runes: Vec<i64>,
    word: String,
    slot: String,
    stats: Stats,
    affixes: Vec<String>,
    durability: i64,
    rank: i64,
}
#[derive(Clone, Serialize, Deserialize, Default)]
struct World {
    tick: i64,
    seed: u32,
    rng: u32,
    uid: u32,
    id: String,
    class: String,
    mode: String,
    difficulty: String,
    players: i64,
    hp: i64,
    mp: i64,
    x: i64,
    y: i64,
    gold: i64,
    xp: i64,
    zone: i64,
    wave: i64,
    kills: i64,
    keys: i64,
    lock: i64,
    running: bool,
    second: bool,
    won: bool,
    stats: Stats,
    skills: Stats,
    buffs: Stats,
    items: Vec<Item>,
    loot: Vec<Item>,
    belt: Vec<i64>,
    merc: String,
    merc_hp: i64,
    enemies: Vec<Actor>,
    minions: Vec<Actor>,
    corpses: Vec<Actor>,
    effects: Vec<Fx>,
    walls: Vec<(i64, i64)>,
    last: V,
    // Gameplay extensions have defaults so the original three generations remain loadable.
    #[serde(default)]
    explored: [u32; 12],
    #[serde(default)]
    grounds: Map<String, (i64, i64, i64)>,
    #[serde(default)]
    trained: i64,
    #[serde(default)]
    snared: i64,
    #[serde(default)]
    flashes: Vec<space::Flash>,
    #[serde(skip)]
    cached: std::cell::OnceCell<Stats>,
    #[serde(skip)]
    hire_stats: std::cell::OnceCell<Stats>,
}
impl World {
    fn random(&mut self) -> u32 {
        self.rng = self.rng.wrapping_mul(1664525).wrapping_add(1013904223);
        self.rng
    }
    fn uid(&mut self) -> u32 {
        self.uid = self.uid.checked_add(1).expect("entity id overflow");
        self.uid
    }
    fn diff(&self) -> usize {
        match self.difficulty.as_str() {
            "Hell" => 2,
            "Nightmare" => 1,
            _ => 0,
        }
    }
    fn create(seed: u32, p: &V) -> R<Self> {
        let mut w = World {
            seed,
            rng: seed,
            id: "hero".into(),
            class: "Templar".into(),
            mode: "Standard".into(),
            difficulty: "Normal".into(),
            hp: 1000,
            mp: 600,
            players: 1,
            gold: 500,
            belt: vec![4; 4],
            ..Default::default()
        };
        for (k, s) in [
            ("id", &mut w.id),
            ("class", &mut w.class),
            ("mode", &mut w.mode),
            ("difficulty", &mut w.difficulty),
        ] {
            if let Some(v) = p.get(k) {
                *s = v.as_str().ok_or("name")?.to_owned();
            }
        }
        for (k, s) in [("skills", &mut w.skills), ("stats", &mut w.stats)] {
            if let Some(v) = p.get(k) {
                *s = serde_json::from_value(v.clone()).map_err(|_| "stats")?
            }
        }
        req(p.is_object())?;
        for k in ["zone", "players", "hp", "mp"] {
            req(p.get(k).is_none_or(V::is_u64))?;
        }
        req(p.get("lab").is_none_or(V::is_boolean))?;
        req(CLASSES.contains(&w.class.as_str()))?;
        w.players = int(p, "players", 1);
        req(w.stats.values().all(|v| (-500..=5000).contains(v)))?;
        req(w
            .skills
            .keys()
            .all(|key| w.school().iter().any(|e| e["name"] == *key)))?;
        w.hp = int(p, "hp", w.max_hp());
        w.mp = int(p, "mp", w.max_mp());
        w.validate()?;
        let zone = int(p, "zone", 1);
        req((1..=20).contains(&zone))?;
        w.enter(if w.mode == "Rush" {
            ((zone - 1) / 4 + 1) * 4
        } else {
            zone
        });
        if p["lab"] == true {
            w.enemies.clear();
            w.rng = seed;
            w.uid = 0;
        }
        Ok(w)
    }
    fn validate(&self) -> R<()> {
        req(clamp_name(&self.id)
            && CLASSES.contains(&self.class.as_str())
            && ["Standard", "Ladder", "Hardcore", "Rush"].contains(&self.mode.as_str()))?;
        req(
            ["Normal", "Nightmare", "Hell"].contains(&self.difficulty.as_str())
                && (1..=8).contains(&self.players),
        )?;
        req(self.stats.values().all(|v| (-500..=5000).contains(v))
            && self.skills.values().all(|v| (0..=40).contains(v)))?;
        req((0..=100000).contains(&self.hp)
            && (0..=100000).contains(&self.mp)
            && self.belt.len() == 4)?;
        req(self.enemies.len() <= 500
            && self.items.len() <= 200
            && self.effects.len() <= 2000
            && self.minions.len() <= 80)?;
        req(self.max_hp() > 0
            && self.max_mp() > 0
            && self.hp <= self.max_hp()
            && self.mp <= self.max_mp())?;
        req(self.belt.iter().all(|&n| (0..=4).contains(&n))
            && self.tick >= 0
            && self.lock >= 0
            && self.gold >= 0
            && self.xp >= 0)?;
        req(self.enemies.iter().all(|e| {
            e.hp > 0 && e.hp <= e.max_hp && (0..20).contains(&e.x) && (0..12).contains(&e.y)
        }))?;
        req(self.tick < 1_000_000_000
            && (0..=12_000).contains(&self.lock)
            && (0..=3).contains(&self.keys)
            && (0..=5).contains(&self.wave)
            && (0..=1000000000).contains(&self.gold)
            && self.xp <= 1000000000
            && (0..=self.xp / 50).contains(&self.trained)
            && (0..=600).contains(&self.snared)
            && self.uid < 4_000_000_000)?;
        req(self
            .skills
            .keys()
            .all(|key| self.school().iter().any(|e| e["name"] == *key)))?;
        req(self.buffs.values().all(|v| (-500..=500000).contains(v))
            && self
                .buffs
                .keys()
                .all(|k| self.school().iter().any(|v| v["name"] == *k)))?;
        req(self.loot.len() <= DROP_LIMIT
            && self.corpses.len() <= 512
            && self.flashes.len() <= 192
            && self
                .flashes
                .iter()
                .all(|f| f.valid() && f.start <= self.tick && self.tick - f.start < f.span)
            && self.walls.len() <= 240)?;
        req(self.walls.iter().all(|&(x, y)| space::inside(x, y)))?;
        let mut actors = Set::new();
        for a in self
            .enemies
            .iter()
            .chain(&self.minions)
            .chain(&self.corpses)
        {
            req(actors.insert(a.id)
                && a.id > 0
                && a.id <= self.uid
                && space::inside(a.x, a.y)
                && (0..=a.max_hp).contains(&a.hp)
                && (1..=4_500_000).contains(&a.max_hp)
                && (1..=1_000_000).contains(&a.base.max(a.level))
                && (0..=1_000_000).contains(&a.damage)
                && a.res.values().all(|v| (-100..=300).contains(v))
                && (0..=1000).contains(&a.slow))?;
        }
        req(self.effects.iter().all(|e| {
            (1..=200).contains(&e.ttl)
                && e.dx.abs_diff(0) < 50
                && e.dy.abs_diff(0) < 50
                && e.x.abs_diff(0) < 100
                && e.y.abs_diff(0) < 100
                && (0..=1_000_000).contains(&e.power)
        }))?;
        req(self.merc_hp >= 0
            && self.merc_hp <= 300
            && matches!(self.merc.as_str(), "" | "pike" | "maul" | "bow"))?;
        req(self.grounds.len() <= DROP_LIMIT
            && self
                .grounds
                .values()
                .all(|&(z, x, y)| (1..=21).contains(&z) && space::inside(x, y)))?;
        if !self.loot.is_empty() {
            // The same id cannot occupy the ground and the paper doll. Use the item
            // validators independently of cell occupancy until a pickup assigns cells.
            let mut ids: Set<_> = self.items.iter().map(|i| &i.id).collect();
            for drop in &self.loot {
                req(ids.insert(&drop.id) && drop.slot == "bag")?;
                let mut item = drop.clone();
                item.slot = "stash".into();
                World {
                    items: vec![item],
                    ..Default::default()
                }
                .valid_items()?;
            }
        }
        self.valid_items()
    }
    fn hash(&self) -> String {
        let mut a = vec![
            self.tick, self.hp, self.mp, self.x, self.y, self.zone, self.kills, self.gold, self.xp,
            self.lock,
        ];
        for m in &self.enemies {
            a.extend([m.id as i64, m.hp, m.x, m.y]);
        }
        for d in &self.loot {
            a.push(d.rank);
        }
        fnv(a
            .iter()
            .map(|x| x.to_string())
            .collect::<Vec<_>>()
            .join(",")
            .as_bytes())
    }
    fn view(&self) -> V {
        let mut v = serde_json::to_value(self).unwrap();
        let stats = self.bonuses();
        let mut panel = Map::new();
        for k in ["fcr", "ias", "fbr", "fhr"] {
            panel.insert(k, self.frames(k));
        }
        v["frames"] = json!(panel);
        v["bonus"] = json!(stats);
        v["defense"] = json!(if self.running {
            0
        } else {
            100 + self.stat("armor")
        });
        v["block"] = json!(self.block());
        v["max_hp"] = json!(self.max_hp());
        v["max_mp"] = json!(self.max_mp());
        v["hash"] = json!(self.hash());
        v["penalty"] = json!([0, 40, 100][self.diff()]);
        v["room"] = json!(self.room());
        v["unspent"] = json!(self.xp / 50 - self.trained);
        v["merc_bonus"] = json!(self.merc_bonuses());
        v["schools"] = json!(self.school());
        v
    }
    fn save(&self, version: &str) -> R<V> {
        req(["v05", "v10", "v14", "current"].contains(&version))?;
        let mut data = json!(self);
        if version == "v05" {
            data["health"] = data["hp"].take();
            data["bag"] = data["items"].take();
        }
        if version == "v10" {
            data["cargo"] = data["items"].take();
            data["season"] = data["mode"].take();
        }
        let hash = fnv(serde_json::to_string(&json!([version, data]))
            .unwrap()
            .as_bytes());
        Ok(json!({"version":version,"payload":data,"hash":hash}))
    }
    fn load(v: &V, archive: bool) -> R<Self> {
        let version = strv(v, "version");
        let mut d = v["payload"].clone();
        req(d.is_object()
            && fnv(serde_json::to_string(&json!([version, d]))
                .unwrap()
                .as_bytes())
                == strv(v, "hash"))?;
        match version {
            "v05" => {
                d["hp"] = d["health"].take();
                d["items"] = d["bag"].take();
            }
            "v10" => {
                d["items"] = d["cargo"].take();
                d["mode"] = d["season"].take();
            }
            "v14" | "current" => {}
            _ => return Err("version"),
        }
        let mut w: World = serde_json::from_value(d).map_err(|_| "save")?;
        w.validate()?;
        req(w.hp > 0
            && (1..=5).contains(&w.wave)
            && (1..=21).contains(&w.zone)
            && (0..20).contains(&w.x)
            && (0..12).contains(&w.y))?;
        if archive && w.mode == "Ladder" {
            w.mode = "Standard".into();
            w.refresh()?;
        }
        Ok(w)
    }
}

struct Game {
    w: World,
    dead: Set<String>,
}
impl Game {
    // A retired default id must not reappear alive on startup or prevent
    // a seed reset for a different character in this directory.
    fn fresh(&self, seed: u32) -> R<World> {
        let mut w = World::create(seed, &json!({}))?;
        for n in 1..=u64::MAX {
            if !self.locked(&w) {
                return Ok(w);
            }
            w.id = format!("hero-{n}");
        }
        Err("no free profile")
    }
    fn locked(&self, w: &World) -> bool {
        self.dead.contains(&w.id)
            || std::path::Path::new(&format!("g5-dead-{}", w.id)).exists()
            || w.mode == "Hardcore" && w.hp == 0
    }
    fn remember(&mut self) -> R<()> {
        if self.w.mode == "Hardcore" && self.w.hp == 0 {
            self.dead.insert(self.w.id.clone());
            let file = format!("g5-dead-{}", self.w.id);
            let mut f = fs::OpenOptions::new()
                .create_new(true)
                .write(true)
                .open(&file)
                .map_err(|_| "retirement journal")?;
            f.write_all(b"retired\n")
                .and_then(|_| f.sync_all())
                .map_err(|_| "retirement journal")?;
        }
        Ok(())
    }
    fn run(&mut self, r: &V) -> R<V> {
        let cmd = strv(r, "method");
        let empty = json!({});
        let p = r.get("params").unwrap_or(&empty);
        req(p.is_object())?;
        match cmd {
            "get_state" => return Ok(json!({"state":self.w.view()})),
            "export_save" => {
                req(p.get("version").is_none_or(V::is_string))?;
                return Ok(json!({"save":self.w.save(p["version"].as_str().unwrap_or("current"))?}));
            }
            "render_png" => {
                render::write(&self.w, strv(p, "path"), p["fog"] == true)?;
                return Ok(json!({}));
            }
            "stress_dungeon" => {
                let seed = range(p, "seed", 0, u32::MAX as i64)? as u32;
                let ticks = range(p, "ticks", 1, 7500)? as u32;
                return Ok(stress::run(seed, ticks));
            }
            _ => {}
        }
        // A rejected operation cannot leave an intermediate inventory or register change.
        let mut w = self.w.clone();
        match cmd {
            "init" => {
                w = self.fresh(range(p, "seed", 0, u32::MAX as i64)? as u32)?;
            }
            "create_char" => w = World::create(w.seed, p)?,
            "load_save" | "import_save" => {
                req(p.get("archive").is_none_or(V::is_boolean))?;
                w = World::load(&p["save"], p["archive"] == true)?;
            }
            "replay" => {
                let tape = &p["replay"];
                req(matches!(
                    strv(tape, "version"),
                    "current" | "v05" | "v10" | "v14"
                ))?;
                let seed = range(tape, "seed", 0, u32::MAX as i64)? as u32;
                w = World::create(seed, &tape["char"])?;
                req(!self.locked(&w))?;
                req(tape.get("items").is_none_or(V::is_array))?;
                for i in tape["items"].as_array().into_iter().flatten() {
                    w.grant(i)?;
                }
                let mut hashes = vec![];
                for frame in tape["frames"].as_array().ok_or("frames")? {
                    if w.hp == 0 {
                        break;
                    }
                    req(hashes.len() < 12000)?;
                    for a in frame.as_array().ok_or("input")? {
                        w.action(a)?;
                        if w.hp == 0 {
                            break;
                        }
                    }
                    w.step();
                    hashes.push(w.hash());
                }
                self.w = w;
                self.remember()?;
                return Ok(json!({"hashes":hashes,"state":self.w.view()}));
            }
            _ => {
                req(!self.locked(&w) && w.hp > 0)?;
                match cmd {
                    "grant_item" => w.grant(&p["item"])?,
                    "socket_rune" => w.socket(strv(p, "id"), range(p, "rune", 1, 20)?)?,
                    "cube_transmute" => w.cube(p)?,
                    "issue_actions" => {
                        let actions = p["actions"].as_array().ok_or("actions")?;
                        req(actions.len() <= 4096)?;
                        for a in actions {
                            req(w.hp > 0)?;
                            w.action(a)?;
                            if w.hp == 0 {
                                break;
                            }
                        }
                    }
                    "step_ticks" => {
                        req(p.get("repeat").is_none_or(V::is_object))?;
                        for _ in 0..range(p, "ticks", 0, 12000)? {
                            if w.hp <= 0 {
                                break;
                            }
                            if w.lock == 0 && p["repeat"].is_object() {
                                w.action(&p["repeat"])?;
                            }
                            w.step();
                        }
                    }
                    _ => return Err("method"),
                }
                self.w = w;
                self.remember()?;
                return Ok(json!({}));
            }
        }
        req(!self.locked(&w))?;
        self.w = w;
        Ok(json!({}))
    }
}
fn main() {
    let argv: Vec<_> = std::env::args().collect();
    let mut game = Game {
        w: World::create(1, &json!({})).unwrap(),
        dead: Set::new(),
    };
    if game.locked(&game.w) {
        game.w = game.fresh(1).expect("free profile");
    }
    if argv.get(1).map(String::as_str) == Some("--play") {
        if let Err(e) = play::run(&mut game, &argv) {
            eprintln!("{e}");
            std::process::exit(1);
        }
        return;
    }
    if argv.get(1).map(String::as_str) == Some("--preview") {
        let opt = |k: &str| argv.windows(2).find(|a| a[0] == k).map(|a| a[1].as_str());
        let act = opt("--act")
            .unwrap_or("1")
            .parse::<i64>()
            .unwrap_or(1)
            .clamp(1, 5);
        let seed = opt("--seed").and_then(|s| s.parse().ok()).unwrap_or(1);
        let class = opt("--class").unwrap_or("Templar");
        match World::create(seed, &json!({"class":class,"zone":act*4})) {
            Ok(w) => game.w = w,
            Err(e) => {
                eprintln!("{e}");
                std::process::exit(2);
            }
        }
        for _ in 0..opt("--ticks")
            .unwrap_or("200")
            .parse::<usize>()
            .unwrap_or(0)
            .min(12000)
        {
            if game.w.lock == 0 && !game.w.enemies.is_empty() {
                let _ = game.w.action(&json!({"op":"shoot"}));
            }
            game.w.step();
        }
        if let Err(e) = render::write(
            &game.w,
            opt("--out").unwrap_or("preview.png"),
            argv.iter().any(|a| a == "--fog"),
        ) {
            eprintln!("{e}");
            std::process::exit(2);
        }
        return;
    }
    if argv.get(1).map(String::as_str) != Some("--eval-stdio") {
        return;
    }
    let mut input = io::stdin().lock();
    loop {
        const LIMIT: u64 = 16 * 1024 * 1024;
        let mut line = Vec::new();
        let Ok(size) = std::io::Read::take(&mut input, LIMIT + 1).read_until(b'\n', &mut line)
        else {
            break;
        };
        if size == 0 {
            break;
        }
        if size as u64 > LIMIT {
            if line.last() != Some(&b'\n') {
                let _ = input.skip_until(b'\n');
            }
            line.clear();
        }
        let line = std::str::from_utf8(&line)
            .unwrap_or("")
            .trim_start_matches('\u{feff}');
        let r = serde_json::from_str::<V>(&line).unwrap_or(V::Null);
        let id = &r["id"];
        let reply = match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            req(r["jsonrpc"] == "2.0" && (id.is_string() || id.is_i64() || id.is_u64()))?;
            game.run(&r)
        })) {
            Ok(Ok(obj)) => json!({"jsonrpc":"2.0","id":id,"result":obj}),
            _ => {
                json!({"jsonrpc":"2.0","id":id,"error":{"code":-32602,"message":"invalid request"}})
            }
        };
        println!("{reply}");
        if io::stdout().flush().is_err() {
            break;
        }
    }
}

#[cfg(test)]
mod lifecycle {
    use super::*;
    #[test]
    fn missing_params_and_retired_default() {
        let mut g = Game {
            w: World::create(1, &json!({})).unwrap(),
            dead: Set::new(),
        };
        g.run(&json!({"method":"create_char"})).unwrap();
        assert!(g
            .run(&json!({"method":"create_char","params":null}))
            .is_err());
        g.dead.insert("hero".into());
        g.run(&json!({"method":"init","params":{"seed":10}}))
            .unwrap();
        assert_ne!(g.w.id, "hero");
        assert_eq!(g.w.seed, 10);
        assert!(g.run(&json!({"method":"create_char"})).is_err());
        g.run(&json!({"method":"create_char","params":{"id":"wanderer"}}))
            .unwrap();
        assert_eq!(g.w.id, "wanderer");
    }
    #[test]
    fn short_and_zero_tape() {
        let mut g = Game {
            w: World::create(1, &json!({})).unwrap(),
            dead: Set::new(),
        };
        for f in [json!([]), json!([[],[{"op":"shoot"}]])] {
            let r=g.run(&json!({"method":"replay","params":{"replay":{"version":"v05","char":{},"frames":f,"seed":7}}})).unwrap();
            assert_eq!(
                r["hashes"].as_array().unwrap().len(),
                f.as_array().unwrap().len()
            );
            assert_eq!(r["state"]["won"], false);
        }
    }
    #[test]
    fn ledger_persists() {
        let mut w = World::create(848, &json!({"class":"Arcanist","mode":"Ladder"})).unwrap();
        w.action(&json!({"op":"shoot"})).unwrap();
        for key in ["v05", "v10", "v14", "current"] {
            let mut saved = w.save(key).unwrap();
            let next = World::load(&saved, false).unwrap();
            assert_eq!(w.view(), next.view());
            saved["payload"]["gold"] = json!(1256);
            assert!(World::load(&saved, false).is_err());
        }
    }
    #[test]
    fn interrupted_batch() {
        let mut g = Game {
            w: World::create(7, &json!({})).unwrap(),
            dead: Set::new(),
        };
        let before = g.w.view();
        assert!(g.run(&json!({"method":"issue_actions","params":{"actions":[{"op":"run","dx":1,"dy":0},{"op":"move","dx":45,"dy":0}]}})).is_err());
        assert_eq!(g.w.view(), before);
    }
}
