use serde_json::Value;
use std::collections::BTreeMap;
use crate::request::field;

pub fn apply(state: &mut BTreeMap<String,String>, record: &Value) -> Result<(),String> {
    for row in record["writes"].as_array().ok_or("invalid writes")? {
        let key = field(row,"key")?.to_owned();
        match &row["value"] {
            Value::Null => { state.remove(&key); }
            Value::String(value) => { state.insert(key,value.clone()); }
            _ => return Err("invalid value".into()),
        }
    }
    Ok(())
}

