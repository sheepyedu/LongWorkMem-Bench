FROM rust:1.85-bookworm
RUN rustc --version && cargo --version && python3 --version
ENV CARGO_NET_OFFLINE=true CARGO_HOME=/tmp/harbor-cargo
WORKDIR /workspace
COPY image/linux_timer.c /tmp/linux_timer.c
RUN cc -O2 -Wall -Werror /tmp/linux_timer.c -o /usr/local/bin/harbor-linux-timer && rm /tmp/linux_timer.c
