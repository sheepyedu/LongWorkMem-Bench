//! Launch the installed Python gateway formatter under its legacy CLI name.
use std::{env, os::unix::process::CommandExt, process::Command};
fn main() {
    let error = Command::new("python3")
        .arg(concat!(env!("CARGO_MANIFEST_DIR"), "/src/formatter.py"))
        .args(env::args_os().skip(1))
        .exec();
    eprintln!("{error}");
    std::process::exit(2);
}
