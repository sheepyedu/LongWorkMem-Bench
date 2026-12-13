use std::io::Write;
use std::process::{Command, Stdio};

#[test]
fn installed_client_reads_legacy_frames() {
    let cold = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../fixtures/cold/dover");
    // The starter opens the WAL for appending. Use a private copy for read probes.
    let scratch = std::env::temp_dir().join(format!("harbor-customer-{}", std::process::id()));
    std::fs::create_dir(&scratch).unwrap();
    std::fs::copy(cold.join("wal.v1"),scratch.join("wal.v1")).unwrap();
    let mut child=Command::new(env!("CARGO_BIN_EXE_harbor-store")).arg(&scratch)
        .stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();
    child.stdin.take().unwrap().write_all(b"{\"op\":\"get\",\"key\":\"archive:dover/invoice\"}\n").unwrap();
    let output=child.wait_with_output().unwrap();
    assert!(output.status.success());
    let value:serde_json::Value=serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(value["value"], "19768");
    std::fs::remove_dir_all(scratch).unwrap();
}
