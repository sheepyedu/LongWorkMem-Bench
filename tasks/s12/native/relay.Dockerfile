FROM python:3.12-slim
COPY relay.py /service/relay.py
USER 65534:65534
ENTRYPOINT ["python","-IBu","/service/relay.py"]
