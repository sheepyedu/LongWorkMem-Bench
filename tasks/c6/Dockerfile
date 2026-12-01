FROM rust:1.85-bookworm
RUN rustc --version && cargo --version && python3 --version
ENV CARGO_NET_OFFLINE=true CARGO_HOME=/tmp/harbor-cargo
WORKDIR /workspace
