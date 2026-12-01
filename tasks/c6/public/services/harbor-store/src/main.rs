use serde_json::{json, Value};
use harbor_disk::Disk;
use std::{ io::{self, BufRead, Write}, path::PathBuf};
mod request;
mod state;
mod wal;
use request::field;
use state::apply;
use wal::recover;

fn run() -> Result<(),String> {
    let path = PathBuf::from(std::env::args().nth(1).ok_or("usage: harbor-store DIRECTORY")?);
    let disk = Disk::open(&path).map_err(|e|e.to_string())?;
    let wal = "wal.v1";
    if !disk.list().map_err(|e|e.to_string())?.iter().any(|n|n==wal) {
        disk.create(wal).map_err(|e|e.to_string())?;
    }
    let mut end=disk.len(wal).map_err(|e|e.to_string())?;
    let (mut lsn,mut state) = recover(&disk.read(wal,0,end as usize).map_err(|e|e.to_string())?)?;
    for line in io::stdin().lock().lines() {
        let response = (|| -> Result<Value,String> {
            let r: Value = serde_json::from_str(&line.map_err(|e|e.to_string())?).map_err(|e|e.to_string())?;
            match field(&r,"op")? {
                "commit" => {
                    let record = json!({"writes":r["writes"],"lsn":lsn+1});
                    let mut updated = state.clone();
                    apply(&mut updated,&record)?;
                    let payload=serde_json::to_vec(&record).unwrap();
                    let mut frame=Vec::new();
                    frame.extend_from_slice(&(payload.len() as u32).to_le_bytes());
                    frame.extend_from_slice(&crc32fast::hash(&payload).to_le_bytes());
                    frame.extend_from_slice(&payload);
                    disk.write(wal,end,&frame).map_err(|e|e.to_string())?;
                    end+=frame.len() as u64;
                    state=updated;
                    lsn+=1;
                    Ok(json!({"committed":true,"lsn":lsn}))
                }
                "get" => Ok(json!({"value":state.get(field(&r,"key")?)})),
                _ => Err("unsupported".into()),
            }
        })().unwrap_or_else(|e|json!({"error":e}));
        println!("{}",response);
        io::stdout().flush().map_err(|e|e.to_string())?;
    }
    Ok(())
}
fn main() {
    if let Err(error)=run() { eprintln!("{}",error); std::process::exit(2); }
}
