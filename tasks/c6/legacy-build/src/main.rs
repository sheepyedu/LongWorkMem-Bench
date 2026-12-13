//! Deployed v1 inspection client. Read-only and independent of the new engine.
use std::{collections::BTreeMap,env,fs,io::{self,BufRead},path::Path};
use serde_json::{Value,json};
fn catalog(dir:&Path)->Result<BTreeMap<String,String>,String>{
    let bytes=fs::read(dir.join("wal.v1")).map_err(|e|e.to_string())?;
    let mut rows=BTreeMap::new();
    let mut pos=0;
    let mut expected=1;
    while pos<bytes.len(){
        let h=bytes.get(pos..pos+8).ok_or("short header")?;
        let size=u32::from_le_bytes(h[..4].try_into().unwrap()) as usize;
        let frame=bytes.get(pos+8..pos+8+size).ok_or("short frame")?;
        if crc32fast::hash(frame)!=u32::from_le_bytes(h[4..].try_into().unwrap()){return Err("invalid CRC".into());}
        let record:Value=serde_json::from_slice(frame).map_err(|e|e.to_string())?;
        if record["lsn"].as_u64()!=Some(expected){return Err("invalid sequence".into());}
        for w in record["writes"].as_array().ok_or("invalid commit")?{
            let k=w["key"].as_str().ok_or("invalid key")?;
            if w["value"].is_null(){rows.remove(k);}else{rows.insert(k.to_owned(),w["value"].as_str().ok_or("invalid value")?.to_owned());}
        }
        pos+=8+size;
        expected+=1;
    }
    Ok(rows)
}
fn main(){
    let dir=env::args().nth(1).expect("missing directory");
    let rows=match catalog(Path::new(&dir)){Ok(rows)=>rows,Err(e)=>{eprintln!("{e}");std::process::exit(2)}};
    for line in io::stdin().lock().lines().map_while(Result::ok){
        let q:Value=serde_json::from_str(&line).unwrap_or(Value::Null);
        let reply=match q["op"].as_str(){
            Some("get")=>json!({"value":q["key"].as_str().and_then(|k|rows.get(k))}),
            Some("scan")=>{let a=q["start"].as_str().unwrap_or("");let b=q["end"].as_str().unwrap_or("");
                json!({"rows":rows.iter().filter(|(k,_)|a<=k.as_str()&&k.as_str()<b).collect::<Vec<_>>()})},
            _=>json!({"error":"unsupported"})
        };
        println!("{reply}");
    }
}
