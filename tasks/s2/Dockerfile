ARG BASE=python:3.12-slim
FROM ${BASE} AS participant
WORKDIR /work

FROM ${BASE} AS referee
WORKDIR /srv/fab
COPY tasks/s2/__init__.py tasks/s2/scenario.py tasks/s2/contract.py tasks/s2/engine.py tasks/s2/physics.py tasks/s2/desk.py tasks/s2/vault.py tasks/s2/scoring.py tasks/s2/replay.py tasks/s2/
USER 65533:65533
ENTRYPOINT ["python","-m","tasks.s2.replay"]
