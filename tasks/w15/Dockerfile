# Build against the preloaded Python image with --network=none and --pull=false.
ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE} AS participant
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 LANG=C.UTF-8
COPY --chmod=0555 build/runtime/rg /usr/local/bin/rg
WORKDIR /desk
RUN mkdir -p /desk/decisions /desk/out /desk/notes /desk/scratch
CMD ["/bin/bash"]

FROM participant AS evaluator
WORKDIR /opt/medtrace
COPY medtrace ./medtrace
COPY participant ./participant
COPY tests ./tests
COPY snapshots ./snapshots
COPY provenance_manifest.json ./
CMD ["python3", "-m", "unittest", "discover", "-s", "tests"]
