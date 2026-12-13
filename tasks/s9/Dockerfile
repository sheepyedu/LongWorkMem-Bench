FROM scratch AS referee
COPY referee/ /
ENV PYTHONHOME=/usr PYTHONPATH=/engine LD_LIBRARY_PATH=/usr/lib PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0
WORKDIR /engine
ENTRYPOINT ["/usr/bin/python", "-m", "tasks.s9.host"]

FROM scratch AS participant
COPY participant/ /
ENTRYPOINT ["/seat"]
