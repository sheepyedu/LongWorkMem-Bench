ARG BASE=ubuntu:24.04
FROM ${BASE}
ENV DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates openfoam openfoam-examples openmpi-bin python3 python3-venv \
    g++ make ripgrep strace tini socat && rm -rf /var/lib/apt/lists/*
COPY requirements.lock /opt/thermal/requirements.lock
RUN python3 -m venv /opt/thermal/venv && \
    if [ "$(dpkg --print-architecture)" = "arm64" ]; then \
      apt-get update && apt-get install -y --no-install-recommends \
        git cmake gfortran libopenblas-dev python3-dev && \
      git init /tmp/pybammsolvers && \
      git -C /tmp/pybammsolvers fetch --depth 1 https://github.com/pybamm-team/pybammsolvers.git 6e0c9286e65a29b35ac9941951e738ddb58e1d5a && \
      git -C /tmp/pybammsolvers checkout --detach FETCH_HEAD && \
      git -C /tmp/pybammsolvers submodule update --init --recursive --depth 1 && \
      (cd /tmp/pybammsolvers && /opt/thermal/venv/bin/python install_KLU_Sundials.py && \
        /opt/thermal/venv/bin/pip install --no-cache-dir .) && \
      rm -rf /tmp/pybammsolvers /var/lib/apt/lists/*; \
    fi && \
    /opt/thermal/venv/bin/pip install --no-cache-dir --only-binary=:all: -r /opt/thermal/requirements.lock
ENV PATH=/opt/thermal/venv/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp PYBAMM_DISABLE_TELEMETRY=true \
    WM_PROJECT_DIR=/usr/share/openfoam FOAM_ETC=/usr/share/openfoam/etc
RUN mkdir -p /workspace /archive /contract /gate /bench && \
    command -v chtMultiRegionFoam && command -v checkMesh && python -c 'import pybamm; print(pybamm.__version__)'
WORKDIR /workspace
USER 1000:1000
ENTRYPOINT ["/usr/bin/tini","--"]
CMD ["/bin/bash"]
