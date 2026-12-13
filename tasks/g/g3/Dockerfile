# Preload the Bookworm .NET SDK and the offline Python test utilities tar.
ARG SDK=g3-sdk:8.0.428
FROM ${SDK}
ENV XDG_DATA_HOME=/opt/g3/xdg DOTNET_CLI_HOME=/tmp/g3-home NUGET_PACKAGES=/tmp/g3-nuget \
    DOTNET_NOLOGO=1 DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE=1 \
    DOTNET_PROCESSOR_COUNT=2 PYTHONDONTWRITEBYTECODE=1
ADD g3-python.tar /
COPY NuGet.Config /opt/g3/NuGet.Config
RUN mkdir -p /opt/g3/xdg/NuGet/Migrations && cp /root/.local/share/NuGet/Migrations/1 /opt/g3/xdg/NuGet/Migrations/ && ldconfig && ln -s /usr/bin/python3.11 /usr/local/bin/python3 && python3 -c 'from PIL import Image' && dotnet --version
WORKDIR /workspace
