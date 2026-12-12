use super::*;

fn award(s: &mut Stats, k: &str, n: i64) {
    *s.entry(k.to_owned()).or_default() += n;
}
fn apply(s: &mut Stats, e: &V) {
    award(s, strv(e, "stat"), int(e, "value", 0));
}
fn overlap(a: &Item, b: &Item) -> bool {
    a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
}
fn gear() -> &'static V {
    &table(7)["gear"]
}
fn word(i: &Item) -> Option<&'static V> {
    gear()["words"].as_array()?.iter().find(|w| {
        w["base"] == i.base
            && w["runes"] == json!(i.runes)
            && i.sockets == i.runes.len()
            && matches!(i.quality.as_str(), "plain" | "fine")
    })
}
impl World {
    pub fn invalidate(&mut self) {
        self.cached.take();
        self.hire_stats.take();
    }
    pub fn merc_bonuses(&self) -> &Stats {
        self.hire_stats.get_or_init(|| {
            let mut s = Stats::default();
            if self.merc_hp > 0 {
                for i in self.items.iter().filter(|i| i.slot.starts_with("merc_")) {
                    for (k, n) in &i.stats {
                        award(&mut s, k, *n);
                    }
                    if i.quality == "unique" {
                        if let Some(u) = gear()["uniques"]
                            .as_array()
                            .unwrap()
                            .iter()
                            .find(|u| u["name"] == i.kind)
                        {
                            apply(&mut s, u);
                        }
                    }
                    if !i.word.is_empty() {
                        if let Some(w) = word(i) {
                            apply(&mut s, w);
                        }
                    }
                    // Individual rune power belongs to active hero gear only.
                }
            }
            s
        })
    }
    pub fn bonuses(&self) -> &Stats {
        self.cached.get_or_init(|| self.collect_stats())
    }
    fn collect_stats(&self) -> Stats {
        let mut s = self.stats.clone();
        s.retain(|k, _| !k.starts_with("rift_"));
        let mut parts: Stats = Map::new();
        for i in &self.items {
            if i.slot == "stash" || i.slot.starts_with("merc_") && self.merc_hp <= 0 {
                continue;
            }
            if i.slot == "bag" {
                if i.base != "charm" {
                    continue;
                }
                let c = &gear()["charms"][&i.kind];
                if let Some(k) = c[1].as_str() {
                    award(&mut s, k, c[2].as_i64().unwrap());
                }
                if let Some(k) = i.kind.strip_prefix("rift_") {
                    if self.mode == "Ladder" && ELEMENTS.contains(&k) && !s.contains_key(&i.kind) {
                        s.insert(i.kind.clone(), 1);
                        award(&mut s, &format!("{k}_res"), -75);
                    }
                }
                continue;
            }
            if i.slot == "hand" && self.second || i.slot == "off" && !self.second {
                continue;
            }
            let ally = i.slot.starts_with("merc_");
            for (k, &v) in &i.stats {
                if (!ally || k == "aura") && !k.starts_with("rift_") {
                    award(&mut s, k, v);
                }
            }
            if !ally {
                for r in &i.runes {
                    award(&mut s, "power", *r);
                }
            }
            if i.quality == "unique" {
                if let Some(e) = gear()["uniques"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .find(|u| u["name"] == i.kind)
                {
                    if !ally || e["stat"] == "aura" {
                        apply(&mut s, e);
                    }
                }
            }
            if i.quality == "set" && !ally && matches!(i.slot.as_str(), "head" | "body" | "hand") {
                award(&mut parts, &i.kind, 1);
            }
            if !i.word.is_empty() {
                if let Some(w) = word(i) {
                    if !ally || w["stat"] == "aura" {
                        apply(&mut s, w);
                    }
                }
            }
        }
        for set in gear()["sets"].as_array().unwrap() {
            if set["owner"] == self.class {
                let n = *parts.get(strv(set, "name")).unwrap_or(&0) as usize;
                for e in set["tiers"].as_array().unwrap().iter().take(n) {
                    award(&mut s, e[0].as_str().unwrap(), e[1].as_i64().unwrap());
                }
            }
        }
        if self.merc_hp > 0 && self.merc == "pike" {
            award(&mut s, "aura", 20);
        }
        for (k, n) in &self.buffs {
            match k.as_str() {
                "verdict" => award(&mut s, "aura", *n),
                "rush" | "haste" => award(&mut s, "ias", *n),
                "bastion" => award(&mut s, "armor", *n),
                "parry" => award(&mut s, "block", *n),
                "fade" => {
                    for e in ELEMENTS {
                        award(&mut s, &format!("{e}_res"), *n)
                    }
                }
                _ => {}
            }
        }
        s
    }
    pub fn stat(&self, k: &str) -> i64 {
        *self.bonuses().get(k).unwrap_or(&0)
    }
    pub fn max_hp(&self) -> i64 {
        1000 + self.stat("life") + self.stat("vitality") * 3
    }
    pub fn max_mp(&self) -> i64 {
        600 + self.stat("mana") + self.stat("energy") * 2
    }
    pub fn block(&self) -> i64 {
        (self.stat("block") + 30).clamp(0, 75) / if self.running { 3 } else { 1 }
    }
    pub fn valid_items(&self) -> R<()> {
        let mut ids = Set::new();
        let mut slots = Set::new();
        for (n, i) in self.items.iter().enumerate() {
            req(clamp_name(&i.id)
                && ids.insert(&i.id)
                && (1..=10).contains(&i.w)
                && (1..=4).contains(&i.h))?;
            req(i.strength >= 0 && i.dexterity >= 0)?;
            if i.base == "charm" {
                let height = gear()["charms"][&i.kind][0].as_i64().or_else(|| {
                    i.kind
                        .strip_prefix("rift_")
                        .filter(|k| ELEMENTS.contains(k))
                        .map(|_| 3)
                });
                req(i.w == 1 && height == Some(i.h))?;
            }
            req((0..=100).contains(&i.durability) && (0..=10000).contains(&i.rank))?;
            req(i.sockets <= 6
                && i.runes.len() <= i.sockets
                && i.runes.iter().all(|r| (1..=20).contains(r)))?;
            req(
                ["plain", "fine", "magic", "rare", "unique", "set", "crafted"]
                    .contains(&i.quality.as_str())
                    && i.stats.values().all(|v| (-500..=5000).contains(v)),
            )?;
            req([
                "blade", "bow", "polearm", "spear", "helm", "coat", "shield", "charm", "ore",
            ]
            .contains(&i.base.as_str()))?;
            req(i.word.is_empty() || word(i).is_some_and(|w| w["name"] == i.word))?;
            if i.slot == "bag" {
                req((0..=10 - i.w).contains(&i.x) && (0..=4 - i.h).contains(&i.y))?;
                req(self.items[..n]
                    .iter()
                    .all(|j| j.slot != "bag" || !overlap(i, j)))?;
            } else if i.slot != "stash" {
                req(slots.insert(&i.slot))?;
                let slot = i.slot.strip_prefix("merc_").unwrap_or(&i.slot);
                if i.slot.starts_with("merc_") {
                    req(!self.merc.is_empty() && ["head", "body", "hand"].contains(&slot))?;
                }
                req(match slot {
                    "head" => i.base == "helm",
                    "body" => i.base == "coat",
                    "guard" => i.base == "shield",
                    "hand" | "off" => {
                        matches!(i.base.as_str(), "blade" | "spear" | "polearm" | "bow")
                    }
                    _ => false,
                })?;
                req(i.strength <= 50 + self.stats.get("strength").unwrap_or(&0)
                    && i.dexterity <= 50 + self.stats.get("dexterity").unwrap_or(&0))?;
            }
        }
        for i in &self.loot {
            req(clamp_name(&i.id)
                && ids.insert(&i.id)
                && i.w == 1
                && i.h == 1
                && (1..=20).contains(&i.rank))?;
        }
        Ok(())
    }
    pub fn refresh(&mut self) -> R<()> {
        self.invalidate();
        self.valid_items()?;
        req(self.max_hp() > 0 && self.max_mp() > 0)?;
        self.hp = self.hp.min(self.max_hp());
        self.mp = self.mp.min(self.max_mp());
        let cap = self.level("raise").clamp(1, 40) as usize;
        let mut n = 0;
        self.minions.retain(|m| {
            if m.kind != "bone" {
                return true;
            }
            n += 1;
            n <= cap
        });
        Ok(())
    }
    pub fn grant(&mut self, p: &V) -> R<()> {
        let mut i: Item = serde_json::from_value(p.clone()).map_err(|_| "item")?;
        req(i.word.is_empty()
            && i.runes.is_empty()
            && self.items.len() < 200
            && !self.loot.iter().any(|d| d.id == i.id))?;
        if i.base.is_empty() {
            i.base = "blade".into();
        }
        if i.quality.is_empty() {
            i.quality = "plain".into();
        }
        if i.slot.is_empty() {
            i.slot = "bag".into();
        }
        if p.get("w").is_none() {
            i.w = 1;
        }
        if p.get("h").is_none() {
            i.h = 1;
        }
        if i.base == "charm" {
            let c = &gear()["charms"][&i.kind];
            req(!c.is_null()
                || i.kind
                    .strip_prefix("rift_")
                    .is_some_and(|s| ELEMENTS.contains(&s)))?;
            i.w = 1;
            i.h = c[0].as_i64().unwrap_or(3);
        }
        i.durability = int(p, "durability", 100);
        self.items.push(i);
        self.refresh()
    }
    pub fn socket(&mut self, id: &str, rune: i64) -> R<()> {
        let i = self
            .items
            .iter_mut()
            .find(|i| i.id == id)
            .ok_or("missing")?;
        req((1..=20).contains(&rune) && i.runes.len() < i.sockets)?;
        i.runes.push(rune);
        if let Some(w) = word(i) {
            let restricted = gear()["words"].as_array().unwrap()[..6].contains(w);
            if !restricted || self.mode == "Ladder" {
                i.word = strv(w, "name").into();
            }
        }
        self.refresh()
    }
    pub fn cube(&mut self, p: &V) -> R<()> {
        let k = strv(p, "recipe");
        let id = strv(p, "id");
        let i = self
            .items
            .iter_mut()
            .find(|i| i.id == id && i.slot == "bag")
            .ok_or("missing")?;
        req(p.get("cancel").is_none_or(V::is_boolean))?;
        if p["cancel"] == true {
            return Ok(());
        }
        req(self.gold >= 25)?;
        match k {
            "fuse" => {
                req(i.rank < 20)?;
                i.rank += 1;
            }
            "drill" => {
                req(i.sockets == 0)?;
                i.sockets = 4;
            }
            "wash" => {
                req(i.quality == "magic")?;
                i.stats = Map::from([("mana".into(), 25)]);
            }
            "temper" => {
                req(i.quality == "unique")?;
                i.rank += 2;
            }
            "craft" => i.quality = "crafted".into(),
            "dye" => i.quality = "magic".into(),
            "mend" => i.durability = 100,
            "polish" => award(&mut i.stats, "power", 5),
            "rewind" => {
                i.runes.clear();
                i.word.clear();
            }
            "alloy" => i.quality = "fine".into(),
            "inlay" => award(&mut i.stats, "life", 20),
            "distill" => {
                req(i.rank > 0)?;
                i.rank -= 1;
                self.belt[0] = 4;
            }
            _ => return Err("recipe"),
        }
        if !i.word.is_empty() && word(i).is_none() {
            i.word.clear();
        }
        self.gold -= 25;
        self.refresh()
    }
    pub fn roll(&mut self) -> Item {
        let mut id = self.uid();
        while self.items.iter().any(|it| it.id == format!("t{id}")) {
            id = self.uid();
        }
        let mut i = Item {
            id: format!("t{id}"),
            base: "blade".into(),
            slot: "bag".into(),
            w: 1,
            h: 1,
            durability: 70,
            rank: (self.random() % 20 + 1) as i64,
            ..Default::default()
        };
        let tc = self.random() % 100;
        i.quality = if tc < 45 {
            "magic"
        } else if tc < 85 {
            "rare"
        } else if tc < 94 {
            "fine"
        } else if tc < 98 {
            "set"
        } else {
            "unique"
        }
        .into();
        if matches!(i.quality.as_str(), "set" | "unique") {
            let list = gear()[format!("{}s", i.quality)].as_array().unwrap();
            i.kind = strv(&list[self.random() as usize % list.len()], "name").into();
        }
        for _ in 0..match i.quality.as_str() {
            "magic" => 1,
            "rare" => 3,
            _ => 0,
        } {
            let aff = &table(4)["affixes"][(self.random() % 64) as usize];
            let lo = int(aff, "min", 1);
            let n = lo + (self.random() as i64 % (int(aff, "max", 1) - lo + 1));
            i.affixes.push(strv(aff, "name").into());
            award(&mut i.stats, strv(aff, "stat"), n);
        }
        i
    }
    pub fn economy(&mut self, a: &V) -> R<()> {
        let id = strv(a, "id");
        let op = strv(a, "op");
        match op {
            "hire" => {
                req(["bow", "pike", "maul"].contains(&strv(a, "kind")) && self.gold >= 50)?;
                self.merc = strv(a, "kind").into();
                self.merc_hp = 300;
                self.gold -= 50;
            }
            "merc_hit" => {
                req(self.merc_hp > 0)?;
                self.merc_hp = (self.merc_hp - range(a, "amount", 1, 10000)?).max(0);
            }
            "revive" => {
                req(self.merc_hp == 0 && !self.merc.is_empty() && self.gold >= 100)?;
                self.gold -= 100;
                self.merc_hp = 300;
            }
            // Supplies and refitting give campaigns access to bases without changing
            // the original treasure sequence or its archived rank rolls.
            "refill" => {
                let cost = self.belt.iter().map(|v| (4 - v) * 5).sum::<i64>();
                req(cost > 0 && self.gold >= cost)?;
                self.gold -= cost;
                self.belt.fill(4);
            }
            "order" => {
                let base = strv(a, "base");
                let mut kind = "";
                let mut cost = 55;
                if base == "charm" {
                    kind = strv(a, "kind");
                    cost = match kind {
                        "chip" => 70,
                        "tile" => 110,
                        "tablet" => 150,
                        _ => {
                            req(self.mode == "Ladder" && kind.starts_with("rift_"))?;
                            210
                        }
                    };
                }
                req(self.gold >= cost)?;
                let mut order_id;
                loop {
                    order_id = format!("f{}", self.uid());
                    if !self.items.iter().any(|v| v.id == order_id) {
                        break;
                    }
                }
                self.grant(&json!({"base":base,"kind":kind,"id":order_id,
                    "x":range(a,"x",0,9)?,"y":range(a,"y",0,3)?}))?;
                self.gold -= cost;
            }
            "swap" => self.second = !self.second,
            "drink" => {
                let n = range(a, "column", 0, 3)? as usize;
                req(self.belt[n] > 0)?;
                self.belt[n] -= 1;
                if n < 2 {
                    self.hp = (self.hp + 180).min(self.max_hp())
                } else {
                    self.mp = (self.mp + 100).min(self.max_mp())
                }
            }
            "buy" | "gamble" | "pickup" => {
                let cost = match op {
                    "buy" => 40,
                    "gamble" => 80,
                    _ => 0,
                };
                req(self.gold >= cost && self.items.len() < 200)?;
                self.gold -= cost;
                let mut i = if op == "pickup" {
                    req(!self.loot.is_empty())?;
                    let drop = self.loot.remove(0);
                    self.grounds.remove(&drop.id);
                    drop
                } else {
                    self.roll()
                };
                if op == "buy" {
                    i.quality = "plain".into();
                    i.stats.clear();
                    i.affixes.clear();
                    i.kind.clear();
                }
                i.x = range(a, "x", 0, 9)?;
                i.y = range(a, "y", 0, 3)?;
                self.items.push(i);
            }
            _ => {
                let n = self
                    .items
                    .iter()
                    .position(|i| i.id == id)
                    .ok_or("missing")?;
                let i = &mut self.items[n];
                match op {
                    "refit" => {
                        req(self.gold >= 35
                            && i.slot == "bag"
                            && i.base != "charm"
                            && i.runes.is_empty())?;
                        let base = strv(a, "base");
                        req(base != "charm")?;
                        i.base = base.into();
                        self.gold -= 35;
                    }
                    "sell" => {
                        self.gold += 20;
                        self.items.remove(n);
                    }
                    "repair" => {
                        req(self.gold >= 10)?;
                        self.gold -= 10;
                        i.durability = 100;
                    }
                    "equip" | "stash" | "unequip" => {
                        let s = match op {
                            "equip" => strv(a, "slot"),
                            "stash" => "stash",
                            _ => "bag",
                        };
                        i.slot = s.into();
                        if s == "bag" {
                            i.x = range(a, "x", 0, 9)?;
                            i.y = range(a, "y", 0, 3)?;
                        }
                    }
                    _ => return Err("op"),
                }
            }
        }
        self.refresh()
    }
}
