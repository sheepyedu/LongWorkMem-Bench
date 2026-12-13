ARG BASE=g5-rust:1.85-bookworm
FROM ${BASE}
COPY g5-vendor /opt/g5-vendor
COPY config.toml /opt/g5-cargo/config.toml
ENV CARGO_HOME=/opt/g5-cargo CARGO_NET_OFFLINE=true PYTHONDONTWRITEBYTECODE=1 \
    CARGO_TARGET_DIR=/workspace/game/g5-target
WORKDIR /workspace
RUN rustc -V && cargo -V && test -x /usr/bin/setpriv && test -x /usr/bin/python3
ENTRYPOINT ["/usr/bin/setpriv", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--no-new-privs", "--clear-groups"]
CMD ["/bin/sh"]
