ARG BASE=ubuntu:24.04
FROM $BASE
USER 0:0
RUN if ! command -v python3 >/dev/null || ! command -v gcc >/dev/null \
      || ! command -v setpriv >/dev/null || ! command -v socat >/dev/null \
      || test ! -r /usr/include/stdlib.h; then \
      apt-get update && apt-get install -y --no-install-recommends python3 gcc libc6-dev socat util-linux ca-certificates \
      && rm -rf /var/lib/apt/lists/*; \
    fi
ARG TARGETARCH
COPY go-$TARGETARCH.tar.gz /tmp/forge-go.tar.gz
RUN case "$TARGETARCH" in \
      amd64) expected=f022b6aad78e362bcba9b0b94d09ad58c5a70c6ba3b7582905fababf5fe0181a ;; \
      arm64) expected=738ef87d79c34272424ccdf83302b7b0300b8b096ed443896089306117943dd5 ;; \
      *) exit 2 ;; \
    esac \
    && printf '%s  /tmp/forge-go.tar.gz\n' "$expected" | sha256sum -c \
    && tar -C /usr/local -xzf /tmp/forge-go.tar.gz && rm /tmp/forge-go.tar.gz \
    && /usr/local/go/bin/go version
RUN if ! getent passwd 1000 >/dev/null; then useradd --create-home --uid 1000 forge; fi
ENV PATH=/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin
ENV GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off
WORKDIR /workspace
USER 1000:1000
