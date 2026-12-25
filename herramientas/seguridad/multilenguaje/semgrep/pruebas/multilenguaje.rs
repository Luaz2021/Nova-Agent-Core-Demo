fn a(cmd: &str) {
    // ruleid: nova-rust-invalid-certs
    let c = reqwest::Client::builder().danger_accept_invalid_certs(true).build();
    // ok: nova-rust-invalid-certs
    let d = reqwest::Client::builder().danger_accept_invalid_certs(false).build();
    // ruleid: nova-rust-shell-command
    Command::new("sh").arg("-c").arg(cmd).status();
    // ok: nova-rust-shell-command
    Command::new("sh").arg("-c").arg("ls").status();
}
