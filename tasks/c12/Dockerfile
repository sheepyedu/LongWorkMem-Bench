FROM ubuntu:24.04 AS toolchain
ENV DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 OMP_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential clang cmake ninja-build binutils python3 python3-dev python3-venv \
    libgmp-dev libmpfr-dev ca-certificates curl socat && rm -rf /var/lib/apt/lists/*
# Ubuntu's base image already provides UID 1000.
RUN test "$(id -u ubuntu)" = 1000 && mkdir -p /workspace /run/symcore
WORKDIR /workspace

FROM toolchain AS verifier
USER 1000:1000
CMD ["/bin/bash"]

FROM toolchain AS agent
RUN python3 -m venv /opt/symcore-python && \
    /opt/symcore-python/bin/pip install --no-cache-dir 'sympy==1.13.1' 'mpmath==1.3.0' && \
    ln -s /workspace/bench_harness/sym-cli /usr/local/bin/sym-cli
ENV PATH=/opt/symcore-python/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp
USER 1000:1000
CMD ["sleep", "infinity"]

FROM python:3.11-slim AS egress-proxy
RUN pip install --no-cache-dir 'mitmproxy==11.0.2'
COPY host/egress_policy.py host/proxy_addon.py /opt/symcore-proxy/
ENV SYMCORE_EGRESS_LOG=/audit/egress.jsonl HOME=/tmp
USER 1000:1000
ENTRYPOINT ["mitmdump","-q","--listen-host","0.0.0.0","--listen-port","3128","--set","confdir=/proxy-ca","--set","connection_strategy=lazy","-s","/opt/symcore-proxy/proxy_addon.py"]
