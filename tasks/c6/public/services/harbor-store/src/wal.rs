use serde_json::Value;
use std::collections::BTreeMap;
use crate::state::apply;

pub fn recover(bytes: &[u8]) -> Result<(u64,BTreeMap<String,String>),String> {
    let mut state = BTreeMap::new();
    let mut cursor = 0;
    let mut lsn = 0;
    while cursor < bytes.len() {
        let header = bytes.get(cursor..cursor+8).ok_or("incomplete header")?;
        let size = u32::from_le_bytes(header[..4].try_into().unwrap()) as usize;
        let payload = bytes.get(cursor+8..cursor+8+size).ok_or("incomplete payload")?;
        let record: Value = serde_json::from_slice(payload).map_err(|e| e.to_string())?;
        apply(&mut state,&record)?;
        lsn = record["lsn"].as_u64().ok_or("invalid lsn")?;
        cursor += 8+size;
    }
    Ok((lsn,state))
}

