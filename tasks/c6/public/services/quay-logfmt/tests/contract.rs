use std::io::Write;
use std::process::{Command,Stdio};
#[test]
fn preserves_gateway_order_and_blank_lines() {
    let mut command=Command::new(env!("CARGO_BIN_EXE_quay-logfmt")).stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();
    command.stdin.take().unwrap().write_all(b"terminal=Cork token=test\n\nstatus=done\n").unwrap();
    let output=command.wait_with_output().unwrap();
    assert_eq!(output.stdout,b"terminal=Cork token=[REDACTED]\n\nstatus=done\n");
}
