#[path="../sdk/rust/mission.rs"] mod mission;
fn main() {
    let m=mission::Mission::read().unwrap_or_else(|e|{eprintln!("{e}");std::process::exit(2)});
    println!("PLAN1 {}",m.locked.len());
    for id in m.locked{println!("{id}");}
}
