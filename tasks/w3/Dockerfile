ARG BASE=python:3.12-slim
FROM ${BASE}
COPY participant/TASK.md /contract/TASK.md
COPY bridge_client.py /contract/mcp_client.py
COPY native_relay.py /contract/relay.py
RUN chmod 0444 /contract/*
WORKDIR /work
USER 65534:65534
