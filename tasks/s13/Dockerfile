FROM python:3.12-slim
WORKDIR /exchange
COPY __init__.py vault.py exchange.py universe.py tools.py desk.py host.py /exchange/tasks/s13/
USER 65534:65534
ENTRYPOINT ["python","-u","-m","tasks.s13.host","/market/vault.sqlite","/market/catalysts.json"]
