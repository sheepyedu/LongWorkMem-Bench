#[path="../sdk/rust/mission.rs"] mod mission;
fn main(){
    let m=mission::Mission::read().unwrap_or_else(|e|{eprintln!("{e}");std::process::exit(2)});
    println!("bus,images,relay_contacts,ground_contacts,offered_units");
    for (bus,contacts) in m.active_contacts().iter().enumerate(){
        let (mut images,mut relays,mut ground,mut units)=(0,0,0,0i64);
        for id in contacts {
            let w=&m.windows[*id];
            match w.kind{b'I'=>images+=1,b'X'=>relays+=1,_=>ground+=1}
            units+=i64::from(w.units);
        }
        println!("{bus},{images},{relays},{ground},{units}");
    }
}
