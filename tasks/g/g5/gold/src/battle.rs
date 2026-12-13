use super::*;
use space::Style;

pub fn distance(x: i64, y: i64, a: &Actor) -> i64 {
    (x - a.x).abs().max((y - a.y).abs())
}

fn resist(raw: i64, breaking: i64, pierce: i64, rift: bool) -> i64 {
    let immune = raw >= 100;
    let mut r = if immune && rift { 95 } else { raw };
    r -= if immune { breaking / 5 } else { breaking };
    if r < 100 {
        r -= pierce;
    }
    r.clamp(-100, 100)
}
impl World {
    pub fn school(&self) -> &'static Vec<V> {
        let idx = CLASSES.iter().position(|&name| name == self.class).unwrap();
        table([2, 3, 5, 6][idx])[&self.class].as_array().unwrap()
    }
    pub fn frames(&self, k: &str) -> i64 {
        let n = self.stat(k).max(0);
        table(1)["frames"][&self.class][k]
            .as_array()
            .unwrap()
            .iter()
            .rev()
            .find(|t| n >= t[0].as_i64().unwrap())
            .map(|t| t[1].as_i64().unwrap())
            .unwrap_or(13)
    }
    pub fn level(&self, k: &str) -> i64 {
        (self.skills.get(k).copied().unwrap_or(1) + self.stat("level")).clamp(1, 80)
    }
    fn active(&self, k: &str) -> i64 {
        self.buffs.get(k).copied().unwrap_or(0)
    }
    pub fn hurt(&mut self, amount: i64, el: &str, burn: i64, roll: i64) {
        if roll < self.block() {
            self.lock = self.frames("fbr");
            self.last = json!({"blocked":true});
            return;
        }
        let spent = burn;
        self.mp = (self.mp - spent).max(0);
        let shield = if self.active("veil") > 0 {
            (amount / 2).min(self.mp)
        } else {
            0
        };
        self.mp -= shield;
        let res = (self.stat(&format!("{el}_res")) - [0, 40, 100][self.diff()]).clamp(-100, 75);
        let lost = (amount - shield) * (100 - res) / 100;
        self.hp = (self.hp - lost).max(0);
        self.flash(
            Style::Hit,
            (self.x, self.y),
            (self.x, self.y),
            el,
            -lost,
            14,
        );
        if lost >= self.max_hp() / 12 {
            self.lock = self.frames("fhr");
        }
        self.last = json!({"lost":lost,"absorbed":shield,"blocked":false});
    }
    pub fn target(&self, a: &V) -> R<usize> {
        if let Some(id) = a.get("target") {
            return self
                .enemies
                .iter()
                .position(|m| Some(m.id as u64) == id.as_u64())
                .ok_or("target");
        }
        self.enemies
            .iter()
            .enumerate()
            .filter(|(_, m)| m.hp > 0)
            .min_by_key(|(_, m)| distance(self.x, self.y, m))
            .map(|(i, _)| i)
            .ok_or("empty")
    }
    pub fn hit(&mut self, n: usize, power: i64, el: &str) -> i64 {
        let enemy = &self.enemies[n];
        if enemy.hp <= 0 || self.hp <= 0 {
            return 0;
        }
        let raw = enemy.res.get(el).copied().unwrap_or(0);
        let aura = if el == "physical" {
            self.active("frail") + self.active("dusk")
        } else {
            self.stat("aura") + self.active("tarnish")
        };
        let pierce = self.stat(&format!("{el}_pen"))
            + if el == "cold" {
                self.active("mastery")
            } else {
                0
            };
        let eff = resist(raw, aura, pierce, self.stat(&format!("rift_{el}")) > 0);
        let loss = (power * (100 - eff) / 100).min(enemy.hp).max(0);
        let feed = if el == "physical" {
            loss * self.stat("leech").clamp(0, 100) / 100 / (self.diff() + 1) as i64
        } else {
            0
        };
        self.hp = (self.hp + feed).min(self.max_hp());
        let at = (enemy.x, enemy.y);
        self.enemies[n].hp -= loss;
        self.flash(Style::Hit, at, at, el, loss, 13);
        if self.enemies[n].elite.iter().any(|k| k == "sparkback") && loss > 0 {
            self.hurt(8, "spark", 0, 100);
        }
        self.last = json!({"loss":loss,"resist":eff,"leech":feed,"element":el});
        loss
    }
    fn charge(&mut self, channel: &str, cost: i64) -> R<()> {
        req(self.lock == 0 && self.mp >= cost)?;
        self.mp -= cost;
        self.lock = self.frames(channel);
        Ok(())
    }
    pub fn explode(&mut self) -> R<()> {
        let c = self.corpses.pop().ok_or("remains")?;
        let base = c.base;
        let pct = 70 + (self.random() % 51) as i64;
        let half = base * pct / 100 / 2;
        let mut sum = 0;
        self.flash(Style::Nova, (c.x, c.y), (c.x, c.y), "fire", 0, 16);
        let cells = space::Cells::new(&self.enemies);
        for n in cells.query(c.x, c.y, 6) {
            if self.hp > 0 {
                sum += self.hit(n, half, "physical");
                sum += self.hit(n, half, "fire");
            }
        }
        self.last = json!({"loss":sum,"roll":pct,"base":base});
        Ok(())
    }
    fn cast(&mut self, a: &V) -> R<()> {
        let k = strv(a, "skill");
        let def = self.school().iter().find(|v| v["name"] == k);
        req(def.is_some() || k == "blink" && self.stat("blink") > 0)?;
        let d = def.unwrap_or(&V::Null);
        let el = strv(d, "element");
        let l = self.level(k);
        let synergy = self.skills.get(strv(d, "synergy")).copied().unwrap_or(0);
        let base = (int(d, "base", 0) + 6 * l + self.stat("power")) * (100 + 5 * synergy) / 100;
        self.charge(
            if ["cadence", "brace", "fan"].contains(&k) {
                "ias"
            } else {
                "fcr"
            },
            8 + l,
        )?;
        self.last = json!({"skill":k,"power":base});
        match k {
            "raise" | "clay" | "coil" | "relay" | "echo" => {
                let kind = if k == "raise" { "bone" } else { k };
                if k == "raise" {
                    req(self.minions.iter().filter(|m| m.kind == "bone").count()
                        < (l.min(40) as usize))?;
                } else {
                    self.minions.retain(|m| m.kind != kind);
                }
                let id = self.uid();
                let hp = 60 + 20 * l;
                self.minions.push(Actor {
                    id,
                    kind: kind.into(),
                    hp,
                    max_hp: hp,
                    x: self.x,
                    y: self.y,
                    damage: base,
                    level: l,
                    ..Default::default()
                });
            }
            "focus" | "rush" | "verdict" | "bastion" | "rime" | "mastery" | "veil" | "ward"
            | "frail" | "tarnish" | "dusk" | "bore" | "haste" | "fade" | "parry" => {
                match k {
                    "haste" => {
                        self.buffs.remove("fade");
                    }
                    "fade" => {
                        self.buffs.remove("haste");
                    }
                    "frail" | "dusk" | "tarnish" => {
                        for t in ["frail", "dusk", "tarnish"] {
                            self.buffs.remove(t);
                        }
                    }
                    _ => {}
                }
                self.buffs.insert(
                    k.into(),
                    match k {
                        "focus" | "frail" => 100,
                        "dusk" => 50,
                        "veil" => 1,
                        "verdict" => 85,
                        "tarnish" => 60,
                        "mastery" => 35,
                        _ => base / 3,
                    },
                );
                self.invalidate();
                self.flash(Style::Oath, (self.x, self.y), (self.x, self.y), el, 0, 20);
                if k == "rime" || k == "dusk" {
                    for m in &mut self.enemies {
                        m.slow = 75;
                    }
                }
            }
            "blink" => {
                let x = range(a, "x", 0, 19)?;
                let y = range(a, "y", 0, 11)?;
                req(!self.walls.contains(&(x, y)) && (x < 16 || y < 8 || self.enemies.is_empty()))?;
                self.flash(Style::Blink, (self.x, self.y), (x, y), "arc", 0, 16);
                self.x = x;
                self.y = y;
                self.reveal();
            }
            "salvage" => {
                let m = self.corpses.pop().ok_or("remains")?;
                self.hp = (self.hp + m.base / 4).min(self.max_hp());
                self.flash(
                    Style::Mend,
                    (m.x, m.y),
                    (self.x, self.y),
                    "rot",
                    m.base / 4,
                    18,
                );
            }
            "burst" => self.explode()?,
            "pulse" => {
                self.flash(
                    Style::Wave,
                    (self.x, self.y),
                    (self.x, self.y),
                    "spark",
                    0,
                    18,
                );
                for m in &mut self.enemies {
                    let floor =
                        ([1, m.max_hp * 33 / 100, m.max_hp / 2][match self.difficulty.as_str() {
                            "Hell" => 2,
                            "Nightmare" => 1,
                            _ => 0,
                        }])
                        .max(1);
                    m.hp = (m.hp - (m.hp / 4).max(1)).max(floor.min(m.hp));
                }
            }
            "caldera" | "sleet" | "orbit" | "shards" | "snare" => {
                let t = self.target(a)?;
                let m = &self.enemies[t];
                req(self.effects.len() + 5 <= 2000)?;
                let power = if k == "orbit" {
                    base * (100 + self.active("focus") / 2) / 100
                } else {
                    base
                };
                for j in 0..if k == "shards" { 5 } else { 1 } {
                    self.effects.push(Fx {
                        x: m.x,
                        y: m.y,
                        dx: (j % 3) - 1,
                        dy: j / 3,
                        ttl: match k {
                            "orbit" => 12,
                            "shards" => 4,
                            "caldera" => 18,
                            _ => 20,
                        },
                        power,
                        kind: k.into(),
                        element: el.into(),
                    });
                }
            }
            _ => {
                let n = self.target(a)?;
                let hits = match k {
                    "cadence" => 3,
                    "arcchain" | "fan" => 3 + (self.active("bore") > 0) as usize,
                    "lance" | "flare" | "marrow" => self.enemies.len(),
                    _ => 1,
                };
                let (x, y) = (self.enemies[n].x, self.enemies[n].y);
                let mut origin = (self.x, self.y);
                for j in 0..hits {
                    let t = if k == "cadence" {
                        n
                    } else {
                        (n + j) % self.enemies.len()
                    };
                    if j >= self.enemies.len() && k != "cadence" {
                        break;
                    }
                    if k == "flare" && distance(x, y, &self.enemies[t]) > 2 {
                        continue;
                    }
                    let at = (self.enemies[t].x, self.enemies[t].y);
                    let style = match k {
                        "flare" => Style::Nova,
                        "arcchain" => Style::Bolt,
                        "lance" | "marrow" => Style::Beam,
                        "fan" => Style::Arrow,
                        _ => Style::Strike,
                    };
                    self.flash(style, origin, at, el, 0, 12);
                    if k == "arcchain" {
                        origin = at;
                    }
                    self.hit(t, if j == 0 { base } else { base / 2 }, el);
                }
            }
        }
        self.reap();
        Ok(())
    }
    pub fn action(&mut self, a: &V) -> R<()> {
        match strv(a, "op") {
            "cast" => self.cast(a)?,
            // Earn one investable rank per 50 XP. Existing cross-school links
            // are recomputed on the next cast. Changing rank never mutates old summons.
            "train" => {
                let key = strv(a, "skill");
                req(self.xp / 50 > self.trained && self.school().iter().any(|e| e["name"] == key))?;
                let v = self.skills.entry(key.into()).or_insert(1);
                req(*v < 40)?;
                *v += 1;
                self.trained += 1;
                self.refresh()?;
            }
            "move" | "run" => {
                let dx = range(a, "dx", -1, 1)?;
                let dy = range(a, "dy", -1, 1)?;
                req(self.snared == 0 || dx == 0 && dy == 0)?;
                self.running = a["op"] == "run";
                for _ in 0..if self.running { 2 } else { 1 } {
                    let next = (self.x + dx, self.y + dy);
                    if !(0..20).contains(&next.0)
                        || !(0..12).contains(&next.1)
                        || self.walls.contains(&next)
                    {
                        break;
                    }
                    self.x = next.0;
                    self.y = next.1;
                    self.reveal();
                }
            }
            "attack" | "shoot" => {
                if self.enemies.is_empty() {
                    return Ok(());
                }
                let n = self.target(a)?;
                let ranged = a["op"] == "shoot";
                req(ranged || distance(self.x, self.y, &self.enemies[n]) <= 2)?;
                self.charge("ias", 0)?;
                let power = (if ranged { 96 } else { 140 }) + self.stat("power") + self.xp / 30;
                let element = if ranged {
                    ["arc", "cold", "rot", "spark"]
                        [CLASSES.iter().position(|&c| c == self.class).unwrap()]
                } else {
                    "physical"
                };
                self.flash(
                    if ranged { Style::Arrow } else { Style::Strike },
                    (self.x, self.y),
                    (self.enemies[n].x, self.enemies[n].y),
                    element,
                    0,
                    8,
                );
                if self.random() % 100 < 95 {
                    self.hit(n, power, element);
                    self.reap();
                }
            }
            "impact" => {
                let n = self.target(a)?;
                let el = strv(a, "element");
                req(ELEMENTS.contains(&el))?;
                self.charge("fcr", range(a, "cost", 0, 5000)?)?;
                self.flash(
                    Style::Beam,
                    (self.x, self.y),
                    (self.enemies[n].x, self.enemies[n].y),
                    el,
                    0,
                    10,
                );
                self.hit(n, range(a, "amount", 1, 1000000)? + self.stat("power"), el);
                self.reap();
            }
            "receive" => {
                let el = strv(a, "element");
                req(ELEMENTS.contains(&el))?;
                self.hurt(
                    range(a, "amount", 0, 1000000)?,
                    el,
                    if a.get("burn").is_none() {
                        0
                    } else {
                        range(a, "burn", 0, 1000000)?
                    },
                    if a.get("roll").is_none() {
                        100
                    } else {
                        range(a, "roll", 0, 100)?
                    },
                );
            }
            "socket" => self.socket(strv(a, "id"), range(a, "rune", 1, 20)?)?,
            "spawn" => self.spawn_custom(a)?,
            "next" => {
                req(self.enemies.is_empty() && self.zone < 20)?;
                self.enter(self.zone + if self.mode == "Rush" { 4 } else { 1 });
            }
            "difficulty" => {
                let k = strv(a, "value");
                req(["Normal", "Nightmare", "Hell"].contains(&k))?;
                self.difficulty = k.into();
                self.enter(if self.mode == "Rush" { 4 } else { 1 });
            }
            "key" => {
                req(self.keys < 3)?;
                self.keys += 1;
            }
            "uber" => {
                req(self.keys >= 3)?;
                self.keys -= 3;
                self.enter(21);
            }
            _ => self.economy(a)?,
        }
        Ok(())
    }
}
#[test]
fn boundaries() {
    assert_eq!(resist(110, 0, 40, false), 100);
    assert_eq!(resist(110, 85, 40, false), 53);
    assert_eq!(resist(140, 85, 40, true), 38);
}
