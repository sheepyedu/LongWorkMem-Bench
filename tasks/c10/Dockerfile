FROM golang:1.25-bookworm AS toolchain
FROM ghcr.io/saleor/saleor:3.19.0 AS workshop
USER root
RUN rm -rf /app && mkdir -p /work /home/desk /opt/desk
COPY --from=toolchain /usr/local/go /usr/local/go
COPY --from=toolchain /usr/bin/git /usr/bin/git
COPY --from=toolchain /usr/lib/git-core /usr/lib/git-core
COPY --from=toolchain /usr/share/git-core /usr/share/git-core
COPY public/bin/repo-history /usr/local/bin/repo-history
RUN git --version && python3 -c 'import django,prices,psycopg2' && chown -R 65534:65534 /work /home/desk
ENV PATH=/usr/local/go/bin:$PATH HOME=/home/desk PYTHONUNBUFFERED=1 GOTOOLCHAIN=local GOPROXY=off
WORKDIR /work
USER 65534:65534
ENTRYPOINT []
CMD ["sh"]
