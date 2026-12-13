use super::*;
use battle::distance;

impl World {
    pub fn room(&self) -> String {
        if self.zone == 21 {
            return "Eclipse".into();
        }
        let i = ((self.zone - 1) / 4) as usize;
        table([1, 3, 5, 6, 8][i])[format!("region{}", i + 1)]["rooms"]
            [((self.zone - 1) % 4) as usize]
            .as_str()
            .unwrap()
            .to_owned()
    }
    fn spawn(&mut self, mut m: Actor) {
        m.id = self.uid();
        m.hp = m.base * (self.players + 1) / 2;
        m.max_hp = m.hp;
        for e in &m.elite {
            let immune = match e.as_str() {
                "slate" => {
                    m.res.insert("physical".into(), 60);
                    continue;
                }
                "shell" => "physical",
                "kiln" => "fire",
                "frost" => "cold",
                "storm" => "spark",
                "mire" => "rot",
                "fervor" => {
                    m.damage *= 2;
                    continue;
                }
                _ => continue,
            };
            m.res.insert(immune.into(), 110);
        }
        self.enemies.push(m);
    }
    pub fn spawn_custom(&mut self, a: &V) -> R<()> {
        req(self.enemies.len() < 500)?;
        let res: Stats = serde_json::from_value(a.get("res").cloned().unwrap_or(json!({})))
            .map_err(|_| "res")?;
        req(res.values().all(|v| (-100..=300).contains(v)))?;
        let elite: Vec<String> =
            serde_json::from_value(a.get("elite").cloned().unwrap_or(json!([])))
                .map_err(|_| "elite")?;
        req(elite
            .iter()
            .all(|k| table(8)["elites"].as_array().unwrap().contains(&json!(k))))?;
        let x = int(a, "x", 2);
        let y = int(a, "y", 1);
        req((0..20).contains(&x) && (0..12).contains(&y))?;
        self.spawn(Actor {
            kind: if a["hostile"] == true {
                "sparring"
            } else {
                "dummy"
            }
            .into(),
            damage: if a["hostile"] == true { 10 } else { 0 },
            x,
            y,
            res,
            elite,
            base: range(a, "base", 1, 1000000)?,
            ..Default::default()
        });
        Ok(())
    }
    pub fn enter(&mut self, z: i64) {
        self.zone = z;
        self.wave = 1;
        self.x = 1;
        self.y = 1;
        self.running = false;
        self.enemies.clear();
        self.corpses.clear();
        self.effects.clear();
        self.walls.clear();
        self.won = false;
        // Two unobstructed corridors and disconnected breakwaters make every shore traversable.
        for x in (3..17).step_by(3) {
            for y in 3..10 {
                let offset = if z % 2 == 0 { z as u32 } else { self.seed };
                if (x + y + offset as i64) % 4 != 0 {
                    self.walls.push((x, y));
                }
            }
        }
        if z == 21 {
            for (n, k) in ["Dawn", "Noon", "Dusk"].iter().enumerate() {
                self.spawn(Actor {
                    kind: k.to_string(),
                    base: 500,
                    x: 9 + n as i64,
                    y: 6,
                    damage: 18,
                    boss: true,
                    ..Default::default()
                });
            }
        } else {
            self.wave();
        }
    }
    fn wave(&mut self) {
        let act = ((self.zone - 1) / 4) as usize;
        let species = table([1, 3, 5, 6, 8][act])[format!("region{}", act + 1)]["species"]
            .as_array()
            .unwrap();
        let count = if self.mode == "Rush" {
            0
        } else if self.zone == 20 {
            8
        } else {
            3 + act
        };
        for j in 0..count {
            let k = species[(((self.zone as usize - 1) % 4) * (3 + act) + j + self.wave as usize)
                % species.len()]
            .as_str()
            .unwrap();
            let mut m = Actor {
                kind: k.into(),
                x: 4 + j as i64 * 2,
                y: 1 + j as i64 % 2,
                base: (45 + self.zone * 4 + j as i64 * 6) * (1 + self.diff() as i64),
                damage: 2 + act as i64,
                ..Default::default()
            };
            if j == 0 && self.zone >= 17 {
                let all = table(8)["elites"].as_array().unwrap();
                m.elite.push(
                    all[self.random() as usize % 14]
                        .as_str()
                        .unwrap()
                        .to_owned(),
                );
                if self.diff() == 2 {
                    m.elite.push(
                        all[4 + self.random() as usize % 6]
                            .as_str()
                            .unwrap()
                            .to_owned(),
                    );
                }
            }
            if self.diff() == 2 {
                m.res.insert(ELEMENTS[(j + act) % 5].into(), 110);
            }
            self.spawn(m);
        }
        if (self.zone % 4 == 0 || self.mode == "Rush")
            && (self.zone != 20 || self.wave == 5 || self.mode == "Rush")
        {
            let k = table([2, 3, 5, 6, 8][act])[format!("guardian{}", act + 1)]
                .as_str()
                .unwrap();
            let mut m = Actor {
                kind: k.into(),
                x: 18,
                y: 10,
                base: (200 + self.zone * 15) * (self.diff() + 1) as i64,
                damage: 12 + act as i64 * 2,
                boss: true,
                ..Default::default()
            };
            if act == 0 {
                m.res.insert("fire".into(), -40);
            }
            self.spawn(m);
        }
    }
    pub fn reap(&mut self) {
        if self.enemies.iter().all(|m| m.hp > 0) {
            return;
        }
        let mut dead = Vec::new();
        self.enemies.retain(|m| {
            if m.hp <= 0 {
                dead.push(m.clone());
                false
            } else {
                true
            }
        });
        for m in dead {
            self.kills += 1;
            self.xp += 10 * (self.players + 1) / 2;
            self.gold += 5;
            if m.boss && self.zone <= 20 {
                self.keys = (self.keys + 1).min(3);
            }
            if m.elite.iter().any(|s| s == "nova") && distance(self.x, self.y, &m) <= 4 {
                self.hurt(32, "fire", 0, 100);
            }
            self.corpses.push(m);
            for _ in 0..1 + self.players / 4 {
                let d = self.roll();
                if self.loot.len() < 100 {
                    self.loot.push(d);
                }
            }
        }
        if self.enemies.is_empty() {
            if self.zone == 20 && self.wave < 5 && self.mode != "Rush" {
                self.wave += 1;
                self.wave();
            } else if self.zone >= 20 {
                self.won = true;
                if self.zone == 21 {
                    self.gold += 300;
                }
            }
        }
    }
    fn magic(&mut self) {
        let mut pool = std::mem::take(&mut self.effects);
        for e in &mut pool {
            e.ttl -= 1;
            let mut active = true;
            let mut radius = 1;
            match e.kind.as_str() {
                "shards" => {
                    e.x += e.dx;
                    e.y += e.dy;
                }
                "orbit" => {
                    let (dx, dy) = [(1, 0), (0, 1), (-1, 0), (0, -1)][e.ttl as usize % 4];
                    e.x += dx;
                    e.y += dy;
                    radius = 2;
                    active = e.ttl % 3 == 2;
                }
                "sleet" => {
                    e.x = (e.x + (self.random() % 3) as i64 - 1).clamp(0, 19);
                    active = e.ttl % 4 == 0;
                    radius = 3;
                }
                "caldera" => {
                    active = e.ttl <= 12 && e.ttl % 3 == 0;
                    radius = 3;
                }
                "snare" => {
                    active = e.ttl == 19;
                    radius = 3;
                }
                _ => {}
            }
            if active {
                for n in 0..self.enemies.len() {
                    if distance(e.x, e.y, &self.enemies[n]) <= radius {
                        if e.kind == "snare" {
                            self.enemies[n].slow = 90;
                        }
                        self.hit(n, e.power, &e.element);
                    }
                }
            }
        }
        pool.retain(|e| e.ttl > 0);
        self.effects = pool;
        self.reap();
    }
    fn allies(&mut self) {
        if self.tick % 5 != 0 || self.enemies.is_empty() {
            return;
        }
        if self.merc_hp > 0 {
            let dmg = self
                .items
                .iter()
                .filter(|i| i.slot.starts_with("merc_"))
                .map(|i| i.stats.get("power").copied().unwrap_or(0))
                .sum::<i64>();
            self.hit(
                0,
                match self.merc.as_str() {
                    "maul" => 35,
                    "pike" => 20,
                    _ => 26,
                } + dmg,
                "physical",
            );
        }
        for j in 0..self.minions.len() {
            let m = &mut self.minions[j];
            let Some((n, t)) = self
                .enemies
                .iter()
                .enumerate()
                .filter(|(_, t)| t.hp > 0)
                .min_by_key(|(_, t)| distance(m.x, m.y, t))
            else {
                break;
            };
            let power = m.damage;
            if m.kind == "relay" {
                if !self.corpses.is_empty() {
                    let _ = self.explode();
                }
                continue;
            }
            if m.kind == "coil" {
                self.hit(n, power, "spark");
                continue;
            }
            if distance(m.x, m.y, t) > 1 {
                m.x += (t.x - m.x).signum();
                m.y += (t.y - m.y).signum();
            } else {
                if m.kind == "clay" {
                    self.enemies[n].slow = 65;
                }
                self.hit(n, power, "physical");
            }
        }
        self.reap();
    }
    fn monsters(&mut self) {
        let mut clone = None;
        for n in 0..self.enemies.len() {
            let m = &mut self.enemies[n];
            m.slow = (m.slow - 1).max(0);
            if m.kind == "dummy" {
                continue;
            }
            let has = |k: &str| m.elite.iter().any(|s| s == k);
            let training = m.kind == "sparring";
            let cadence = if m.slow > 0 {
                16
            } else if has("swift") {
                4
            } else {
                8
            };
            if self.tick % cadence != 0 {
                continue;
            }
            let (volley, phase, burn, leech) =
                (has("volley"), has("phase"), has("thirst"), has("leech"));
            if m.kind == "smith" && self.tick % 40 == 0 {
                if let Some(mut c) = self.corpses.pop() {
                    c.hp = c.max_hp / 2;
                    clone = Some(c);
                }
            }
            if m.kind == "Heliarch" && self.tick % 32 == 0 {
                let mut c = m.clone();
                c.boss = false;
                c.kind = "tendril".into();
                c.base = 55;
                clone = Some(c);
            }
            if distance(self.x, self.y, m)
                > if volley || m.boss || m.kind == "scarab" {
                    5
                } else {
                    1
                }
            {
                let step = (m.x + (self.x - m.x).signum(), m.y + (self.y - m.y).signum());
                if phase || !self.walls.contains(&step) {
                    m.x = step.0;
                    m.y = step.1;
                } else {
                    m.y = (m.y - 1).max(1);
                }
            } else {
                let (el, power) = match m.kind.as_str() {
                    "Fogkeeper" => ("rot", 2),
                    "Coolant" => {
                        self.lock = self.lock.max(3);
                        ("cold", 2)
                    }
                    "Keelwright" => {
                        self.running = false;
                        self.lock = self.lock.max(2);
                        ("spark", 3)
                    }
                    "Nightgardener" => ("rot", 3),
                    "Heliarch" | "scarab" => ("spark", 2),
                    _ => ("physical", 1),
                };
                let damage = m.damage * power * if volley { 3 } else { 1 };
                if leech {
                    m.hp = (m.hp + damage / 2).min(m.max_hp);
                }
                let def = if self.running {
                    0
                } else {
                    100 + self.stat("armor")
                };
                let roll = if training {
                    100
                } else {
                    (self.random() % 100) as i64
                };
                if training || ((self.random() % 100) as i64) < (95 - def / 10).max(15) {
                    if self.merc_hp > 0 && n % 4 == 1 {
                        self.merc_hp = (self.merc_hp - damage).max(0);
                    } else if !self.minions.is_empty() && n % 3 == 2 {
                        let resisted = damage
                            * (100 - self.buffs.get("ward").copied().unwrap_or(0).min(75))
                            / 100;
                        self.minions[0].hp -= resisted;
                        self.minions.retain(|m| m.hp > 0);
                    } else {
                        self.hurt(damage, el, if burn { 12 } else { 0 }, roll);
                    }
                }
            }
        }
        if let Some(c) = clone {
            if self.enemies.len() < 200 {
                self.spawn(c);
            }
        }
    }
    pub fn step(&mut self) {
        if self.hp <= 0 {
            return;
        }
        self.tick += 1;
        self.lock = (self.lock - 1).max(0);
        if !self.effects.is_empty() {
            self.magic();
        }
        self.allies();
        self.monsters();
    }
}
