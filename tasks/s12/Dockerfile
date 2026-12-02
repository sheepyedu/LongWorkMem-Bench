ARG PYTHON_BASE=python:3.12-slim
FROM ${PYTHON_BASE}
WORKDIR /desk
COPY library.py seat.py /desk/tasks/s12/
USER 65534:65534
ENTRYPOINT ["python", "-IBu", "-c", "import sys; sys.path.insert(0,'/desk'); from tasks.s12.seat import main; main()"]
