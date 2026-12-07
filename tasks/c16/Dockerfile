ARG BASE_IMAGE=ubuntu:24.04
FROM ${BASE_IMAGE}
USER 0:0
ARG INSTALL_TOOLCHAIN=1
RUN if [ "$INSTALL_TOOLCHAIN" = 1 ]; then \
    apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y \
    g++-13 clang-18 libomp-18-dev cmake ninja-build binutils python3 gdb valgrind git socat ca-certificates && \
    rm -rf /var/lib/apt/lists/*; \
    fi
RUN command -v g++-13 && command -v cmake && command -v ninja && command -v python3 && \
    if ! getent passwd 1000 >/dev/null; then useradd -m -u 1000 -s /bin/bash aero; fi
COPY host/guest.py /opt/aero/guest.py
COPY public/aero-cli /usr/local/bin/aero-cli
RUN chmod 0755 /usr/local/bin/aero-cli
USER 1000:1000
WORKDIR /workspace
