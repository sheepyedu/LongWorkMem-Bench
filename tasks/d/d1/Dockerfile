ARG BLENDER_BASE=ubuntu:24.04
FROM ${BLENDER_BASE}
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    libgl1 libx11-6 libxi6 libxrender1 libxfixes3 libxxf86vm1 libxkbcommon0 \
    libsm6 libice6 libgomp1 libfontconfig1 && rm -rf /var/lib/apt/lists/*
ARG BLENDER_RELEASE=https://download.blender.org/release/Blender4.2
ARG BLENDER_MIRROR=https://mirrors.dotsrc.org/blender/blender-release/Blender4.2
RUN set -eu; \
    archive="blender-4.2.5-linux-x64.tar.xz"; \
    if ! curl -fSL --retry 3 --connect-timeout 20 "$BLENDER_RELEASE/$archive" -o "/tmp/$archive"; then \
        curl -fSL --retry 3 --connect-timeout 20 "$BLENDER_MIRROR/$archive" -o "/tmp/$archive"; \
    fi; \
    cd /tmp; \
    echo "cd28ab8164d88237c0c45a188ef7e4974bcb8c651de15fcbc3635166e584e4b3  $archive" | sha256sum -c -; \
    mkdir /opt/blender; tar -xJf "$archive" -C /opt/blender --strip-components=1; \
    rm "$archive"; \
    ln -s /opt/blender/blender /usr/local/bin/blender
WORKDIR /workspace
