//! Regressions at the boundaries between the field notebooks.
#![cfg(test)]
use super::*;

fn lab(hero: &str) -> World {
    World::create(4310, &json!({"class":hero,"lab":true})).unwrap()
}
fn cast(w: &mut World, k: &str) {
    while w.lock > 0 {
        w.step();
    }
    w.action(&json!({"op":"cast","skill":k,"x":5,"y":2}))
        .unwrap();
}
fn dummy(w: &mut World, n: i64) {
    w.spawn_custom(&json!({"base":n})).unwrap();
}
#[test]
fn every_skill_cost_and_lock() {
    for hero in CLASSES {
        let school = lab(hero).school();
        assert_eq!(school.len(), 9);
        let mut counts = [0; 3];
        for entry in school {
            counts[entry["school"].as_u64().unwrap() as usize] += 1;
            let mut w = lab(hero);
            dummy(&mut w, 10);
            dummy(&mut w, 1000);
            w.hit(0, 100, "physical");
            w.reap();
            let skill = strv(entry, "name");
            cast(&mut w, skill);
            let channel = if ["cadence", "fan", "brace"].contains(&skill) {
                "ias"
            } else {
                "fcr"
            };
            assert_eq!(w.lock, w.frames(channel), "{skill}");
            assert_eq!(w.mp, 591, "{skill}");
            for _ in 0..24 {
                w.step();
            }
            w.validate().unwrap();
        }
        assert_eq!(counts, [3; 3]);
    }
}
#[test]
fn exact_threshold_steps() {
    for hero in CLASSES {
        for k in ["fcr", "fhr", "ias", "fbr"] {
            let mut w = lab(hero);
            let mut last = w.frames(k);
            for row in table(1)["frames"][hero][k].as_array().unwrap() {
                let at = row[0].as_i64().unwrap();
                w.stats.insert(k.into(), at - 1);
                w.invalidate();
                assert_eq!(w.frames(k), last);
                last = row[1].as_i64().unwrap();
                w.stats.insert(k.into(), at);
                w.invalidate();
                assert_eq!(w.frames(k), last);
            }
        }
    }
}
#[test]
fn aura_is_live_while_bones_keep_their_rank() {
    let mut w = lab("Ossuary");
    w.grant(&json!({"id":"staff","slot":"hand","stats":{"level":3}}))
        .unwrap();
    for _ in 0..4 {
        cast(&mut w, "raise");
    }
    w.action(&json!({"op":"swap"})).unwrap();
    assert_eq!(w.minions.len(), 1);
    assert_eq!((w.minions[0].level, w.minions[0].hp), (4, 140));
    w.action(&json!({"op":"hire","kind":"pike"})).unwrap();
    w.grant(&json!({"id":"sun","slot":"merc_hand","stats":{"aura":85}}))
        .unwrap();
    for _ in 0..12 {
        assert_eq!(w.stat("aura"), 105);
        w.action(&json!({"op":"stash","id":"sun"})).unwrap();
        assert_eq!(w.stat("aura"), 20);
        w.action(&json!({"op":"equip","id":"sun","slot":"merc_hand"}))
            .unwrap();
    }
    w.action(&json!({"op":"merc_hit","amount":300})).unwrap();
    assert_eq!(w.stat("aura"), 0);
    w.action(&json!({"op":"revive"})).unwrap();
    assert_eq!(w.stat("aura"), 105);
}
#[test]
fn damage_pipeline_separates_ward_burn_and_piercing() {
    let mut w = World::create(
        92,
        &json!({"class":"Arcanist","mode":"Ladder","lab":true,
        "stats":{"fire_res":50,"cold_pen":10,"aura":85}}),
    )
    .unwrap();
    cast(&mut w, "veil");
    w.hurt(200, "fire", 12, 100);
    assert_eq!((w.hp, w.mp), (950, 479));
    cast(&mut w, "mastery");
    w.spawn_custom(&json!({"base":1000,"res":{"cold":145}}))
        .unwrap();
    assert_eq!(w.hit(0, 100, "cold"), 0);
    w.grant(&json!({"id":"ice","base":"charm","kind":"rift_cold"}))
        .unwrap();
    assert_eq!(w.stat("cold_res"), -75);
    assert_eq!(w.hit(0, 100, "cold"), 67);
    let mut normal = World::load(&w.save("v14").unwrap(), true).unwrap();
    assert_eq!(normal.stat("cold_res"), 0);
    assert_eq!(normal.hit(0, 100, "cold"), 0);
}
#[test]
fn corpse_measure_and_floors() {
    for (difficulty, floor) in [("Normal", 1), ("Nightmare", 330), ("Hell", 500)] {
        let mut a = World::create(
            3,
            &json!({"lab":true,"difficulty":difficulty,"class":"Arcanist"}),
        )
        .unwrap();
        dummy(&mut a, 1000);
        for _ in 0..28 {
            cast(&mut a, "pulse");
        }
        assert_eq!(a.enemies[0].hp, floor);
    }
    for players in 1..=8 {
        let mut w =
            World::create(7, &json!({"players":players,"lab":true,"class":"Ossuary"})).unwrap();
        dummy(&mut w, 200);
        dummy(&mut w, 5000);
        w.hit(0, 3000, "physical");
        w.reap();
        assert_eq!(w.loot.len(), 1 + players / 4);
        w.enemies[0].res.insert("fire".into(), 50);
        cast(&mut w, "burst");
        let n = int(&w.last, "roll", 0);
        assert_eq!(int(&w.last, "loss", 0), n + n / 2);
        assert!(w.explode().is_err());
    }
}
#[test]
fn forge_boundaries_and_retired_ladder() {
    for (n, word) in table(7)["gear"]["words"]
        .as_array()
        .unwrap()
        .iter()
        .enumerate()
    {
        for mode in ["Standard", "Ladder"] {
            let mut w = World::create(70, &json!({"mode":mode})).unwrap();
            let runes = word["runes"].as_array().unwrap();
            w.grant(&json!({"id":"ore","base":word["base"],"sockets":runes.len()}))
                .unwrap();
            for rank in runes {
                w.socket("ore", rank.as_i64().unwrap()).unwrap();
            }
            let legacy = World::load(&w.save("v10").unwrap(), true).unwrap();
            assert_eq!(legacy.mode, "Standard");
            let name = if n < 6 && mode == "Standard" {
                ""
            } else {
                strv(word, "name")
            };
            assert_eq!(legacy.items[0].word, name);
            assert_eq!(legacy.items[0].runes, w.items[0].runes);
        }
    }
}
#[test]
fn spell_mutual_exclusion_and_crossing() {
    let mut w = lab("Strider");
    cast(&mut w, "haste");
    cast(&mut w, "fade");
    assert!(!w.buffs.contains_key("haste"));
    cast(&mut w, "haste");
    assert!(!w.buffs.contains_key("fade"));
    let mut g = Game {
        w: lab("Arcanist"),
        dead: Set::new(),
    };
    dummy(&mut g.w, 50);
    let before = g.w.view();
    assert!(g.run(&json!({"method":"issue_actions","params":{"actions":[{"op":"cast","skill":"blink","x":17,"y":10}]}})).is_err());
    assert_eq!(before, g.w.view());
}
#[test]
fn cube_transactions_and_paid_refits() {
    let mut g = Game {
        w: lab("Strider"),
        dead: Set::new(),
    };
    g.w.grant(&json!({"id":"crest","quality":"unique","kind":"dew"}))
        .unwrap();
    let before = g.w.view();
    g.run(
        &json!({"method":"cube_transmute","params":{"id":"crest","recipe":"temper","cancel":true}}),
    )
    .unwrap();
    assert_eq!(before, g.w.view());
    assert!(g
        .run(&json!({"method":"cube_transmute","params":{"id":"crest","recipe":"wash"}}))
        .is_err());
    assert_eq!(before, g.w.view());
    g.w.action(&json!({"op":"refit","id":"crest","base":"helm"}))
        .unwrap();
    g.w.action(&json!({"op":"equip","id":"crest","slot":"head"}))
        .unwrap();
    assert_eq!((g.w.stat("armor"), g.w.gold), (90, 465));
    g.w.action(&json!({"op":"drink","column":3})).unwrap();
    g.w.action(&json!({"op":"refill"})).unwrap();
    assert_eq!((g.w.gold, g.w.belt[3]), (460, 4));
}
#[test]
fn direct_run_and_resume_agree_on_drops_and_inputs() {
    let mut w = World::create(733, &json!({"class":"Arcanist","zone":16})).unwrap();
    cast(&mut w, "sleet");
    w.step();
    let mut b = World::load(&w.save("current").unwrap(), false).unwrap();
    for i in 0..134 {
        if i % 18 == 0 && w.lock == 0 {
            for p in [&mut w, &mut b] {
                p.action(&json!({"op":"shoot"})).unwrap();
            }
        }
        w.step();
        b.step();
        assert_eq!(w.hash(), b.hash());
    }
    assert_eq!(w.view(), b.view());
}
#[test]
fn composed_frames_never_roll_game_rng() {
    let mut w = lab("Arcanist");
    dummy(&mut w, 600);
    cast(&mut w, "shards");
    w.step();
    let before = w.view();
    for fog in [true, false] {
        let frame = render::Canvas::frame(&w, fog);
        assert_ne!(frame.rgb(61, 561), frame.rgb(897, 561));
    }
    assert_eq!(before, w.view());
}
#[test]
fn rush_route_and_extension_pools() {
    let mut w = World::create(9, &json!({"mode":"Rush"})).unwrap();
    for zone in [4, 8, 12, 16, 20] {
        assert_eq!(w.zone, zone);
        assert_eq!(w.enemies.len(), 1);
        w.hit(0, 50000, "arc");
        w.reap();
        if zone != 20 {
            w.action(&json!({"op":"next"})).unwrap();
        }
    }
    assert!(w.won && w.keys == 3);
    for _ in 0..1200 {
        dummy(&mut w, 1);
        w.hit(0, 100, "arc");
        w.reap();
    }
    assert_eq!(w.loot.len(), DROP_LIMIT);
    assert_eq!(w.grounds.len(), DROP_LIMIT);
    assert!(w.flashes.len() <= 192);
    w.validate().unwrap();
}
