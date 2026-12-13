FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY __init__.py world.py registry.py law.py records.py game.py transport.py /app/tasks/s11/
RUN chmod 0644 /app/tasks/s11/*.py
USER 65534:65534
ENTRYPOINT ["python","-B","-u","-m","tasks.s11.transport"]
