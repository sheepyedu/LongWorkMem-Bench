FROM python:3.12-slim AS runtime
WORKDIR /desk
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/desk/scratch PYTHONPATH=/opt
USER 10001:10001

FROM runtime AS participant
COPY --chown=10001:10001 wallguard/__init__.py wallguard/protocol.py /opt/wallguard/
COPY --chown=10001:10001 isolation/probe.py /opt/probe.py

FROM runtime AS evaluator
COPY --chown=10001:10001 wallguard/ /opt/wallguard/
COPY --chown=10001:10001 isolation/probe.py /opt/probe.py
