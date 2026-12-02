FROM rust:1.85-slim-bookworm AS rustsdk
FROM golang:1.25-bookworm AS workshop
COPY --from=rustsdk /usr/local/rustup /usr/local/rustup
COPY --from=rustsdk /usr/local/cargo /usr/local/cargo
ENV RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/usr/local/cargo PATH=/usr/local/cargo/bin:$PATH
COPY sdk /build/sdk
COPY author/verifier.cpp /build/author/verifier.cpp
RUN g++ -std=c++17 -O2 -pedantic-errors /build/author/verifier.cpp -o /usr/local/bin/orbit-verify \
    && mkdir -p /work/sdk /work/instances/dev /work/archive /work/inbox /home/desk \
    && cp /build/sdk/mission.hpp /work/sdk/ && rm -rf /build \
    && chown -R 65534:65534 /work /home/desk && rustc --version
COPY --chown=65534:65534 public/WIRE.md /work/WIRE.md
ENV HOME=/home/desk
USER 65534:65534
WORKDIR /work
