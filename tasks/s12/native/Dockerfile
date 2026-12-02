FROM python:3.12-slim
COPY codex-aarch64-unknown-linux-musl /usr/local/bin/codex
COPY model-catalog.json /etc/s12-model-catalog.json
RUN mkdir -p /seat/client /seat/desk && chown -R 65534:65534 /seat
USER 65534:65534
ENV HOME=/seat CODEX_HOME=/seat/client
WORKDIR /seat/desk
ENTRYPOINT ["/usr/local/bin/codex"]
