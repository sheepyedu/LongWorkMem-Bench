//! Print the field identifiers accepted by a terminal schema, one per line.
use regex_lite::Regex;
use std::io::{self,BufRead};
fn main() {
    let valid=Regex::new(r"^[a-z][a-z0-9_]{0,63}$").unwrap();
    for line in io::stdin().lock().lines().map_while(Result::ok) {
        if valid.is_match(&line) {println!("{line}");}
    }
}
