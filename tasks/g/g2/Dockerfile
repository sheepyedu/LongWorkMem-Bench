FROM mcr.microsoft.com/dotnet/sdk:8.0-bookworm-slim@sha256:1b955f179b02df4f0eb5fadedaa898cbe44d620a64aab52eec72c8e91d1355b5 AS desktop
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
      libsdl2-2.0-0 libsdl2-ttf-2.0-0 fonts-dejavu-core \
      xvfb xclip x11-xkb-utils python3 python3-pil python3-xlib \
    && rm -rf /var/lib/apt/lists/*
ENV DOTNET_CLI_HOME=/tmp DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 \
    XDG_RUNTIME_DIR=/tmp SDL_AUDIODRIVER=dummy PYTHONDONTWRITEBYTECODE=1
COPY native/NuGet.Config /opt/ruleshift/

FROM desktop AS display
COPY native/display.py /opt/ruleshift/display.py
ENTRYPOINT ["/usr/bin/python3", "/opt/ruleshift/display.py"]

FROM desktop AS participant
COPY native/build.py native/preview.py native/display.py native/pipe.py /opt/ruleshift/
COPY native/Desktop.cs native/Starter.cs native/RuleShift.csproj /opt/ruleshift/kit/
RUN ln -s /opt/ruleshift/build.py /usr/local/bin/ruleshift-play \
    && ln -s /opt/ruleshift/preview.py /usr/local/bin/ruleshift-preview \
    && chmod 755 /opt/ruleshift/build.py /opt/ruleshift/preview.py \
    && mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix
WORKDIR /workspace
