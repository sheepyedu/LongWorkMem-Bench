FROM rust:1.85-slim-bookworm@sha256:9f841bbe9e7d8e37ceb96ed907265a3a0df7f44e3737d0b100e7907a679acb36 AS rust_tools
FROM gcc:13-bookworm@sha256:6b7aa27743857764f28ca2b8f85f197268f9e50dbd72da08da2e427c1dd2273b AS toolchain
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && apt-get -o Acquire::Retries=2 update && apt-get install --no-install-recommends -y python3 clang make && rm -rf /var/lib/apt/lists/*
COPY --from=rust_tools /usr/local/rustup /usr/local/rustup
COPY --from=rust_tools /usr/local/cargo /usr/local/cargo
ENV RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/usr/local/cargo PATH=/usr/local/cargo/bin:$PATH TZ=UTC LANG=C.UTF-8
RUN install -d -o 65534 -g 65534 /work /home/desk && chmod -R a+rX /usr/local/rustup /usr/local/cargo
FROM toolchain AS checker_build
COPY public/sdk/mission.hpp /src/public/sdk/mission.hpp
COPY author/verify.cpp /src/author/verify.cpp
RUN g++ -O2 -std=c++20 /src/author/verify.cpp -o /tmp/orbit-verify
FROM toolchain AS seat
COPY --from=checker_build /tmp/orbit-verify /usr/local/bin/orbit-verify
WORKDIR /work
ENV HOME=/home/desk
USER 65534:65534
CMD ["sh"]
FROM toolchain AS referee
COPY --from=checker_build /tmp/orbit-verify /usr/local/bin/orbit-verify
RUN apt-get -o Acquire::Retries=2 update && apt-get install -y --no-install-recommends linux-perf && rm -rf /var/lib/apt/lists/*
WORKDIR /control
