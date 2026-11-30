# Build the on-call binaries

A restored checkout needs to work without registry access.

```sh
cargo build --offline --locked --release -p harbor-store -p quay-logfmt
```

Check the installed release binaries before calling customers. Keep the vendored versions paired with the issued lockfile.
