ARG BASE=ubuntu:24.04
FROM ${BASE} AS build-tools
ENV DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 TZ=UTC
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates g++ make bison flex libfl-dev cmake ninja-build swig tcl-dev zlib1g-dev libeigen3-dev libfmt-dev libreadline-dev libffi-dev python3 git curl xz-utils zstd \
 && rm -rf /var/lib/apt/lists/*

FROM build-tools AS sta-build
ARG JOBS=8
COPY cudd.tgz /tmp/cudd.tgz
RUN mkdir /tmp/cudd && tar -xzf /tmp/cudd.tgz --strip-components=1 -C /tmp/cudd \
 && cd /tmp/cudd && ./configure --enable-silent-rules --disable-shared --prefix=/usr/local \
 && make -j "${JOBS}" && make install
COPY opensta.tgz /tmp/opensta.tgz
RUN mkdir /tmp/opensta && tar -xzf /tmp/opensta.tgz --strip-components=1 -C /tmp/opensta \
 && cmake -B /tmp/sta-build -S /tmp/opensta -G Ninja -DCMAKE_BUILD_TYPE=Release \
 && cmake --build /tmp/sta-build -j "${JOBS}" \
 && cmake --install /tmp/sta-build

FROM build-tools AS yosys-build
ARG JOBS=8
COPY yosys.tgz abc.tgz cxxopts.tgz /tmp/
RUN mkdir /tmp/yosys && tar -xzf /tmp/yosys.tgz --strip-components=1 -C /tmp/yosys \
 && mkdir -p /tmp/yosys/abc && tar -xzf /tmp/abc.tgz --strip-components=1 -C /tmp/yosys/abc \
 && mkdir -p /tmp/yosys/libs/cxxopts && tar -xzf /tmp/cxxopts.tgz --strip-components=1 -C /tmp/yosys/libs/cxxopts \
 && cd /tmp/yosys && make config-gcc \
 && make -j "${JOBS}" ABCREV=default \
 && make install PREFIX=/usr/local

FROM ${BASE} AS runtime
ENV DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 TZ=UTC PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates gcc g++ make python3 xz-utils gzip zstd file git jq ripgrep tcl zlib1g libfmt9 verilator iverilog yosys z3 gcc-riscv64-unknown-elf binutils-riscv64-unknown-elf \
 && rm -rf /var/lib/apt/lists/*
RUN if getent passwd ubuntu >/dev/null; then userdel -r ubuntu; fi
RUN getent passwd 1000 >/dev/null || useradd --uid 1000 --user-group --create-home engineer
ENV HOME=/home/engineer
WORKDIR /workspace

FROM runtime AS eda
COPY --from=sta-build /usr/local/bin/sta /usr/local/bin/sta
COPY --from=yosys-build /usr/local/bin/ /usr/local/bin/
COPY --from=yosys-build /usr/local/share/yosys /usr/local/share/yosys
COPY sby.tgz /tmp/sby.tgz
RUN mkdir /tmp/sby && tar -xzf /tmp/sby.tgz --strip-components=1 -C /tmp/sby \
 && make -C /tmp/sby install && rm -rf /tmp/sby /tmp/sby.tgz
USER 1000:1000

FROM eda AS physical
USER root
COPY openroad-amd64.deb /tmp/openroad.deb
RUN apt-get update \
 && apt-get install -y --no-install-recommends /tmp/openroad.deb klayout magic netgen-lvs \
 && rm -rf /var/lib/apt/lists/* /tmp/openroad.deb
USER 1000:1000
