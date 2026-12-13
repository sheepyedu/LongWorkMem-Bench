FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY __init__.py catalog.py market.py combat.py rivals.py library.py league.py reserves.py transport.py /app/tasks/s10/
USER 65534:65534
ENTRYPOINT ["python", "-B", "-u", "-m", "tasks.s10.transport"]
