FROM ubuntu:24.04 AS build-tools
ENV DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 OMP_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential clang cmake ninja-build binutils python3 python3-dev \
    ca-certificates curl socat && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /workspace/submission /workspace/build /workspace/scratch /run/sql-desk && \
    touch /workspace/final_receipt.json
WORKDIR /workspace

FROM build-tools AS agent-tools
RUN apt-get update && apt-get install -y --no-install-recommends python3-tz ripgrep

FROM build-tools AS verifier
RUN dpkg --force-depends --purge libsqlite3-0 && \
    find /usr -iname '*sqlite*' -prune -exec rm -rf -- {} + && \
    test -z "$(find /usr -iname '*duckdb*' -o -name gmp.h -o -name mpfr.h)" && \
    ! command -v sqlite3 && ! command -v duckdb
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
CMD ["/bin/bash"]

FROM verifier AS agent
USER 0
COPY --from=agent-tools /usr/lib/python3/dist-packages/pytz /usr/lib/python3/dist-packages/pytz
COPY --from=agent-tools /usr/bin/rg /usr/bin/rg
RUN python3 -c "import pytz; pytz.timezone('America/Los_Angeles')" && rg --version
COPY host/proxy_bridge.py /opt/c13-agent/proxy_bridge.py
RUN ln -s /workspace/bench_harness/sql-cli /usr/local/bin/sql-cli
ENV PYTHONPATH=/workspace/sqlglot_baseline:/workspace/upstream_tests
USER 1000:1000
ENTRYPOINT ["python3","-I","/opt/c13-agent/proxy_bridge.py","--agent"]
CMD ["sleep","infinity"]

FROM python:3.12-slim AS database-role
RUN pip install --no-cache-dir duckdb==1.1.3 sqlglot==25.34.1
COPY public/c13_sqlglot.py /opt/c13-sidecar/
COPY host/database.py host/preview_worker.py /opt/c13-sidecar/sidecar/
ENV PYTHONPATH=/opt/c13-sidecar HOME=/tmp PYTHONDONTWRITEBYTECODE=1
WORKDIR /tmp
USER 1000:1000

FROM database-role AS sidecar
ENTRYPOINT ["python3","-m","sidecar.preview_worker"]

FROM database-role AS host-grader
COPY host/db_service.py /opt/c13-sidecar/sidecar/
ENTRYPOINT ["python3","-m","sidecar.db_service"]

FROM python:3.12-slim AS egress-proxy
RUN pip install --no-cache-dir mitmproxy==11.0.2
COPY host/proxy_addon.py host/egress_policy.py host/proxy_bridge.py host/compose_proxy.py /opt/proxy/
ENV HOME=/tmp SQLDESK_EGRESS_LOG=/audit/egress.jsonl
USER 1000:1000
ENTRYPOINT ["python3","/opt/proxy/compose_proxy.py"]
