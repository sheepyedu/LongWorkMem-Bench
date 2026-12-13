FROM python:3.12-slim AS referee
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
COPY __init__.py scenario.py engine.py vault.py protocol.py desk.py scoring.py replay.py /app/tasks/s16/
COPY material/ndbc-2024.csv material/SEAT.md /app/tasks/s16/material/
RUN mkdir /private
USER 65533:65533
ENTRYPOINT ["python", "-c", "import ctypes, runpy; assert ctypes.CDLL(None).prctl(38,1,0,0,0)==0; runpy.run_module('tasks.s16.desk', run_name='__main__')"]
