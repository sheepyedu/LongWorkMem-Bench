FROM python:3.12-slim
WORKDIR /bench
COPY tasks/__init__.py tasks/protocol.py tasks/
COPY tasks/s4/__init__.py tasks/s4/tools.py tasks/s4/
COPY tasks/w1/__init__.py tasks/w1/claude.py tasks/w1/gateway.py tasks/w1/
COPY tasks/s5 tasks/s5
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python","-m","unittest","discover","-s","tasks/s5/tests","-t","."]
