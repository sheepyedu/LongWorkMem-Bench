FROM ubuntu:24.04
ARG BLENDER_VERSION=4.2.5
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    libgl1 libx11-6 libxi6 libxrender1 libxfixes3 libxxf86vm1 libxkbcommon0 \
    libsm6 libice6 libgomp1 libfontconfig1 && rm -rf /var/lib/apt/lists/*
RUN set -eu; \
    archive="blender-${BLENDER_VERSION}-linux-x64.tar.xz"; \
    release="https://download.blender.org/release/Blender4.2"; \
    curl -fSL --retry 3 "$release/$archive" -o "/tmp/$archive"; \
    curl -fSL --retry 3 "$release/blender-${BLENDER_VERSION}.sha256" -o /tmp/blender.sha256; \
    cd /tmp; awk -v archive="$archive" '$2 == archive || $2 == "*" archive' blender.sha256 > selected.sha256; \
    sha256sum -c selected.sha256; \
    mkdir /opt/blender; tar -xJf "$archive" -C /opt/blender --strip-components=1; \
    rm "$archive" blender.sha256 selected.sha256; \
    ln -s /opt/blender/blender /usr/local/bin/blender
WORKDIR /workspace
