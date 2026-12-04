ARG BASE=python:3.12-slim
FROM ${BASE} AS participant
COPY participant/TASK.md /contract/TASK.md
COPY grid_dispatch/bridge_client.py /contract/mcp_client.py
COPY grid_dispatch/native_relay.py /contract/relay.py
WORKDIR /work

FROM ${BASE} AS evaluator
ENV OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/grid
COPY wheels/ /wheelhouse/
RUN python -m pip install --no-index --find-links=/wheelhouse numpy==1.26.4 scipy==1.16.1 openpyxl==3.1.5 tiktoken==0.11.0
COPY grid_dispatch /opt/grid/grid_dispatch
COPY tests /opt/grid/tests
COPY participant /opt/grid/participant
COPY source-lock.json /opt/grid/source-lock.json
COPY contents/ /opt/grid/build/
ENTRYPOINT ["python", "-m", "unittest", "discover", "-s", "tests"]
