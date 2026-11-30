use serde_json::Value;

pub fn field<'a>(r: &'a Value, key: &str) -> Result<&'a str, String> {
    r[key].as_str().ok_or_else(|| format!("invalid {key}"))
}

