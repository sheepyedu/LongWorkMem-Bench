ARG BASE=python:3.12-slim
FROM ${BASE} AS participant
WORKDIR /work

FROM ${BASE} AS referee
WORKDIR /srv/bastion
COPY tasks/s3/sources.lock.json tasks/s3/__init__.py tasks/s3/rules.py tasks/s3/scenario.py tasks/s3/layout.py tasks/s3/economy.py tasks/s3/battle.py tasks/s3/engine.py tasks/s3/contract.py tasks/s3/codex.py tasks/s3/desk.py tasks/s3/scoring.py tasks/s3/replay.py tasks/s3/
USER 65533:65533
ENTRYPOINT ["python","-m","tasks.s3.replay"]
