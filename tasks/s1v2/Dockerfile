FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS materials
WORKDIR /build
COPY tasks/__init__.py tasks/protocol.py ./tasks/
COPY tasks/s1v2/__init__.py tasks/s1v2/schema.py tasks/s1v2/rules.py tasks/s1v2/generator.py tasks/s1v2/events.py tasks/s1v2/layout.py tasks/s1v2/scenario.py tasks/s1v2/physics.py tasks/s1v2/corpus.py tasks/s1v2/runtime.py tasks/s1v2/circuit.py ./tasks/s1v2/
COPY tasks/s1v2/data/ ./tasks/s1v2/data/
RUN python -B -c "from tasks.s1v2.circuit import Circuit; from tasks.s1v2.corpus import write; write('/public/runtime.json', Circuit().bundle)"

FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
WORKDIR /app
COPY tasks/__init__.py tasks/protocol.py ./tasks/
COPY tasks/s1v2/__init__.py tasks/s1v2/schema.py tasks/s1v2/rules.py tasks/s1v2/runtime.py tasks/s1v2/engine.py ./tasks/s1v2/
COPY --from=materials /public/runtime.json ./tasks/s1v2/data/runtime.json
USER 65534:65534
ENTRYPOINT ["python", "-B", "-u", "-m", "tasks.s1v2.engine"]
