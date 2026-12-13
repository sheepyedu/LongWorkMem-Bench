ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE} AS runtime
COPY dependencies/ /packages/
ARG PIP_NO_INDEX=0
RUN python -m pip install --find-links=/packages --no-cache-dir numpy==2.2.6 scipy==1.15.3
FROM runtime AS builder
ARG PIP_NO_INDEX=0
RUN PIP_NO_INDEX="$PIP_NO_INDEX" python -m pip install --find-links=/packages --no-cache-dir ziglang==0.13.0
COPY upstream/scipy-v1.15.3.tar.gz /source.tgz
RUN echo '0aa3c96d8b0cc385fc4e84fb15ae34427733384a9ffc719f94c0f391761fb617  /source.tgz' | sha256sum -c - && mkdir -p /src/scipy /build/includes /app && tar xzf /source.tgz -C /src/scipy --strip-components=1 && rm /source.tgz && ln -s /src/scipy/scipy/ndimage/src /build/src && cp /src/scipy/scipy/_build_utils/src/*.h /src/scipy/scipy/_lib/src/ccallback.h /build/includes/ && printf '#define SCIPY_TLS _Thread_local\n' > /build/includes/scipy_config.h
ENV CC="python -m ziglang cc"
WORKDIR /app

FROM builder AS participant
USER root
COPY agent-run/compiler.py /usr/local/lib/ranklab/compiler.py
RUN if ls /packages/*.deb >/dev/null 2>&1; then dpkg -i /packages/*.deb; else apt-get update && apt-get install -y --no-install-recommends procps binutils; fi && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /work/include /work/previews /home/worker && mv /src/scipy /work/scipy-src \
 && cp /build/includes/scipy_config.h /work/include/ \
 && printf '#!/bin/sh\nexec python /usr/local/lib/ranklab/compiler.py cc -target "$(uname -m)-linux-gnu.2.36" "$@"\n' >/usr/local/bin/cc \
 && printf '#!/bin/sh\nexec python /usr/local/lib/ranklab/compiler.py c++ -target "$(uname -m)-linux-gnu.2.36" "$@"\n' >/usr/local/bin/c++ \
 && chmod 0644 /usr/local/lib/ranklab/compiler.py && chmod +x /usr/local/bin/cc /usr/local/bin/c++
COPY agent-run/starter/ /work/
COPY public/ORDERS.md public/preview.py /work/
RUN chown -R 65534:65534 /home/worker /work
ENV CC=cc HOME=/home/worker
USER 65534:65534
WORKDIR /work
