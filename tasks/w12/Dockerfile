FROM scratch AS participant
COPY participant/ /
ENV PATH=/usr/local/bin:/bin HOME=/tmp TZ=UTC
WORKDIR /work
ENTRYPOINT ["/bin/sh"]

FROM scratch AS referee
COPY host-sim/ /
ENV PATH=/usr/local/bin:/bin HOME=/tmp TZ=UTC
WORKDIR /opt/c8
ENTRYPOINT ["/usr/local/bin/python3", "-I", "/opt/c8/calc_worker.py"]
