FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
WORKDIR /app
COPY __init__.py engine.py lineage.py slots.py folios.py custody.py exchange.py orders.py world.py /app/tasks/s8/
USER 65534:65534
ENTRYPOINT ["python","-B","-u","-m","tasks.s8.engine"]
