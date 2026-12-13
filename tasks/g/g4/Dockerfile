ARG SDK=g4-sdk:8.0.428
FROM ${SDK}
ENV XDG_DATA_HOME=/opt/g4/xdg DOTNET_CLI_HOME=/tmp/g4-home NUGET_PACKAGES=/tmp/g4-nuget \
    DOTNET_NOLOGO=1 DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE=1 \
    DOTNET_PROCESSOR_COUNT=1 PYTHONDONTWRITEBYTECODE=1
ADD g4-python.tar /
COPY NuGet.Config /opt/g4/NuGet.Config
RUN mkdir -p /opt/g4/xdg/NuGet/Migrations && cp /root/.local/share/NuGet/Migrations/1 /opt/g4/xdg/NuGet/Migrations/ && ldconfig && ln -s /usr/bin/python3.11 /usr/local/bin/python3 && python3 -c 'from PIL import Image' && dotnet --version
WORKDIR /workspace
